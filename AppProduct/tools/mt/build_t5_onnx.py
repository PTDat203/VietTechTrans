"""Build the on-device ONNX graph of Student v2 = Core 9th A10/10 (T5) (docs/contracts/mt_package_v3.md section 4).

One model file serves both directions: the direction is the input prefix ("en: " EN->VI, "vi: " VI->EN).
Same interface as the Marian graph (build_marian_onnx.py) so the Kotlin engine keeps its structure:
an `If(is_encoder)` node runs either
  * the encoder: source ids (prefix and </s> included) -> cross-attention K/V of every decoder layer, or
  * one decoder step with a self-attention KV cache: last tokens + past -> log_softmax(logits) and the new cache.
Both branches read the same outer-scope initializers.

The math is transformers 4.57.6 T5ForConditionalGeneration (T5 v1.1) in fp32:
  * embedding = shared[ids], no scaling; RMSNorm x * 1/sqrt(mean(x^2) + 1e-6) * w (no mean subtraction, no bias)
    before every sub-layer, residual add after it; encoder.final_layer_norm / decoder.final_layer_norm at the end;
  * attention softmax(q k^T + bias) v without the 1/sqrt(d) scaling and without projection biases; the relative
    position bias comes only from block 0 of each stack and is shared by all its layers (encoder: bidirectional over
    j - i; decoder self-attention: unidirectional, query at position past_len, keys 0..past_len); cross-attention has
    no bias. Buckets are constant beyond +-128 (32 buckets, max_distance 128), so the graph gathers from tables indexed
    by the clipped distance; the tables come from transformers' own T5Attention._relative_position_bucket and the
    build checks that the clip changes no bucket;
  * FFN wo(gelu_new(wi_0 x) * wi_1 x) with gelu_new(x) = 0.5 x (1 + tanh(sqrt(2/pi) (x + 0.044715 x^3)));
  * untied lm_head without the d_model^-0.5 rescaling (transformers applies it to tied embeddings only), then
    log-softmax. No logits processor: Core decodes greedily (num_beams=1, do_sample=False), where HF applies none.

Variants (--variant):
  fp32   exact re-implementation, proves parity with Hugging Face (t5_ref.py verify).
  q8     every Linear and the lm_head 8-bit (com.microsoft.MatMulNBits); embedding rows from an 8-bit table.
  q4     4 bits everywhere: Linear, lm_head and the embedding rows.
  q4r    Linear 4-bit; lm_head = 4-bit + 4-bit residual (W ~ Q1 + Q2 with Q2 quantizing W - Q1, two MatMulNBits
         summed: close to 8-bit precision with 4-bit kernels only, which every ARM CPU has); embedding rows looked up
         from their own 4 + 4-bit residual pair.
  q4re8  as q4r, but the embedding lookup reads an 8-bit table with block 64 (dequantized in the graph, so no 8-bit
         kernel is needed).
  q44    as q4re8, but every Linear is also a 4-bit + 4-bit residual pair: about fp32 quality with 4-bit kernels only,
         at twice the Linear compute and ~1.6x the size of q4re8 (measured option, evidence/phase04/mt_core9_variants).
shared.weight (the embedding) and lm_head.weight are separate matrices here (tie_word_embeddings=false), so unlike
the Marian graph the lookup cannot reuse the lm_head's packed weights: each has its own tables.
Quantization: asymmetric per block of --block input features in the MatMulNBits layout, optionally with the
per-block clipping search (--clip); the helpers are build_marian_onnx.py's (rtn_levels, pack_blocks,
dequantize_levels). RMSNorm weights and the position-bias tables stay fp32. MatMulNBits accuracy_level 4 (default)
quantizes the activations per block at compute time and runs int8 kernels where the CPU has them.

Usage (repo venv; defaults: q8 block 32 without clip, q4* block 16 with clip):
  python -I tools/mt/build_t5_onnx.py --variant q4r --out .cache/mt/core9/q4r_b16c.onnx [--block 16] [--clip]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
REPO = APP.parent
CANDIDATE = REPO / "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/candidate"
sys.path.insert(0, str(HERE))

import build_marian_onnx as bm  # noqa: E402  (quantization helpers shared with the Marian graph)
from build_marian_onnx import any_shape, dequantize_levels, pack_blocks, rtn_levels  # noqa: E402

LAYERS, HEADS, HEAD_DIM, D_MODEL, D_FF, VOCAB = 10, 12, 64, 768, 2048, 50048
RMS_EPS = 1e-6
NUM_BUCKETS, MAX_DISTANCE = 32, 128
# The graph and the Kotlin engine assume exactly this architecture (contract section 1).
EXPECTED_CONFIG = {
    "model_type": "t5", "is_encoder_decoder": True, "d_model": D_MODEL, "d_kv": HEAD_DIM, "d_ff": D_FF,
    "num_heads": HEADS, "num_layers": LAYERS, "num_decoder_layers": LAYERS, "vocab_size": VOCAB,
    "feed_forward_proj": "gated-gelu", "dense_act_fn": "gelu_new", "is_gated_act": True,
    "layer_norm_epsilon": RMS_EPS, "relative_attention_num_buckets": NUM_BUCKETS,
    "relative_attention_max_distance": MAX_DISTANCE, "tie_word_embeddings": False, "tie_encoder_decoder": False,
    "decoder_start_token_id": 0, "eos_token_id": 1, "pad_token_id": 0,
}
# Distances checked for the bucket clip: far beyond the evaluated limits (605 source / 391 output tokens).
BUCKET_CHECK_RANGE = 8192

# variant -> (Linear tables, lm_head tables, embedding tables). A table is (bits, block); block None = --block.
# Several tables form a residual chain: each quantizes what the previous ones miss (W ~ Q1 + Q2).
Q4, Q8 = (4, None), (8, None)
SCHEMES: dict[str, tuple[tuple, tuple, tuple]] = {
    "q8": ((Q8,), (Q8,), (Q8,)),
    "q4": ((Q4,), (Q4,), (Q4,)),
    "q4r": ((Q4,), (Q4, Q4), (Q4, Q4)),
    "q4re8": ((Q4,), (Q4, Q4), ((8, 64),)),
    "q44": ((Q4, Q4), (Q4, Q4), ((8, 64),)),
}
VARIANTS = ("fp32", *SCHEMES)
# Defaults of the CLI per variant: (block, clip). q8 as the Marian q8; 4-bit with block 16 + clip as shipped in v2.
CLI_DEFAULTS = {"fp32": (32, False), "q8": (32, False), "q4": (16, True), "q4r": (16, True), "q4re8": (16, True),
                "q44": (16, True)}


@contextmanager
def quant_globals(block: int, clip: bool):
    """rtn_levels reads build_marian_onnx's module globals BLOCK/CLIP: set them for this build only."""
    saved = bm.BLOCK, bm.CLIP
    bm.BLOCK, bm.CLIP = block, clip
    try:
        yield
    finally:
        bm.BLOCK, bm.CLIP = saved


def residual_tables(w: np.ndarray, tables: tuple, block: int) -> list[dict]:
    """Quantize w [N, K] into the chain of tables; returns the MatMulNBits tensors of each (pack_blocks)."""
    out, rest = [], w
    for i, (bits, blk) in enumerate(tables):
        blk = blk or block
        q, scale, zp = rtn_levels(rest, bits, blk)
        packed, scale_flat, zp_packed, zp_rows = pack_blocks(q, scale, zp, bits)
        out.append({"bits": bits, "block": blk, "q": packed, "s": scale_flat, "z": zp_packed, "z_rows": zp_rows})
        if i + 1 < len(tables):
            rest = rest - dequantize_levels(q, scale, zp)
    return out


def relative_bias_tables(state: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Position-bias tables gathered by clipped distance: encoder [257, H] at j - i + 128, decoder [129, H] at i - j.

    The buckets come from transformers' T5Attention._relative_position_bucket itself; the clip to +-128 is checked
    to be exact (every distance up to BUCKET_CHECK_RANGE lands in the same bucket as its clipped value).
    """
    import torch
    from transformers.models.t5.modeling_t5 import T5Attention

    def bucket(rel: torch.Tensor, bidirectional: bool) -> torch.Tensor:
        return T5Attention._relative_position_bucket(rel, bidirectional=bidirectional, num_buckets=NUM_BUCKETS,
                                                     max_distance=MAX_DISTANCE)

    rel = torch.arange(-BUCKET_CHECK_RANGE, BUCKET_CHECK_RANGE + 1)
    for bidirectional in (True, False):
        if not torch.equal(bucket(rel, bidirectional), bucket(rel.clamp(-MAX_DISTANCE, MAX_DISTANCE), bidirectional)):
            raise SystemExit(f"relative position buckets are not constant beyond +-{MAX_DISTANCE} "
                             f"(bidirectional={bidirectional}): the clipped lookup tables would be wrong")
    enc = state["encoder.block.0.layer.0.SelfAttention.relative_attention_bias.weight"].astype(np.float32)  # [32, H]
    dec = state["decoder.block.0.layer.0.SelfAttention.relative_attention_bias.weight"].astype(np.float32)
    enc_buckets = bucket(torch.arange(-MAX_DISTANCE, MAX_DISTANCE + 1), True).numpy()  # relative = key - query
    dec_buckets = bucket(-torch.arange(0, MAX_DISTANCE + 1), False).numpy()  # relative = -(query - key) <= 0
    return enc[enc_buckets], dec[dec_buckets]


class Builder:
    """Collects outer-scope initializers; `Graph` objects collect the nodes of one branch."""

    def __init__(self, state: dict[str, np.ndarray], variant: str, block: int, accuracy_level: int):
        self.sd = state
        self.variant = variant
        self.scheme = SCHEMES.get(variant)
        self.block = block
        self.accuracy_level = accuracy_level
        self.inits: dict[str, onnx.TensorProto] = {}
        self.emb_tables: list[dict] = []
        self.head_tables: list[dict] = []
        enc_bias, dec_bias = relative_bias_tables(state)
        self.add("enc_rel_bias", enc_bias)
        self.add("dec_rel_bias", dec_bias)
        self._prepare_embedding_and_head()

    def add(self, name: str, array: np.ndarray) -> str:
        if name not in self.inits:
            # np.array(order="C") keeps 0-d scalars 0-d (ascontiguousarray would make them 1-d).
            self.inits[name] = numpy_helper.from_array(np.array(array, order="C"), name)
        return name

    def i64(self, *values: int) -> str:
        return self.add("const_i64_" + "_".join(str(v).replace("-", "m") for v in values), np.array(values, dtype=np.int64))

    def scalar_i64(self, value: int) -> str:
        return self.add(f"const_scalar_i64_{str(value).replace('-', 'm')}", np.array(value, dtype=np.int64))

    def f32(self, value: float, tag: str) -> str:
        return self.add(f"const_f32_{tag}", np.array(value, dtype=np.float32))

    def w32(self, key: str) -> np.ndarray:
        """Stored F16/F32 tensor as fp32 (exact upcast)."""
        return self.sd[key].astype(np.float32)

    def _prepare_embedding_and_head(self) -> None:
        if self.scheme is None:
            self.add("shared", self.w32("shared.weight"))  # [V, D]
            self.add("lm_head", self.w32("lm_head.weight"))  # [V, D], Gemm transB
            return
        _, head_tables, emb_tables = self.scheme
        # Lookup tables: levels [V, nb, blob] (4-bit: low nibble = even element), scales and zero points [V, nb].
        for i, t in enumerate(residual_tables(self.w32("shared.weight"), emb_tables, self.block)):
            self.add(f"emb{i}.q", t["q"])
            self.add(f"emb{i}.s", t["s"].reshape(VOCAB, -1))
            self.add(f"emb{i}.z", t["z_rows"])
            self.emb_tables.append({"prefix": f"emb{i}", "bits": t["bits"], "block": t["block"]})
        for i, t in enumerate(residual_tables(self.w32("lm_head.weight"), head_tables, self.block)):
            self.add(f"lm_head{i}.q", t["q"])
            self.add(f"lm_head{i}.s", t["s"])
            self.add(f"lm_head{i}.z", t["z"])
            self.head_tables.append({"prefix": f"lm_head{i}", "bits": t["bits"], "block": t["block"]})

    def linear_weights(self, key: str) -> dict:
        """nn.Linear weight [out, in] = MatMulNBits [N, K] (one per table of the chain); fp32 keeps the transposed
        matrix for MatMul."""
        w = self.w32(key + ".weight")
        if self.scheme is None:
            return {"wt": self.add(key + ".wt", w.T)}
        tables = []
        for i, t in enumerate(residual_tables(w, self.scheme[0], self.block)):
            p = key if i == 0 else f"{key}.r{i}"
            tables.append({"q": self.add(p + ".q", t["q"]), "s": self.add(p + ".s", t["s"]), "z": self.add(p + ".z", t["z"]),
                           "bits": t["bits"], "block": t["block"]})
        return {"tables": tables, "n": w.shape[0], "k": w.shape[1]}

    def quantization(self) -> dict:
        if self.scheme is None:
            return {"method": "none"}
        return {"linear": [{"bits": bits, "block_size": blk or self.block} for bits, blk in self.scheme[0]],
                "lm_head": [{"bits": t["bits"], "block_size": t["block"]} for t in self.head_tables],
                "embedding_lookup": [{"bits": t["bits"], "block_size": t["block"]} for t in self.emb_tables]}


class Graph:
    def __init__(self, b: Builder, prefix: str):
        self.b = b
        self.prefix = prefix
        self.nodes: list[onnx.NodeProto] = []
        self.count = 0

    def op(self, op_type: str, inputs: list[str], domain: str | None = None, **attrs) -> str:
        self.count += 1
        out = f"{self.prefix}{op_type}_{self.count}"
        self.nodes.append(helper.make_node(op_type, inputs, [out], name=out + "_n", domain=domain, **attrs))
        return out

    # --- building blocks -------------------------------------------------------------
    def nbits(self, x: str, packed: str, scale: str, zp: str, n: int, k: int, bits: int, block: int) -> str:
        return self.op("MatMulNBits", [x, packed, scale, zp], domain="com.microsoft",
                       K=k, N=n, bits=bits, block_size=block, accuracy_level=self.b.accuracy_level)

    def linear(self, x: str, key: str) -> str:
        w = self.b.linear_weights(key)
        if "wt" in w:
            return self.op("MatMul", [x, w["wt"]])
        out = None
        for t in w["tables"]:
            part = self.nbits(x, t["q"], t["s"], t["z"], w["n"], w["k"], t["bits"], t["block"])
            out = part if out is None else self.op("Add", [out, part])
        return out

    def rms_norm(self, x: str, key: str) -> str:
        """T5LayerNorm: x * 1/sqrt(mean(x^2) + eps) * w."""
        w = self.b.add(key, self.b.w32(key))
        var = self.op("ReduceMean", [self.op("Mul", [x, x])], axes=[-1], keepdims=1)
        inv = self.op("Reciprocal", [self.op("Sqrt", [self.op("Add", [var, self.b.f32(RMS_EPS, "rms_eps")])])])
        return self.op("Mul", [self.op("Mul", [x, inv]), w])

    def gelu_new(self, x: str) -> str:
        """0.5 x (1 + tanh(sqrt(2/pi) (x + 0.044715 x^3))), the operation order of transformers' NewGELUActivation."""
        cube = self.op("Mul", [self.op("Mul", [x, x]), x])
        inner = self.op("Mul", [self.b.f32(math.sqrt(2.0 / math.pi), "gelu_c"),
                                self.op("Add", [x, self.op("Mul", [self.b.f32(0.044715, "gelu_a"), cube])])])
        half_x = self.op("Mul", [self.b.f32(0.5, "half"), x])
        return self.op("Mul", [half_x, self.op("Add", [self.b.f32(1.0, "one"), self.op("Tanh", [inner])])])

    def ffn(self, x: str, prefix: str) -> str:
        gate = self.gelu_new(self.linear(x, prefix + ".wi_0"))
        return self.linear(self.op("Mul", [gate, self.linear(x, prefix + ".wi_1")]), prefix + ".wo")

    def heads(self, x: str, perm: list[int]) -> str:
        """[B, T, D] -> per-head layout given by perm over [B, T, H, Dh]."""
        return self.op("Transpose", [self.op("Reshape", [x, self.b.i64(0, 0, HEADS, HEAD_DIM)])], perm=perm)

    def merge_heads(self, x: str) -> str:
        """[B, H, T, Dh] -> [B, T, D]"""
        return self.op("Reshape", [self.op("Transpose", [x], perm=[0, 2, 1, 3]), self.b.i64(0, 0, D_MODEL)])

    def attend(self, q: str, k_t: str, v: str, bias: str | None) -> str:
        """q [B,H,Tq,Dh], k_t [B,H,Dh,Tk], v [B,H,Tk,Dh], bias [1,H,Tq,Tk] -> [B,H,Tq,Dh]; no 1/sqrt(Dh) (T5)."""
        scores = self.op("MatMul", [q, k_t])
        if bias is not None:
            scores = self.op("Add", [scores, bias])
        return self.op("MatMul", [self.op("Softmax", [scores], axis=-1), v])

    def embed(self, ids: str) -> str:
        """ids [B, T] -> shared[ids], [B, T, D] (T5 does not scale the embedding)."""
        if not self.b.emb_tables:
            return self.op("Gather", ["shared", ids])
        rows = [self.op("Reshape", [self.rows(t["prefix"], ids, t["bits"], t["block"]), self.b.i64(0, 0, D_MODEL)])
                for t in self.b.emb_tables]
        out = rows[0]
        for r in rows[1:]:
            out = self.op("Add", [out, r])
        return out

    def rows(self, prefix: str, ids: str, bits: int, block: int) -> str:
        """Dequantized rows (q - z) * s of a lookup table, [B, T, nb, block] (as dequantize_levels computes them)."""
        q = self.op("Cast", [self.op("Gather", [prefix + ".q", ids])], to=TensorProto.FLOAT)  # [B, T, nb, blob]
        if bits == 4:  # unpack nibbles: low = even element, high = odd element
            high = self.op("Floor", [self.op("Div", [q, self.b.f32(16.0, "16")])])
            low = self.op("Sub", [q, self.op("Mul", [high, self.b.f32(16.0, "16")])])
            pairs = self.op("Concat", [self.op("Unsqueeze", [low, self.b.i64(-1)]),
                                       self.op("Unsqueeze", [high, self.b.i64(-1)])], axis=-1)
            q = self.op("Reshape", [pairs, self.b.i64(0, 0, D_MODEL // block, block)])
        z = self.op("Unsqueeze", [self.op("Cast", [self.op("Gather", [prefix + ".z", ids])], to=TensorProto.FLOAT), self.b.i64(-1)])
        s = self.op("Unsqueeze", [self.op("Gather", [prefix + ".s", ids]), self.b.i64(-1)])
        return self.op("Mul", [self.op("Sub", [q, z]), s])

    def lm_head(self, h2d: str) -> str:
        """[N, D] -> logits [N, V]."""
        if not self.b.head_tables:
            return self.op("Gemm", [h2d, "lm_head"], transB=1)
        logits = None
        for t in self.b.head_tables:
            p = t["prefix"]
            part = self.nbits(h2d, p + ".q", p + ".s", p + ".z", VOCAB, D_MODEL, t["bits"], t["block"])
            logits = part if logits is None else self.op("Add", [logits, part])
        return logits


def encoder_branch(b: Builder) -> onnx.GraphProto:
    g = Graph(b, "enc/")
    ids = "input_ids"  # [1, S]
    src_len = g.op("Gather", [g.op("Shape", [ids]), b.scalar_i64(1)])
    pos = g.op("Range", [b.scalar_i64(0), src_len, b.scalar_i64(1)])  # [S]
    rel = g.op("Sub", [g.op("Unsqueeze", [pos, b.i64(0)]), g.op("Unsqueeze", [pos, b.i64(1)])])  # [S, S]: j - i
    idx = g.op("Add", [g.op("Clip", [rel, b.scalar_i64(-MAX_DISTANCE), b.scalar_i64(MAX_DISTANCE)]), b.scalar_i64(MAX_DISTANCE)])
    bias = g.op("Unsqueeze", [g.op("Transpose", [g.op("Gather", ["enc_rel_bias", idx])], perm=[2, 0, 1]), b.i64(0)])  # [1,H,S,S]
    h = g.embed(ids)
    for i in range(LAYERS):
        p = f"encoder.block.{i}.layer"
        x = g.rms_norm(h, f"{p}.0.layer_norm.weight")
        a = f"{p}.0.SelfAttention"
        q = g.heads(g.linear(x, a + ".q"), [0, 2, 1, 3])
        k_t = g.heads(g.linear(x, a + ".k"), [0, 2, 3, 1])
        v = g.heads(g.linear(x, a + ".v"), [0, 2, 1, 3])
        h = g.op("Add", [h, g.linear(g.merge_heads(g.attend(q, k_t, v, bias)), a + ".o")])
        h = g.op("Add", [h, g.ffn(g.rms_norm(h, f"{p}.1.layer_norm.weight"), f"{p}.1.DenseReluDense")])
    h = g.rms_norm(h, "encoder.final_layer_norm.weight")
    cross_k, cross_v = [], []
    for i in range(LAYERS):
        a = f"decoder.block.{i}.layer.1.EncDecAttention"
        k_t = g.heads(g.linear(h, a + ".k"), [0, 2, 3, 1])  # [1, H, Dh, S]
        v = g.heads(g.linear(h, a + ".v"), [0, 2, 1, 3])  # [1, H, S, Dh]
        cross_k.append(g.op("Unsqueeze", [k_t, b.i64(0)]))
        cross_v.append(g.op("Unsqueeze", [v, b.i64(0)]))
    out_k = g.op("Concat", cross_k, axis=0)
    out_v = g.op("Concat", cross_v, axis=0)
    dummy = g.op("Identity", [b.add("const_f32_zero_2d", np.zeros((1, 1), dtype=np.float32))])
    outs = [g.op("Identity", [out_k]), g.op("Identity", [out_v]), dummy]
    return helper.make_graph(g.nodes, "encoder", [], [any_shape(o, r) for o, r in zip(outs, (5, 5, 2))])


def decoder_branch(b: Builder) -> onnx.GraphProto:
    g = Graph(b, "dec/")
    ids = "input_ids"  # [N, 1]
    past_k = g.op("Gather", ["past_k", "beam_idx"], axis=1)  # reorder beams: [L, N, H, T, Dh]
    past_v = g.op("Gather", ["past_v", "beam_idx"], axis=1)
    past_len = g.op("Gather", [g.op("Shape", ["past_k"]), b.scalar_i64(3)])
    keys = g.op("Range", [b.scalar_i64(0), g.op("Add", [past_len, b.scalar_i64(1)]), b.scalar_i64(1)])  # j = 0..past_len
    dist = g.op("Clip", [g.op("Sub", [past_len, keys]), b.scalar_i64(0), b.scalar_i64(MAX_DISTANCE)])  # query - key
    bias = g.op("Reshape", [g.op("Transpose", [g.op("Gather", ["dec_rel_bias", dist])], perm=[1, 0]),
                            b.i64(1, HEADS, 1, -1)])  # [1, H, 1, T+1]
    h = g.embed(ids)  # [N, 1, D]
    present_k, present_v = [], []
    for i in range(LAYERS):
        p = f"decoder.block.{i}.layer"
        layer = b.scalar_i64(i)
        x = g.rms_norm(h, f"{p}.0.layer_norm.weight")
        a = f"{p}.0.SelfAttention"
        q = g.heads(g.linear(x, a + ".q"), [0, 2, 1, 3])
        k = g.op("Concat", [g.op("Gather", [past_k, layer], axis=0), g.heads(g.linear(x, a + ".k"), [0, 2, 1, 3])], axis=2)
        v = g.op("Concat", [g.op("Gather", [past_v, layer], axis=0), g.heads(g.linear(x, a + ".v"), [0, 2, 1, 3])], axis=2)
        present_k.append(g.op("Unsqueeze", [k, b.i64(0)]))
        present_v.append(g.op("Unsqueeze", [v, b.i64(0)]))
        att = g.attend(q, g.op("Transpose", [k], perm=[0, 1, 3, 2]), v, bias)
        h = g.op("Add", [h, g.linear(g.merge_heads(att), a + ".o")])
        x = g.rms_norm(h, f"{p}.1.layer_norm.weight")
        c = f"{p}.1.EncDecAttention"
        q2 = g.heads(g.linear(x, c + ".q"), [0, 2, 1, 3])
        att2 = g.attend(q2, g.op("Gather", ["cross_k_t", layer], axis=0), g.op("Gather", ["cross_v", layer], axis=0), None)
        h = g.op("Add", [h, g.linear(g.merge_heads(att2), c + ".o")])
        h = g.op("Add", [h, g.ffn(g.rms_norm(h, f"{p}.2.layer_norm.weight"), f"{p}.2.DenseReluDense")])
    h = g.rms_norm(h, "decoder.final_layer_norm.weight")
    logits = g.lm_head(g.op("Reshape", [h, b.i64(-1, D_MODEL)]))
    logprobs = g.op("LogSoftmax", [logits], axis=-1)
    outs = [g.op("Concat", present_k, axis=0), g.op("Concat", present_v, axis=0), logprobs]
    return helper.make_graph(g.nodes, "decoder_step", [], [any_shape(o, r) for o, r in zip(outs, (5, 5, 2))])


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_state(candidate: Path) -> dict[str, np.ndarray]:
    """Weights as stored (216 F16 + 20 F32 tensors); shared.weight is stored once (the embed_tokens are aliases)."""
    from safetensors.numpy import load_file

    config = json.loads((candidate / "config.json").read_text(encoding="utf-8"))
    wrong = {k: (config.get(k), v) for k, v in EXPECTED_CONFIG.items() if config.get(k) != v}
    if wrong:
        raise SystemExit(f"config.json differs from the architecture this graph implements: {wrong}")
    state = load_file(str(candidate / "model.safetensors"))
    if "shared.weight" not in state or "lm_head.weight" not in state:
        raise SystemExit("model.safetensors lacks shared.weight or lm_head.weight")
    return state


def build(candidate: Path, variant: str, block: int = 16, clip: bool = True, accuracy_level: int = 4) -> onnx.ModelProto:
    """The graph of one variant (module docstring). block/clip/accuracy_level apply to the n-bit variants only."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant}; expected one of {VARIANTS}")
    if block not in (16, 32, 64):
        raise ValueError("block must be 16, 32 or 64")
    candidate = Path(candidate)
    state = load_state(candidate)
    with quant_globals(block, clip):
        b = Builder(state, variant, block, accuracy_level)
        enc, dec = encoder_branch(b), decoder_branch(b)
    used = {n for g in (enc, dec) for node in g.node for n in node.input} | {"enc_rel_bias", "dec_rel_bias"}
    unused = set(b.inits) - used
    if unused:
        raise RuntimeError(f"initializers not used by the graph: {sorted(unused)[:5]}")

    inputs = [
        helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["batch", "seq"]),
        helper.make_tensor_value_info("is_encoder", TensorProto.BOOL, []),
        helper.make_tensor_value_info("past_k", TensorProto.FLOAT, [LAYERS, "past_beams", HEADS, "past_len", HEAD_DIM]),
        helper.make_tensor_value_info("past_v", TensorProto.FLOAT, [LAYERS, "past_beams", HEADS, "past_len", HEAD_DIM]),
        helper.make_tensor_value_info("beam_idx", TensorProto.INT64, ["beams"]),
        helper.make_tensor_value_info("cross_k_t", TensorProto.FLOAT, [LAYERS, 1, HEADS, HEAD_DIM, "src_len"]),
        helper.make_tensor_value_info("cross_v", TensorProto.FLOAT, [LAYERS, 1, HEADS, "src_len", HEAD_DIM]),
    ]
    # Encoder: (cross_k_t, cross_v, unused [1, 1]); decoder: (present_k, present_v, logprobs).
    outputs = [any_shape("out_k", 5), any_shape("out_v", 5), any_shape("logprobs", 2)]
    node = helper.make_node("If", ["is_encoder"], ["out_k", "out_v", "logprobs"], name="encode_or_step",
                            then_branch=enc, else_branch=dec)
    graph = helper.make_graph([node], f"t5_{variant}", inputs, outputs, initializer=list(b.inits.values()))
    m = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17), helper.make_opsetid("com.microsoft", 1)],
                          ir_version=9)
    m.producer_name = "AppProduct/tools/mt/build_t5_onnx.py"
    quantized = variant != "fp32"
    # Build parameters only (no hash of this script): the bytes of a graph must not change when the script is edited
    # elsewhere, so a package rebuilt later can be checked byte-for-byte against the evaluated model.
    m.doc_string = json.dumps({
        "candidate": "Core 9th A10/10 (a10-10-20261207-001)",
        "model_safetensors_sha256": sha256_file(candidate / "model.safetensors"),
        "variant": variant, "block": block if quantized else None, "clip": clip if quantized else None,
        "accuracy_level": accuracy_level if quantized else None, "quantization": b.quantization(),
    })
    return m


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", type=Path, default=CANDIDATE, help="Core 9 candidate folder (config + safetensors)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variant", choices=VARIANTS, required=True)
    ap.add_argument("--block", type=int, choices=(16, 32, 64), help="input features per scale (default: q8 32, q4* 16)")
    ap.add_argument("--clip", action=argparse.BooleanOptionalAction, default=None,
                    help="per-block clipping search, least squared error (default: on for q4*, off for q8)")
    ap.add_argument("--accuracy-level", type=int, choices=(0, 4), default=4, help="MatMulNBits: 0 = fp32 compute, 4 = int8 compute")
    args = ap.parse_args()
    block = args.block or CLI_DEFAULTS[args.variant][0]
    clip = CLI_DEFAULTS[args.variant][1] if args.clip is None else args.clip
    model = build(args.candidate, args.variant, block, clip, args.accuracy_level)
    domains = sorted({n.domain or "" for a in model.graph.node[0].attribute for n in a.g.node})
    if not set(domains) <= {"", "com.microsoft"}:
        raise SystemExit(f"ops outside the default ONNX domain and com.microsoft: {domains}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    onnx.save_model(model, args.out)
    del model  # the fp32 graph is ~1 GB: check from the file instead of serializing it once more
    onnx.checker.check_model(str(args.out))
    print(f"MT_ONNX_BUILT variant={args.variant} block={block} clip={clip} accuracy_level={args.accuracy_level} "
          f"domains={domains} bytes={args.out.stat().st_size} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
