"""Reference runtime for the Student v2 graph (build_t5_onnx.py) and its checks (docs/contracts/mt_package_v3.md).

Decoding = Core 9's evaluation protocol (test/report.json protocol.decoding): batch 1, greedy (num_beams=1,
do_sample=False), max_new_tokens=391, decoder start 0, EOS 1, no logits processor; a tie goes to the lower id
(torch.argmax). Input = prefix ("en: " / "vi: ") + text through T5TokenizerFast with </s>; the decoded output
(skip_special_tokens) loses its leading "vi:" / "en:" and at most one space (Core's validation.remove_prefix).
App policy (R10, contract section 6): the output is capped at min(391, 2 x source ids + 20); reaching the cap
without </s> marks the translation unfinished, nothing is appended or repaired. Greedy decoding is prefix-stable
(a step never depends on the cap), so the capped output is the first tokens of the uncapped one: one uncapped run
gives both, and the summaries report both.
The Kotlin T5Translator ports `greedy`/`translate`; golden files written with them pin both to the same ids.

Commands:
  verify     ONNX vs Hugging Face fp32 (loaded like core9.phase03.model_io.load_local_cpu, upcast to fp32 on CPU):
             greedy ids on N sentences per direction, teacher-forced log-probs along the HF path, near-tie analysis
  compare    the same deterministic sample (General + IT Validation of Phase 03, rows that have Student v1 outputs)
             through HF fp32 and each ONNX model: chrF++/BLEU (Core 9 and Core phase 03 metric code), exact match
             with HF, ms per decoder step / sentence (ONNX Runtime, 2 intra-op threads), size, cap statistics;
             --teacher-forced adds the per-step top-1 agreement with the HF outputs (far less noisy than exact match);
             saved results are reused only for the graph now at each --onnx path and, for HF fp32, the same use_cache
             and candidate (--redo: compute them all again); a teacher_forced.json of the first format (no identity)
             or unreadable whose graph or HF output_ids changed is renamed <name>.teacher_forced.stale.json, never
             deleted; an unreadable one is never attached (--teacher-forced computes it again)
  sensitivity  which Linear groups cost the 4-bit quality (weight-only fake quantization in HF, teacher-forced)
  bench      interleaved timing of several ONNX models (rotating order, median of rounds)
  ram        memory of one ONNX Runtime session per model (fresh process each)
  (compare, bench and ram take --onnx NAME=PATH: one NAME per graph, compared ignoring case as Windows compares file
  names, usable in a Windows file name, not hf_fp32 in compare; checked before any work)
  eval       translate a whole JSONL (Phase 03 prediction file + --direction, or Core 9 pairs {pair_id, group, en, vi}
             giving both directions) with an ONNX model or --hf; --shard i/n; predictions + summary
  summarize  merge eval shards into one summary (the shards of one input: same --direction and --limit)
  record     run.json for a packaged model (hashes of the model, graph script, candidate files, handoff) with each --summary
             inline: an eval/summarize summary must be of this model, other JSON (verify, bench, ram) is kept as it is

Usage (repo venv, from AppProduct/):
  python -I tools/mt/t5_ref.py verify --onnx .cache/mt/core9/fp32.onnx --out evidence/phase04/mt_core9_variants/verify_fp32.json
  python -I tools/mt/t5_ref.py compare --out evidence/phase04/mt_core9_variants --hf --onnx q4r_b16c=.cache/mt/core9/q4r_b16c.onnx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
REPO = APP.parent
CORE9 = REPO / "Core/local_experiments/9th core"
RUN = CORE9 / "jobs/phase03/a10-10-20261207-001"
CANDIDATE = RUN / "candidate"
HANDOFF = RUN / "handoff/phase04-handoff.json"
HANDOFF_SHA256 = "88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2"  # external hash, handoff guide section 1
CORE9_TEST_REPORT = RUN / "test/report.json"
CORE_SRC = REPO / "Core/src"  # core_mt.metrics (Phase 03 metric code, Student v1 numbers)
Q4R_DIR = APP / "evidence/phase04/mt_export_q4r"  # Student v1 outputs (PyTorch + app q4r) on Phase 03 Validation
sys.path.insert(0, str(HERE))

LAYERS, HEADS, HEAD_DIM = 10, 12, 64
DIRECTIONS = ("en_to_vi", "vi_to_en")
PREFIX = {"en_to_vi": "en: ", "vi_to_en": "vi: "}
OUTPUT_LANG = {"en_to_vi": "vi", "vi_to_en": "en"}
START_ID, EOS_ID, PAD_ID = 0, 1, 0
MAX_NEW_TOKENS = 391
# Core 9 protocol.decoding (test/report.json); generate() gets exactly these.
CORE9_DECODING = {"do_sample": False, "max_new_tokens": MAX_NEW_TOKENS, "num_beams": 1, "use_cache": False}
LENGTH_CAP_RATIO, LENGTH_CAP_SLACK = 2, 20  # R10, the same formula as v2 (marian_ref.app_max_length)
SETS = ("general_validation", "selection_validation")  # Phase 03 General Validation (FLORES-200 dev) / IT Validation
SAMPLE_SALT = "core9-variants-v1"


def remove_prefix(text: str, lang: str) -> str:
    """core9.phase02.validation.remove_prefix: drop "<lang>:" at the start, then at most one space."""
    prefix = lang + ":"
    if text.startswith(prefix):
        text = text[len(prefix):]
        if text.startswith(" "):
            text = text[1:]
    return text


def app_max_new_tokens(src_len: int, max_new_tokens: int = MAX_NEW_TOKENS) -> int:
    """Output cap of the app for a source of src_len ids (prefix and </s> included)."""
    return min(max_new_tokens, LENGTH_CAP_RATIO * src_len + LENGTH_CAP_SLACK)


def load_tokenizer(candidate: Path = CANDIDATE):
    """T5TokenizerFast from the pinned candidate files (tokenizer.json), as Core loads it."""
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(str(candidate), local_files_only=True, trust_remote_code=False)


def load_hf(candidate: Path = CANDIDATE):
    """T5ForConditionalGeneration like core9.phase03.model_io.load_local_cpu (config + safetensors, shared embedding
    aliased into encoder/decoder.embed_tokens, GenerationConfig from the folder), then upcast to fp32 on CPU."""
    import torch
    from safetensors.torch import load_file
    from transformers import GenerationConfig, T5Config, T5ForConditionalGeneration

    candidate = Path(candidate)
    config = json.loads((candidate / "config.json").read_text(encoding="utf-8"))
    state = load_file(str(candidate / "model.safetensors"), device="cpu")
    for key in ("encoder.embed_tokens.weight", "decoder.embed_tokens.weight"):
        if key in state:
            raise SystemExit(f"{key} is stored; the candidate keeps the shared embedding once")
        state[key] = state["shared.weight"]
    with torch.device("cpu"):
        model = T5ForConditionalGeneration(T5Config.from_dict(config))
    model.load_state_dict(state, strict=True)  # copy_ upcasts F16 exactly into the fp32 parameters
    model.generation_config = GenerationConfig.from_pretrained(str(candidate), local_files_only=True)
    model = model.float().eval()
    if model.encoder.embed_tokens.weight is not model.shared.weight or model.config.tie_word_embeddings:
        raise SystemExit("unexpected embedding tying")
    return model


@dataclass
class GreedyResult:
    ids: list[int]  # generated ids without the decoder start, </s> included when produced
    eos_found: bool
    cap_hit: bool  # len(ids) reached max_new_tokens (Core: also when </s> is the last allowed token)
    steps: int  # decoder steps run
    ms_encoder: float = 0.0
    ms_decoder: float = 0.0


class OnnxT5:
    """The graph of build_t5_onnx.py in ONNX Runtime (CPU), with the app's session options."""

    def __init__(self, path: Path, threads: int = 0):
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = threads
            so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")  # as MarianEngine/T5Engine on the phone
        self.path = Path(path)
        self.sess = ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])

    @staticmethod
    def _feeds(ids, is_encoder, past_k, past_v, beam_idx, cross_k_t, cross_v):
        return {"input_ids": ids, "is_encoder": np.array(is_encoder), "past_k": past_k, "past_v": past_v,
                "beam_idx": beam_idx, "cross_k_t": cross_k_t, "cross_v": cross_v}

    def encode(self, src_ids: list[int]) -> tuple[np.ndarray, np.ndarray]:
        """-> (cross_k_t [L,1,H,Dh,S], cross_v [L,1,H,S,Dh])"""
        empty_past = np.zeros((LAYERS, 1, HEADS, 0, HEAD_DIM), np.float32)
        k, v, _ = self.sess.run(None, self._feeds(
            np.array([src_ids], np.int64), True, empty_past, empty_past, np.zeros((1,), np.int64),
            np.zeros((LAYERS, 1, HEADS, HEAD_DIM, 0), np.float32), np.zeros((LAYERS, 1, HEADS, 0, HEAD_DIM), np.float32)))
        return k, v

    def step(self, tokens, past_k, past_v, beam_idx, cross):
        """-> (logprobs [N, V], new past_k, new past_v)"""
        pk, pv, lp = self.sess.run(None, self._feeds(
            np.array(tokens, np.int64).reshape(-1, 1), False, past_k, past_v, np.array(beam_idx, np.int64), cross[0], cross[1]))
        return lp, pk, pv


class HfT5:
    """Hugging Face fp32 reference: generate() with Core 9's decoding (use_cache=False unless asked)."""

    def __init__(self, candidate: Path = CANDIDATE, use_cache: bool = False, threads: int = 0):
        import torch

        if threads:
            torch.set_num_threads(threads)
        self.model = load_hf(candidate)
        self.use_cache = use_cache
        cfg = self.model.generation_config
        if (cfg.decoder_start_token_id, cfg.eos_token_id, cfg.pad_token_id) != (START_ID, EOS_ID, PAD_ID):
            raise SystemExit("generation_config ids differ from the contract")

    def greedy(self, src_ids: list[int], max_new_tokens: int) -> GreedyResult:
        import torch

        t0 = time.perf_counter()
        with torch.inference_mode():
            out = self.model.generate(input_ids=torch.tensor([src_ids]), attention_mask=torch.ones(1, len(src_ids), dtype=torch.long),
                                      **(CORE9_DECODING | {"max_new_tokens": max_new_tokens, "use_cache": self.use_cache}))
        ids = out[0].tolist()
        if ids[0] != START_ID:
            raise RuntimeError("generate() output does not start with the decoder start token")
        ids = ids[1:]
        return GreedyResult(ids, EOS_ID in ids, len(ids) >= max_new_tokens, len(ids), 0.0, (time.perf_counter() - t0) * 1000)

    def log_probs(self, src_ids: list[int], dec_ids: list[int]) -> np.ndarray:
        """Teacher-forced log_softmax(logits) [len(dec_ids), V] for decoder inputs dec_ids (start token first)."""
        import torch

        with torch.inference_mode():
            logits = self.model(input_ids=torch.tensor([src_ids]), attention_mask=torch.ones(1, len(src_ids), dtype=torch.long),
                                decoder_input_ids=torch.tensor([dec_ids]), use_cache=False).logits[0]
            return torch.log_softmax(logits.float(), -1).numpy()


def greedy(model, src_ids: list[int], start_id: int = START_ID, eos_id: int = EOS_ID,
           max_new_tokens: int = MAX_NEW_TOKENS) -> GreedyResult:
    """Greedy decoding of one sentence: argmax per step (first maximum = lower id on ties), stop at </s> or the cap."""
    if isinstance(model, HfT5):
        if (start_id, eos_id) != (START_ID, EOS_ID):
            raise ValueError("HF generate() uses the candidate's generation_config ids")
        return model.greedy(src_ids, max_new_tokens)
    t0 = time.perf_counter()
    cross = model.encode(src_ids)
    t1 = time.perf_counter()
    past_k = past_v = np.zeros((LAYERS, 1, HEADS, 0, HEAD_DIM), np.float32)
    ids: list[int] = []
    last = start_id
    while len(ids) < max_new_tokens:
        lp, past_k, past_v = model.step([last], past_k, past_v, [0], cross)
        last = int(np.argmax(lp[0]))
        ids.append(last)
        if last == eos_id:
            break
    t2 = time.perf_counter()
    return GreedyResult(ids, eos_id in ids, len(ids) >= max_new_tokens, len(ids), (t1 - t0) * 1000, (t2 - t1) * 1000)


def translate(model, tok, direction: str, text: str, app_policy: bool = True, max_new_tokens: int = MAX_NEW_TOKENS) -> dict:
    """One sentence as the app translates it (app_policy: R10 cap) or as Core evaluated it (app_policy=False)."""
    ids = tok(PREFIX[direction] + text, add_special_tokens=True, truncation=False)["input_ids"]
    cap = app_max_new_tokens(len(ids), max_new_tokens) if app_policy else max_new_tokens
    res = greedy(model, ids, max_new_tokens=cap)
    raw = tok.decode(res.ids, skip_special_tokens=True)
    return {"direction": direction, "source": text, "input_ids": ids, "output_ids": res.ids, "raw_prediction": raw,
            "prediction": remove_prefix(raw, OUTPUT_LANG[direction]), "eos_found": res.eos_found, "cap_hit": res.cap_hit,
            "unfinished": not res.eos_found, "max_new_tokens": cap, "steps": res.steps,
            "ms": round(res.ms_encoder + res.ms_decoder, 1)}


# --- files, hashes ------------------------------------------------------------------------------------------------
def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".running")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def write_json(path: Path, data) -> None:
    """Through <name>.running like write_jsonl: a run stopped while writing leaves the previous file whole."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".running")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_json_object(path: Path) -> tuple[dict | None, str | None]:
    """(content, None) of a JSON file holding an object; (None, "unreadable: <why>") of one that is no UTF-8 JSON (a
    write cut short, a UTF-8 BOM) or holds another value; (None, None) when there is no such file."""
    if not path.is_file():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:  # JSONDecodeError, UnicodeDecodeError
        return None, f"unreadable: {exc}"
    return (data, None) if isinstance(data, dict) else (None, "unreadable: not a JSON object")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def onnx_info(path: Path) -> dict:
    """Size, hash and the build parameters stored by build_t5_onnx.py in the model's doc_string."""
    import onnx

    m = onnx.load(str(path), load_external_data=False)
    try:
        build = json.loads(m.doc_string)
    except json.JSONDecodeError:
        build = None
    del m
    return {"path": rel(path), "bytes": Path(path).stat().st_size, "sha256": sha256_file(path), "build": build}


def runtime_info() -> dict:
    return {"onnxruntime": ort.__version__, "python": platform.python_version(), "cpu": platform.processor(),
            "logical_cpus": os.cpu_count()}


# --- evaluation sample (compare/verify) ---------------------------------------------------------------------------
def sample_rows(per_set: int = 100) -> list[dict]:
    """Deterministic sample: per Phase 03 set, the per_set row_ids (present in both directions) with the smallest
    sha256(salt:set:row_id); every system gets the same rows, both directions use the same pairs. Student v1 outputs
    of these rows come from the mt_export_q4r prediction files (phase03_prediction = PyTorch, prediction = app q4r)."""
    rows = []
    for s in SETS:
        by_dir = {d: {r["row_id"]: r for r in read_jsonl(Q4R_DIR / f"{d}_{s}.predictions.jsonl")} for d in DIRECTIONS}
        common = set(by_dir[DIRECTIONS[0]]) & set(by_dir[DIRECTIONS[1]])
        chosen = sorted(common, key=lambda rid: hashlib.sha256(f"{SAMPLE_SALT}:{s}:{rid}".encode()).hexdigest())[:per_set]
        for d in DIRECTIONS:
            for rid in chosen:
                r = by_dir[d][rid]
                rows.append({"key": f"{d}/{s}/{rid}", "direction": d, "set": s, "row_id": rid, "source": r["source"],
                             "reference": r["reference"], "baseline": {"student_v1_pytorch": r["phase03_prediction"],
                                                                      "student_v1_app_q4r": r["prediction"]}})
    return rows


def run_rows(model, tok, rows: list[dict], label: str, progress_every: int = 50) -> list[dict]:
    """Translate rows uncapped (391) and derive the app-policy output (prefix-stable greedy, module docstring)."""
    out, t_start = [], time.perf_counter()
    for i, row in enumerate(rows, 1):
        d = row["direction"]
        ids = tok(PREFIX[d] + row["source"], add_special_tokens=True, truncation=False)["input_ids"]
        res = greedy(model, ids, max_new_tokens=MAX_NEW_TOKENS)
        raw = tok.decode(res.ids, skip_special_tokens=True)
        cap = app_max_new_tokens(len(ids))
        app_ids = res.ids[:cap]
        app_raw = raw if len(res.ids) <= cap else tok.decode(app_ids, skip_special_tokens=True)
        out.append({k: row[k] for k in row if k != "baseline"} | {
            "src_tokens": len(ids), "out_tokens": len(res.ids), "output_ids": res.ids, "eos_found": res.eos_found,
            "cap_hit": res.cap_hit, "raw_prediction": raw, "prediction": remove_prefix(raw, OUTPUT_LANG[d]),
            "app_max_new_tokens": cap, "app_out_tokens": len(app_ids), "app_unfinished": EOS_ID not in app_ids,
            "app_prediction": remove_prefix(app_raw, OUTPUT_LANG[d]), "steps": res.steps,
            "ms_encoder": round(res.ms_encoder, 2), "ms_decoder": round(res.ms_decoder, 2),
            "ms": round(res.ms_encoder + res.ms_decoder, 2), **({"baseline": row["baseline"]} if row.get("baseline") else {})})
        if progress_every and i % progress_every == 0:
            print(f"[{label}] {i}/{len(rows)} rows, {time.perf_counter() - t_start:.0f} s", flush=True)
    return out


# --- metrics ------------------------------------------------------------------------------------------------------
_PHASE03_SCORE = None


def core9_metric_config() -> dict:
    """protocol.metric_config of Core 9's test report (the config every Core 9 number uses)."""
    return json.loads(CORE9_TEST_REPORT.read_text(encoding="utf-8"))["protocol"]["metric_config"]


def score(hyps: list[str], refs: list[str], metric_config: dict) -> dict:
    """(a) Core 9 corpus_metrics (sacrebleu CHRF/BLEU objects with the pinned config), (b) Core phase 03
    core_mt.metrics.score_predictions (Student v1 numbers). Both should agree: the configs are the same."""
    global _PHASE03_SCORE
    import sacrebleu
    from sacrebleu.metrics import BLEU, CHRF

    if sacrebleu.__version__ != metric_config["sacrebleu_version"]:
        raise SystemExit(f"sacrebleu {sacrebleu.__version__} differs from Core's pin {metric_config['sacrebleu_version']}")
    if _PHASE03_SCORE is None:
        sys.path.insert(0, str(CORE_SRC))
        from core_mt.metrics import score_predictions

        _PHASE03_SCORE = score_predictions
    chrf = CHRF(beta=metric_config["chrf"]["beta"], word_order=metric_config["chrf"]["word_order"])
    bleu = BLEU(**metric_config["bleu"])
    p3 = _PHASE03_SCORE(hyps, refs)
    return {"rows": len(hyps),
            "core9": {"chrF++": chrf.corpus_score(hyps, [refs]).score, "BLEU": bleu.corpus_score(hyps, [refs]).score},
            "phase03": {"chrF++": p3["chrF++"], "BLEU": p3["sacreBLEU"]}}


def metric_signatures(metric_config: dict) -> dict:
    from sacrebleu.metrics import BLEU, CHRF

    chrf = CHRF(beta=metric_config["chrf"]["beta"], word_order=metric_config["chrf"]["word_order"])
    bleu = BLEU(**metric_config["bleu"])
    for metric in (chrf, bleu):  # the signature needs the number of references, known after one corpus_score
        metric.corpus_score(["x"], [["x"]])
    return {"chrF++": str(chrf.get_signature()), "BLEU": str(bleu.get_signature())}


def paired_bootstrap_chrf(hyps: list[str], base: list[str], refs: list[str], metric_config: dict,
                          resamples: int = 1000, seed: int = 0) -> dict:
    """Corpus chrF++ of hyps minus base on the same rows, with a 95 % paired bootstrap interval (rows resampled with
    replacement; corpus score from summed sentence statistics, as sacrebleu's own paired bootstrap does)."""
    from sacrebleu.metrics import CHRF

    chrf = CHRF(beta=metric_config["chrf"]["beta"], word_order=metric_config["chrf"]["word_order"])
    stats_a = np.array([chrf._extract_corpus_statistics([h], [[r]])[0] for h, r in zip(hyps, refs)])
    stats_b = np.array([chrf._extract_corpus_statistics([h], [[r]])[0] for h, r in zip(base, refs)])

    def delta(idx):
        return (chrf._compute_score_from_stats(list(stats_a[idx].sum(0))).score
                - chrf._compute_score_from_stats(list(stats_b[idx].sum(0))).score)

    rng = np.random.default_rng(seed)
    n = len(hyps)
    deltas = [delta(rng.integers(0, n, n)) for _ in range(resamples)]
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    return {"policy": "app_policy", "delta": float(delta(np.arange(n))), "ci95": [float(lo), float(hi)],
            "resamples": resamples, "seed": seed}


def group_key(row: dict) -> str | None:
    return row.get("set") or row.get("group")


def summarize_rows(rows: list[dict], metric_config: dict, ref_rows: dict[str, dict] | None = None) -> dict:
    """Per direction (all rows and per set/group): metrics of the uncapped and app-policy outputs, cap statistics,
    exact match with ref_rows (HF fp32) when given, timing."""
    out = {}
    for d in DIRECTIONS:
        sel = [r for r in rows if r["direction"] == d]
        if not sel:
            continue
        groups = sorted({group_key(r) for r in sel if group_key(r)})
        parts = {"all": sel} | {g: [r for r in sel if group_key(r) == g] for g in groups}
        res: dict = {}
        for name, part in parts.items():
            refs = [r["reference"] for r in part]
            res[name] = {"uncapped_391": score([r["prediction"] for r in part], refs, metric_config),
                         "app_policy": score([r["app_prediction"] for r in part], refs, metric_config)}
        steps = sum(r["steps"] for r in sel)
        ms = np.array([r["ms"] for r in sel], dtype=np.float64)
        res["cap"] = {"rows": len(sel),
                      "over_app_cap": sum(r["out_tokens"] > app_max_new_tokens(r["src_tokens"]) for r in sel),
                      "cap_hit_391": sum(r["cap_hit"] for r in sel), "without_eos": sum(not r["eos_found"] for r in sel),
                      "app_unfinished": sum(r["app_unfinished"] for r in sel)}
        res["timing"] = {"ms_per_step": float(sum(r["ms_decoder"] for r in sel) / max(steps, 1)),
                         "ms_encoder_mean": float(np.mean([r["ms_encoder"] for r in sel])),
                         "ms_per_sentence": {"mean": float(ms.mean()), "p50": float(np.percentile(ms, 50)),
                                             "p95": float(np.percentile(ms, 95))},
                         "steps_mean": steps / len(sel)}
        if ref_rows is not None:
            pairs = [(r, ref_rows[r["key"]]) for r in sel if r["key"] in ref_rows]
            res["exact_vs_hf"] = {"rows": 0} if not pairs else {
                "rows": len(pairs),
                "uncapped_391": sum(a["prediction"] == b["prediction"] for a, b in pairs) / max(len(pairs), 1),
                "app_policy": sum(a["app_prediction"] == b["app_prediction"] for a, b in pairs) / max(len(pairs), 1),
                "ids_equal": sum(a["output_ids"] == b["output_ids"] for a, b in pairs) / max(len(pairs), 1)}
            if len(pairs) == len(sel):
                res["chrf_delta_vs_hf"] = paired_bootstrap_chrf([a["app_prediction"] for a, _ in pairs],
                                                                [b["app_prediction"] for _, b in pairs],
                                                                [a["reference"] for a, _ in pairs], metric_config)
        baselines = sorted({k for r in sel for k in r.get("baseline", {})})
        if baselines:
            res["baselines"] = {}
            for name in baselines:
                part = [r for r in sel if name in r.get("baseline", {})]
                res["baselines"][name] = {"all": score([r["baseline"][name] for r in part], [r["reference"] for r in part], metric_config)}
                for g in groups:
                    gp = [r for r in part if group_key(r) == g]
                    res["baselines"][name][g] = score([r["baseline"][name] for r in gp], [r["reference"] for r in gp], metric_config)
                res["baselines"][name]["exact_with_prediction"] = sum(r["baseline"][name] == r["prediction"] for r in part) / len(part)
        out[d] = res
    return out


# --- verify -------------------------------------------------------------------------------------------------------
def onnx_path_log_probs(model: OnnxT5, src_ids: list[int], dec_ids: list[int]) -> np.ndarray:
    cross = model.encode(src_ids)
    past_k = past_v = np.zeros((LAYERS, 1, HEADS, 0, HEAD_DIM), np.float32)
    out = []
    for t in dec_ids:
        lp, past_k, past_v = model.step([t], past_k, past_v, [0], cross)
        out.append(lp[0])
    return np.stack(out)


VERIFY_TOPK = 16  # HF log-probs kept per step for the near-tie analysis of a mismatch


def cmd_verify(args) -> int:
    """Two phases so that the fp32 HF model and the ~1 GB fp32 graph are never in memory together: HF greedy ids and
    teacher-forced log-probs along its own path first (top-k per step; the full rows for the first sentences), then the
    ONNX model on the same sentences."""
    import gc

    tok = load_tokenizer(args.candidate)
    rows = sample_rows(args.per_set)
    chosen = {}
    for d in DIRECTIONS:  # n sentences per direction, alternating General / IT Validation rows of the compare sample
        per = {s: [r for r in rows if r["direction"] == d and r["set"] == s] for s in SETS}
        chosen[d] = [r for pair in zip(*(per[s] for s in SETS)) for r in pair][: args.n]
    hf = HfT5(args.candidate, use_cache=args.hf_use_cache)
    ref: dict[str, dict] = {}
    t0 = time.perf_counter()
    for d in DIRECTIONS:
        for i, row in enumerate(chosen[d]):
            src = tok(PREFIX[d] + row["source"])["input_ids"]
            res = hf.greedy(src, MAX_NEW_TOKENS)
            lp = hf.log_probs(src, [START_ID] + res.ids[:-1])  # position t predicts res.ids[t]
            top = np.argsort(-lp, axis=1, kind="stable")[:, :VERIFY_TOPK]
            ref[row["key"]] = {"src": src, "ids": res.ids, "top_ids": top, "top_lp": np.take_along_axis(lp, top, 1),
                               "full": lp if i < args.teacher_forced else None}
    print(f"[verify] HF fp32 done in {time.perf_counter() - t0:.0f} s", flush=True)
    del hf
    gc.collect()

    model = OnnxT5(args.onnx, args.threads)
    result = {"onnx": onnx_info(args.onnx), "hf": {"dtype": "float32", "device": "cpu",
                                                   "decoding": CORE9_DECODING | {"use_cache": args.hf_use_cache}},
              "sample_salt": SAMPLE_SALT, "directions": {}, "runtime": runtime_info()}
    overall_max = 0.0
    for d in DIRECTIONS:
        equal, mismatches, tf = 0, [], []
        for row in chosen[d]:
            r = ref[row["key"]]
            ours = greedy(model, r["src"])
            if ours.ids == r["ids"]:
                equal += 1
            else:
                t = next((j for j, (a, b) in enumerate(zip(ours.ids, r["ids"])) if a != b), min(len(ours.ids), len(r["ids"])))
                lp_ox = onnx_path_log_probs(model, r["src"], [START_ID] + r["ids"][:t])[t]
                a, b = r["ids"][t], ours.ids[t]
                top_ids, top_lp = list(r["top_ids"][t]), r["top_lp"][t]
                lp_hf_b = float(top_lp[top_ids.index(b)]) if b in top_ids else None  # None: below the HF top-k
                mismatches.append({
                    "key": row["key"], "first_diff_step": t, "hf_token": a, "onnx_token": b,
                    "hf_margin": None if lp_hf_b is None else float(top_lp[0]) - lp_hf_b,
                    "onnx_margin": float(lp_ox[b] - lp_ox[a]),
                    "max_logprob_diff_hf_topk_at_step": float(np.abs(lp_ox[top_ids] - top_lp).max()),
                    "hf": tok.decode(r["ids"], skip_special_tokens=True), "onnx": tok.decode(ours.ids, skip_special_tokens=True)})
            if r["full"] is not None:  # full teacher-forced comparison along the HF path
                diff = np.abs(r["full"] - onnx_path_log_probs(model, r["src"], [START_ID] + r["ids"][:-1]))
                tf.append({"key": row["key"], "steps": len(r["ids"]), "max_abs_logprob_diff": float(diff.max()),
                           "max_abs_diff_chosen_token": float(max(diff[j, tok_id] for j, tok_id in enumerate(r["ids"])))})
                overall_max = max(overall_max, float(diff.max()))
        result["directions"][d] = {"n": len(chosen[d]), "greedy_ids_equal_hf": equal, "mismatches": mismatches,
                                   "teacher_forced": tf}
        print(f"MT_VERIFY direction={d} onnx={args.onnx.name} n={len(chosen[d])} greedy_ids_equal_hf={equal}/{len(chosen[d])} "
              f"teacher_forced_max_logprob_diff={max((x['max_abs_logprob_diff'] for x in tf), default=0.0):.2e}", flush=True)
        for m in mismatches:
            print(f"  DIFF {m['key']} step={m['first_diff_step']} hf_margin={m['hf_margin']} onnx_margin={m['onnx_margin']} "
                  f"max_diff_topk={m['max_logprob_diff_hf_topk_at_step']:.2e}\n    hf  : {m['hf'][:160]}\n    onnx: {m['onnx'][:160]}")
    result["teacher_forced_max_logprob_diff"] = overall_max
    result["created_at_utc"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if args.out:
        write_json(args.out, result)
    return 0


# --- compare ------------------------------------------------------------------------------------------------------
# What a Windows file name cannot hold ("Naming Files, Paths, and Namespaces"; ntpath.isreserved has the same characters):
# these characters, and a reserved device name before the first dot (before Windows 11, NUL.predictions.jsonl is the
# device NUL).
WINDOWS_NAME_CHARS = frozenset('"*/:<>?\\|') | {chr(i) for i in range(32)}
WINDOWS_DEVICES = frozenset({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                            | {f"{port}{n}" for port in ("COM", "LPT") for n in "0123456789\u00b9\u00b2\u00b3"})


def name_problem(name: str) -> str | None:
    """Why NAME cannot start a file name on Windows (None: it can)."""
    bad = sorted(set(name) & WINDOWS_NAME_CHARS)
    if bad:
        return "holds " + " ".join(map(repr, bad))
    device = name.partition(".")[0].rstrip(" ").upper()
    return f"starts with the device name {device}" if device in WINDOWS_DEVICES else None


def onnx_specs(command: str, specs: list[str], reserved: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """(NAME, PATH) of each --onnx NAME=PATH of compare, bench or ram, checked before any work. compare files a graph's
    results as <NAME>.* in --out and bench and ram take the same NAMEs, so a NAME must be usable in a Windows file name
    (name_problem) and differ from every other NAME and from each reserved one (casefolded NAME -> why it is taken)
    ignoring case, as Windows compares file names; each PATH must be a file. (bench and ram used to keep the last PATH
    of a NAME given twice.)"""
    pairs: list[tuple[str, str]] = []
    for spec in specs:
        name, _, path = spec.partition("=")
        if not name or not path:
            raise SystemExit(f"{command}: --onnx {spec}: expected NAME=PATH")
        problem = name_problem(name)
        if problem:
            raise SystemExit(f"{command}: --onnx {spec}: NAME {problem}, which a Windows file name cannot (compare files a "
                             "graph's results as <NAME>.* in --out)")
        taken = (reserved or {}).get(name.casefold())
        if taken:
            raise SystemExit(f"{command}: --onnx {spec}: {taken}, give the graph another NAME (NAMEs are compared ignoring "
                             "case)")
        pairs.append((name, path))
    by_name: dict[str, list[str]] = {}
    for spec, (name, _) in zip(specs, pairs):
        by_name.setdefault(name.casefold(), []).append(spec)
    twice = [", ".join(group) for group in by_name.values() if len(group) > 1]
    if twice:
        raise SystemExit(f"{command}: --onnx NAME given more than once (NAMEs are compared ignoring case, as Windows "
                         f"compares file names): {'; '.join(twice)}; each graph needs its own NAME (compare files its "
                         "predictions, meta and teacher forcing as <NAME>.* in --out)")
    missing = [f"{name}={path}" for name, path in pairs if not Path(path).is_file()]
    if missing:
        raise SystemExit(f"{command}: no such --onnx file: {', '.join(missing)}")
    return pairs


def compare_systems(specs: list[str], hf: bool) -> list[tuple[str, str | None]]:
    """compare's systems: ("hf_fp32", None) with --hf, then (NAME, PATH) per --onnx NAME=PATH (onnx_specs). A NAME owns
    the files <NAME>.* in --out, so the run stops before any work on a NAME given twice (the teacher forcing of one graph
    would be filed under the other's hash, next to its predictions) or hf_fp32 (the HF reference's files), in any case
    (x.* and X.* are the same files on Windows), on a NAME no Windows file name can start with and on a missing file."""
    return ([("hf_fp32", None)] if hf else []) + onnx_specs(
        "compare", specs, {"hf_fp32": "hf_fp32 names the HF fp32 reference (--hf)"})


HF_IDENTITY = ("manifest_sha256", "bytes")  # the fields of candidate_identity that decide; the path is informative


def candidate_identity(candidate: Path) -> dict:
    """The model files of the HF fp32 reference, cheaply: the SHA-256 of the candidate's manifest.json (Core pins the
    SHA-256 of every candidate file there, and record checks the files against it) and the size of each file it lists
    (of each file in the folder when there is no manifest). The 0.5 GB weights are not hashed on every compare run."""
    candidate = Path(candidate)
    manifest = candidate / "manifest.json"
    if manifest.is_file():
        names = sorted(json.loads(manifest.read_text(encoding="utf-8")).get("files") or {})
    else:
        names = sorted(p.name for p in candidate.iterdir() if p.is_file()) if candidate.is_dir() else []
    return {"path": rel(candidate), "manifest_sha256": sha256_file(manifest) if manifest.is_file() else None,
            "bytes": {n: (candidate / n).stat().st_size if (candidate / n).is_file() else None for n in names}}


def hf_reuse_mismatch(meta: dict | None, use_cache: bool, candidate: dict) -> str | None:
    """Why saved HF fp32 predictions are not what this run would compute (None: reuse them): their meta records another
    use_cache (every hf_fp32.meta.json has it) or another candidate (candidate_identity, recorded since 2026-12-11). A
    meta without a candidate, as in the committed evidence, is trusted on that: translating HF again takes ~10 min."""
    if not meta:
        return None
    cache = (meta.get("decoding") or {}).get("use_cache")
    if cache is not None and cache != use_cache:
        return f"hf_fp32.meta.json records use_cache={cache}, this run asks for use_cache={use_cache}"
    recorded = meta.get("candidate")
    changed = [k for k in HF_IDENTITY if recorded is not None and recorded.get(k) != candidate.get(k)]
    if changed:
        return (f"hf_fp32.meta.json records candidate {recorded.get('path')}, --candidate {candidate['path']} differs "
                f"({', '.join(changed)})")
    return None


def hf_ids_changed(old: dict[str, list[int]], new: dict[str, list[int]]) -> str | None:
    """Why teacher forcing along the previous HF fp32 output_ids (old, per row key) does not hold along the new ones
    (None: the same ids on the same rows, as a deterministic run gives)."""
    if old == new:
        return None
    if not old:
        return "no previous HF fp32 predictions to check it against"
    if set(old) != set(new):
        return "the previous HF fp32 predictions held another sample"
    return f"the HF fp32 output_ids changed on {sum(old[k] != ids for k, ids in new.items())} of {len(new)} rows"


def set_aside_first_format(tf_path: Path, label: str, why: str) -> None:
    """Rename a teacher_forced.json without identity that no longer belongs to the predictions to
    <name>.teacher_forced.stale.json, replacing an older one of that name: nothing reads that name and the bytes stay on
    disk. Without identity: the first format (rows only: neither graph, HF predictions nor sample recorded) and a file
    that cannot be read (read_json_object), which never counts as valid and must not stop compare here, with the new
    predictions not yet written. A file that records its identity stays where it is: teacher_forced_mismatch rejects it
    and compare --teacher-forced computes it again."""
    data, unreadable = read_json_object(tf_path)
    if not unreadable and (data is None or "model_sha256" in data):
        return
    stale = tf_path.with_name(tf_path.name.removesuffix(".json") + ".stale.json")
    os.replace(tf_path, stale)
    print(f"[{label}] {tf_path.name} renamed to {stale.name} ({unreadable or 'first format, no identity'}): {why}",
          flush=True)


def cmd_compare(args) -> int:
    out_dir: Path = args.out
    systems = compare_systems(args.onnx, args.hf)
    rows = sample_rows(args.per_set)
    keys = [r["key"] for r in rows]
    hf_pred = out_dir / "hf_fp32.predictions.jsonl"
    if args.teacher_forced and not args.hf and (not hf_pred.is_file() or [r["key"] for r in read_jsonl(hf_pred)] != keys):
        # Teacher forcing runs along the HF fp32 output_ids of every row of this sample (teacher_forced_stats).
        raise SystemExit(f"compare --teacher-forced: {rel(hf_pred)} "
                         f"{'holds another sample' if hf_pred.is_file() else 'does not exist'}; add --hf to translate this "
                         f"sample (--per-set {args.per_set}) with HF fp32 first")
    write_jsonl(out_dir / "sample_rows.jsonl", rows)
    write_json(out_dir / "sample.json", {
        "salt": SAMPLE_SALT, "per_set": args.per_set, "sets": list(SETS), "directions": list(DIRECTIONS),
        "selection": "per set: row_ids present in both directions, sorted by sha256(salt:set:row_id), first per_set",
        "source_files": {f"{d}_{s}": {"path": rel(Q4R_DIR / f"{d}_{s}.predictions.jsonl"),
                                      "sha256": sha256_file(Q4R_DIR / f"{d}_{s}.predictions.jsonl")} for d in DIRECTIONS for s in SETS},
        "row_ids": {s: [r["row_id"] for r in rows if r["set"] == s and r["direction"] == DIRECTIONS[0]] for s in SETS}})
    tok = None
    graphs = {name: sha256_file(Path(path)) for name, path in systems if path is not None}  # each --onnx file as it is now
    candidate = candidate_identity(args.candidate) if args.hf else None
    for name, path in systems:
        pred, meta_path = out_dir / f"{name}.predictions.jsonl", out_dir / f"{name}.meta.json"
        old_rows = read_jsonl(pred) if pred.is_file() else []
        old_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else None
        recorded = (old_meta or {}).get("sha256")  # the graph of the saved predictions (ONNX)
        if pred.is_file() and [r["key"] for r in old_rows] == keys and not args.redo:
            # Saved predictions are reused only when this run would compute the same: an ONNX model's on the file now at
            # its path, HF fp32's with this use_cache and candidate (hf_reuse_mismatch).
            if path is None:
                why = hf_reuse_mismatch(old_meta, args.hf_use_cache, candidate)
            else:
                why = None if recorded == graphs[name] else f"{meta_path.name} records graph {recorded}, {path} is {graphs[name]}"
            if why is None:
                print(f"[{name}] reuse {rel(pred)}", flush=True)
                continue
            print(f"[{name}] {why}: translating again", flush=True)
        tok = tok or load_tokenizer(args.candidate)
        if path is None:
            model = HfT5(args.candidate, use_cache=args.hf_use_cache)
            meta = {"kind": "hf", "dtype": "float32", "device": "cpu", "loader": "like core9.phase03.model_io.load_local_cpu + float()",
                    "decoding": CORE9_DECODING | {"use_cache": args.hf_use_cache}, "candidate": candidate,
                    "torch_threads": __import__("torch").get_num_threads()}
        else:
            model = OnnxT5(Path(path), args.threads)
            meta = {"kind": "onnx", **onnx_info(Path(path)), "intra_op_threads": args.threads,
                    "session": "ORT_ENABLE_ALL, inter_op 1, allow_spinning 0 (as the app)"}
        t0 = time.perf_counter()
        results = run_rows(model, tok, rows, name)
        meta |= {"rows": len(results), "seconds": round(time.perf_counter() - t0, 1), "runtime": runtime_info(),
                 "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
        # Teacher forcing depends only on the system's graph and the HF output_ids it follows; a teacher_forced.json of
        # the first format records neither, an unreadable one nothing. One that these predictions make stale (another
        # graph for this system, other HF output_ids for all) is set aside before they are written, so an interrupted
        # run cannot leave it next to predictions it does not belong to. Predictions of the same graph and the same HF
        # ids keep it.
        if path is None:
            why = hf_ids_changed({r["key"]: r.get("output_ids") for r in old_rows}, {r["key"]: r["output_ids"] for r in results})
            if why:
                for tf_path in sorted(out_dir.glob("*.teacher_forced.json")):  # every system's follows these HF paths
                    set_aside_first_format(tf_path, name, why)
        elif recorded != graphs[name]:
            set_aside_first_format(out_dir / f"{name}.teacher_forced.json", name,
                                   f"computed on graph {recorded or '(not recorded)'}, {name} is now {graphs[name]}")
        write_jsonl(pred, results)
        write_json(meta_path, meta)
        del model
        __import__("gc").collect()  # one model in memory at a time (the HF fp32 model and the fp32 graph are ~1 GB each)
    if args.teacher_forced and hf_pred.is_file():
        hf_rows = {r["key"]: r for r in read_jsonl(hf_pred)}
        identity = {"hf_predictions_sha256": sha256_file(hf_pred), "keys_sha256": keys_sha256(keys)}
        for name, path in systems:
            tf_path = out_dir / f"{name}.teacher_forced.json"
            if path is None:
                continue
            old, unreadable = (None, None) if args.redo else read_json_object(tf_path)
            # Reused only when it was computed on this graph, these HF paths and this sample (teacher_forced_mismatch).
            if old is not None and teacher_forced_mismatch(old, keys, graphs[name], identity["hf_predictions_sha256"]) is None:
                continue
            if unreadable:
                print(f"[{name}] {tf_path.name} {unreadable}: computing it again", flush=True)
            tok = tok or load_tokenizer(args.candidate)
            t0 = time.perf_counter()
            tf = teacher_forced_stats(OnnxT5(Path(path), args.threads), tok, rows, hf_rows)
            write_json(tf_path, {"model_sha256": graphs[name], **identity, **tf})
            print(f"[{name}] teacher-forced along the HF paths: {time.perf_counter() - t0:.0f} s", flush=True)
            __import__("gc").collect()
    write_compare_summary(out_dir, keys)
    return 0


def teacher_forced_stats(model: OnnxT5, tok, rows: list[dict], hf_rows: dict[str, dict]) -> dict:
    """Teacher forcing along each HF fp32 output: per row, the steps where the model's argmax is the HF token and the
    log-prob it gives the HF tokens. Every step counts once whatever came before it, so this separates variants with
    far less noise than whole-sentence exact match (~10k steps instead of 400 sentences)."""
    per_row = {}
    for row in rows:
        h = hf_rows[row["key"]]
        src = tok(PREFIX[row["direction"]] + row["source"])["input_ids"]
        target = np.array(h["output_ids"], dtype=np.int64)
        lp = onnx_path_log_probs(model, src, [START_ID] + h["output_ids"][:-1])
        per_row[row["key"]] = {"steps": int(target.size), "agree": int((lp.argmax(1) == target).sum()),
                               "logp": [round(float(x), 6) for x in lp[np.arange(target.size), target]]}
    return {"reference": "hf_fp32.predictions.jsonl output_ids", "rows": per_row}


def keys_sha256(keys: list[str]) -> str:
    """Identity of a sample: SHA-256 of its sorted row keys."""
    return hashlib.sha256("\n".join(sorted(keys)).encode("utf-8")).hexdigest()


def teacher_forced_mismatch(tf: dict, keys: list[str], model_sha256: str | None, hf_sha256: str | None) -> str | None:
    """Why a teacher_forced.json does not belong to a system's predictions (None: it does). It must cover exactly the
    sample's rows and, for each identity it records, have been computed on their graph (model_sha256), along the HF fp32
    predictions now in the folder (hf_sha256, None: none there) and on this sample. A file of the first format records no
    identity: compare renames it <name>.teacher_forced.stale.json when its system's graph or the HF output_ids change."""
    if set(tf.get("rows", {})) != set(keys) or tf.get("keys_sha256", keys_sha256(keys)) != keys_sha256(keys):
        return "covers another sample"
    if "model_sha256" in tf and tf["model_sha256"] != model_sha256:
        return f"was computed on graph {tf['model_sha256']}, the predictions on {model_sha256}"
    if tf.get("hf_predictions_sha256", hf_sha256) != hf_sha256:
        return "follows other HF fp32 predictions than hf_fp32.predictions.jsonl"
    return None


def summarize_teacher_forced(tf: dict, ref: dict | None) -> dict:
    """Per direction: top-1 agreement with the HF tokens, mean log-prob of the HF tokens, and the mean |difference| of
    that log-prob from the fp32 graph's (ref, which equals HF within 2e-6) when available."""
    out = {}
    for d in DIRECTIONS:
        keys = [k for k in tf["rows"] if k.startswith(d + "/")]
        steps = sum(tf["rows"][k]["steps"] for k in keys)
        if not steps:
            continue
        logp = np.concatenate([np.array(tf["rows"][k]["logp"]) for k in keys])
        res = {"steps": steps, "top1_agree": sum(tf["rows"][k]["agree"] for k in keys) / steps, "mean_logp_hf_token": float(logp.mean())}
        if ref is not None and all(k in ref["rows"] for k in keys):
            ref_lp = np.concatenate([np.array(ref["rows"][k]["logp"]) for k in keys])
            res["mean_abs_dlogp_vs_fp32"] = float(np.abs(logp - ref_lp).mean())
        out[d] = res
    return out


def write_compare_summary(out_dir: Path, keys: list[str]) -> dict:
    metric_config = core9_metric_config()
    preds = {p.name[: -len(".predictions.jsonl")]: read_jsonl(p) for p in sorted(out_dir.glob("*.predictions.jsonl"))}
    preds = {k: v for k, v in preds.items() if [r["key"] for r in v] == keys}
    hf = {r["key"]: r for r in preds.get("hf_fp32", [])} or None
    hf_path = out_dir / "hf_fp32.predictions.jsonl"
    hf_sha = sha256_file(hf_path) if hf_path.is_file() else None  # teacher-forced files record the HF predictions they follow
    summary = {"sample": {"file": "sample.json", "rows": len(keys)}, "metric_config": {
        "core9": metric_config | {"source": rel(CORE9_TEST_REPORT) + " protocol.metric_config", "signatures": metric_signatures(metric_config)},
        "phase03": "core_mt.metrics.score_predictions (" + rel(CORE_SRC / "core_mt/metrics.py") + ")"},
        "systems": {}}
    tf_ref = read_json_object(out_dir / "fp32.teacher_forced.json")[0]  # an unreadable one is no reference
    fp32_meta = out_dir / "fp32.meta.json"
    if tf_ref is not None and teacher_forced_mismatch(
            tf_ref, keys, json.loads(fp32_meta.read_text(encoding="utf-8")).get("sha256") if fp32_meta.is_file() else None, hf_sha):
        tf_ref = None
    for name, rows in preds.items():
        meta_path = out_dir / f"{name}.meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        summary["systems"][name] = {"meta": meta, "predictions_sha256": sha256_file(out_dir / f"{name}.predictions.jsonl"),
                                    "by_direction": summarize_rows(rows, metric_config, None if name == "hf_fp32" else hf)}
        tf_path = out_dir / f"{name}.teacher_forced.json"
        tf_data, unreadable = read_json_object(tf_path)
        why = unreadable or (None if tf_data is None else teacher_forced_mismatch(tf_data, keys, meta.get("sha256"), hf_sha))
        if why:
            # compare translates again when the predictions are not from the --onnx file and recomputes teacher forcing
            # that does not match them, so one run with this model fixes whichever side is stale.
            print(f"[{name}] {tf_path.name} {why}: left out (rerun compare{' --hf' if hf is None else ''} --teacher-forced "
                  f"--onnx {name}=PATH)", flush=True)
            tf_data = None
        if tf_data is not None:
            tf = summarize_teacher_forced(tf_data, tf_ref)
            for d, res in tf.items():
                summary["systems"][name]["by_direction"][d]["teacher_forced_vs_hf"] = res
    # Student v1 on the same rows (sample_rows.jsonl baselines)
    sample = read_jsonl(out_dir / "sample_rows.jsonl")
    summary["student_v1"] = {}
    for name in ("student_v1_pytorch", "student_v1_app_q4r"):
        summary["student_v1"][name] = {}
        for d in DIRECTIONS:
            sel = [r for r in sample if r["direction"] == d]
            summary["student_v1"][name][d] = {"all": score([r["baseline"][name] for r in sel], [r["reference"] for r in sel], metric_config)}
            for s in SETS:
                part = [r for r in sel if r["set"] == s]
                summary["student_v1"][name][d][s] = score([r["baseline"][name] for r in part], [r["reference"] for r in part], metric_config)
    summary["created_at_utc"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    write_json(out_dir / "summary.json", summary)
    print_table(summary)
    return summary


def print_table(summary: dict) -> None:
    print("| system | MB | chrF++ EN->VI core9/p03 | chrF++ VI->EN core9/p03 | exact vs HF EN->VI / VI->EN "
          "| teacher-forced top-1 = HF EN->VI / VI->EN | ms/step | ms/sentence |")
    for name, s in summary["systems"].items():
        bd = s["by_direction"]
        mb = s["meta"].get("bytes", 0) / 1e6
        cells = []
        for d in DIRECTIONS:
            m = bd[d]["all"]["app_policy"]
            cells.append(f"{m['core9']['chrF++']:.2f}/{m['phase03']['chrF++']:.2f}")
        ex = " / ".join(f"{bd[d]['exact_vs_hf']['uncapped_391']:.3f}" if "exact_vs_hf" in bd[d] else "-" for d in DIRECTIONS)
        tf = " / ".join(f"{bd[d]['teacher_forced_vs_hf']['top1_agree']:.4f}" if "teacher_forced_vs_hf" in bd[d] else "-"
                        for d in DIRECTIONS)
        step = np.mean([bd[d]["timing"]["ms_per_step"] for d in DIRECTIONS])
        sent = np.mean([bd[d]["timing"]["ms_per_sentence"]["mean"] for d in DIRECTIONS])
        print(f"| {name} | {mb:.1f} | {cells[0]} | {cells[1]} | {ex} | {tf} | {step:.2f} | {sent:.0f} |")
    for name, s in summary.get("student_v1", {}).items():
        print(f"| {name} | - | {s['en_to_vi']['all']['core9']['chrF++']:.2f}/{s['en_to_vi']['all']['phase03']['chrF++']:.2f} | "
              f"{s['vi_to_en']['all']['core9']['chrF++']:.2f}/{s['vi_to_en']['all']['phase03']['chrF++']:.2f} | - | - | - |")


# --- sensitivity --------------------------------------------------------------------------------------------------
def linear_group(name: str) -> str | None:
    """Group of a Linear weight of the T5 stacks (None for embeddings, lm_head, norms, position bias)."""
    if "relative_attention_bias" in name or not name.endswith(".weight") or "block" not in name:
        return None
    side = name.split(".")[0]
    for part, group in (("SelfAttention", f"{side}_self_attn"), ("EncDecAttention", "decoder_cross_attn"),
                        ("DenseReluDense", f"{side}_ffn")):
        if part in name:
            return group
    return None


def cmd_sensitivity(args) -> int:
    """Which Linear groups cost the 4-bit quality? Weight-only fake quantization in the HF fp32 model (4-bit block
    --block with clip, as q4r; no int8 activations), teacher-forced along the HF fp32 outputs of the compare sample:
    top-1 agreement with the HF tokens and mean |change| of their log-prob. lm_head and embedding are 4+4 in every
    config (as q4r). Configs: q4r weights, Linear fp32, then per group that group fp32 / 4+4 (the rest 4-bit),
    every FFN wo 4+4, every Linear 4+4."""
    import gc

    import torch
    from safetensors.numpy import load_file

    import build_marian_onnx as bm

    bm.CLIP = True
    block = args.block
    tok = load_tokenizer(args.candidate)
    model = load_hf(args.candidate)
    if args.torch_threads:
        torch.set_num_threads(args.torch_threads)
    rows = read_jsonl(args.dir / "sample_rows.jsonl")
    hf = {r["key"]: r for r in read_jsonl(args.dir / "hf_fp32.predictions.jsonl")}
    items = [(r["key"], r["direction"], tok(PREFIX[r["direction"]] + r["source"])["input_ids"],
              [START_ID] + hf[r["key"]]["output_ids"][:-1], hf[r["key"]]["output_ids"]) for r in rows]
    params = dict(model.named_parameters())
    stored = load_file(str(args.candidate / "model.safetensors"))  # originals as stored (F16 / F32)

    def forward(src, dec):
        with torch.inference_mode():
            return torch.log_softmax(model(input_ids=torch.tensor([src]), decoder_input_ids=torch.tensor([dec]),
                                           use_cache=False).logits[0].float(), -1)

    ref = {key: forward(src, dec)[torch.arange(len(tgt)), torch.tensor(tgt)] for key, _, src, dec, tgt in items}

    def q44(w32):
        q, s, z = bm.rtn_levels(w32, 4, block)
        q2, s2, z2 = bm.rtn_levels(w32 - bm.dequantize_levels(q, s, z), 4, block)
        return (q, s, z), (q2, s2, z2)

    with torch.no_grad():  # lm_head / embedding: 4+4 in every config
        for k in ("lm_head.weight", "shared.weight"):
            a, b = q44(stored[k].astype(np.float32))
            params[k].copy_(torch.from_numpy(bm.dequantize_levels(*a) + bm.dequantize_levels(*b)))
    gc.collect()
    linear = sorted(k for k in params if linear_group(k))
    levels = {k: q44(stored[k].astype(np.float32)) for k in linear}  # uint8 levels: ~0.4 GB for all Linear
    groups = sorted({linear_group(k) for k in linear})

    def run(label: str, cfg: dict[str, str]) -> dict:
        with torch.no_grad():
            for k in linear:
                if cfg[k] == "fp32":
                    w = stored[k].astype(np.float32)
                else:
                    a, b = levels[k]
                    w = bm.dequantize_levels(*a) + (bm.dequantize_levels(*b) if cfg[k] == "q44" else 0.0)
                params[k].copy_(torch.from_numpy(np.ascontiguousarray(w, dtype=np.float32)))
        acc = {d: {"steps": 0, "agree": 0, "dlogp": 0.0} for d in DIRECTIONS}
        for key, d, src, dec, tgt in items:
            lp, tg = forward(src, dec), torch.tensor(tgt)
            acc[d]["steps"] += len(tgt)
            acc[d]["agree"] += int((lp.argmax(-1) == tg).sum())
            acc[d]["dlogp"] += float((lp[torch.arange(len(tgt)), tg] - ref[key]).abs().sum())
        out = {d: {"steps": v["steps"], "top1_agree": v["agree"] / v["steps"], "mean_abs_dlogp": v["dlogp"] / v["steps"]}
               for d, v in acc.items()}
        print(f"{label:28s} " + " | ".join(f"{d} agree {v['top1_agree']:.4f} dlogp {v['mean_abs_dlogp']:.4f}"
                                           for d, v in out.items()), flush=True)
        return {"label": label, **out}

    results = {"block": block, "clip": True, "groups": {g: sum(stored[k].size for k in linear if linear_group(k) == g)
                                                        for g in groups}, "configs": {}}
    results["configs"]["q4r_weights"] = run("q4r weights", {k: "q4" for k in linear})
    results["configs"]["linear_fp32"] = run("Linear fp32", {k: "fp32" for k in linear})
    for g in groups:
        results["configs"][f"{g}_fp32"] = run(f"{g} fp32", {k: "fp32" if linear_group(k) == g else "q4" for k in linear})
        results["configs"][f"{g}_q44"] = run(f"{g} 4+4", {k: "q44" if linear_group(k) == g else "q4" for k in linear})
    results["configs"]["ffn_wo_q44"] = run("every FFN wo 4+4", {k: "q44" if k.endswith("DenseReluDense.wo.weight") else "q4"
                                                                for k in linear})
    results["configs"]["linear_q44"] = run("every Linear 4+4", {k: "q44" for k in linear})
    results["created_at_utc"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    write_json(args.out, results)
    return 0


# --- bench --------------------------------------------------------------------------------------------------------
def cmd_bench(args) -> int:
    """Interleaved timing: every model translates the same sentences in turn, the order rotating each round, so load
    from other processes spreads evenly over the models. One session in memory at a time (a session takes several
    times its file size); load and warm-up are not timed. Reports the median over rounds."""
    import gc

    specs = onnx_specs("bench", args.onnx)
    tok = load_tokenizer(args.candidate)
    rows = sample_rows(args.per_set)
    per = [[r for r in rows if r["direction"] == d] for d in DIRECTIONS]
    chosen = [r for pair in zip(*per) for r in pair][: args.n]
    srcs = [tok(PREFIX[r["direction"]] + r["source"])["input_ids"] for r in chosen]
    paths = dict(specs)
    names = list(paths)
    rounds: dict[str, list[dict]] = {n: [] for n in names}
    for r in range(args.rounds):
        order = names[r % len(names):] + names[: r % len(names)]
        for name in order:
            model = OnnxT5(Path(paths[name]), args.threads)
            greedy(model, srcs[0], max_new_tokens=8)  # warm-up (allocations, kernel packing)
            enc = dec = steps = 0.0
            for src in srcs:
                res = greedy(model, src, max_new_tokens=app_max_new_tokens(len(src)))
                enc, dec, steps = enc + res.ms_encoder, dec + res.ms_decoder, steps + res.steps
            rounds[name].append({"ms_per_step": dec / steps, "ms_per_sentence": (enc + dec) / len(srcs),
                                 "ms_encoder": enc / len(srcs), "steps": steps})
            del model
            gc.collect()
        print(f"[bench] round {r + 1}/{args.rounds}: " + ", ".join(
            f"{n} {rounds[n][-1]['ms_per_step']:.2f} ms/step" for n in names), flush=True)
    result = {"sentences": len(srcs), "rounds": args.rounds, "intra_op_threads": args.threads,
              "session": "ORT_ENABLE_ALL, inter_op 1, allow_spinning 0 (as the app)", "runtime": runtime_info(),
              "models": {n: {"path": rel(Path(p)), "bytes": Path(p).stat().st_size,
                             **{k: float(np.median([x[k] for x in rounds[n]])) for k in ("ms_per_step", "ms_per_sentence", "ms_encoder")},
                             "rounds": rounds[n]} for n, p in specs},
              "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    if args.out:
        write_json(args.out, result)
    for n, m in result["models"].items():
        print(f"MT_BENCH {n}: {m['ms_per_step']:.2f} ms/step, {m['ms_per_sentence']:.0f} ms/sentence (median of {args.rounds})")
    return 0


# --- ram ----------------------------------------------------------------------------------------------------------
RAM_SENTENCE = "The server failed to start because the configuration file is missing after the last update of the system."


def cmd_ram(args) -> int:
    """Memory of one ONNX Runtime session per model, each in a fresh process: resident/private memory after loading the
    model and translating one sentence, minus the process before loading (Python, numpy, tokenizer). ONNX Runtime keeps
    the initializers and its prepacked MatMulNBits copies, so a session takes more than the file size."""
    if args.child:
        import psutil

        proc = psutil.Process()
        tok = load_tokenizer(args.candidate)
        before = proc.memory_info()
        model = OnnxT5(Path(args.child), args.threads)  # keep the session alive until measured
        translate(model, tok, "en_to_vi", RAM_SENTENCE)
        after = proc.memory_info()
        del model
        print(json.dumps({"rss_mb": (after.rss - before.rss) / 2**20,
                          "private_mb": (getattr(after, "private", 0) - getattr(before, "private", 0)) / 2**20,
                          "peak_rss_mb": (getattr(after, "peak_wset", 0) - before.rss) / 2**20}))
        return 0
    import subprocess

    results = {}
    for name, path in onnx_specs("ram", args.onnx):
        out = subprocess.run([sys.executable, "-I", str(Path(__file__)), "ram", "--child", path, "--threads", str(args.threads),
                              "--candidate", str(args.candidate)], capture_output=True, text=True, check=True).stdout
        results[name] = {"path": rel(Path(path)), "bytes": Path(path).stat().st_size, **json.loads(out.strip().splitlines()[-1])}
        print(f"MT_RAM {name}: +{results[name]['rss_mb']:.0f} MB resident, +{results[name]['private_mb']:.0f} MB private "
              f"(file {results[name]['bytes'] / 1e6:.1f} MB)", flush=True)
    if args.out:
        write_json(args.out, {"method": cmd_ram.__doc__.split("\n")[0] + " ...", "sentence": RAM_SENTENCE,
                              "intra_op_threads": args.threads, "runtime": runtime_info(), "models": results,
                              "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()})
    return 0


# --- eval / summarize ---------------------------------------------------------------------------------------------
def eval_rows(path: Path, direction: str | None) -> list[dict]:
    raw = read_jsonl(path)
    if not raw:
        raise SystemExit(f"{path} is empty")
    if {"pair_id", "en", "vi"} <= raw[0].keys():  # Core 9 pairs: both directions, EN->VI then VI->EN per pair
        rows = []
        for r in raw:
            for d in DIRECTIONS:
                src, ref = (r["en"], r["vi"]) if d == "en_to_vi" else (r["vi"], r["en"])
                rows.append({"key": f"{r['pair_id']}/{d}", "direction": d, "row_id": r["pair_id"],
                             **({"group": r["group"]} if "group" in r else {}), "source": src, "reference": ref})
        return rows
    if direction is None:
        raise SystemExit("--direction is required for a Phase 03 prediction file")
    rows = []
    for r in raw:
        baseline = ({"student_v1_pytorch": r["phase03_prediction"], "student_v1_app_q4r": r["prediction"]}
                    if "phase03_prediction" in r else ({"baseline": r["prediction"]} if "prediction" in r else {}))
        rows.append({"key": f"{direction}/{r['row_id']}", "direction": direction, "row_id": r["row_id"],
                     "source": r["source"], "reference": r["reference"], **({"baseline": baseline} if baseline else {})})
    return rows


def cmd_eval(args) -> int:
    rows = eval_rows(args.input, args.direction)
    if args.limit:
        rows = rows[: args.limit]
    if args.shard:
        i, n = parse_shard(args.shard)
        rows = rows[i::n]
    tok = load_tokenizer(args.candidate)
    model = HfT5(args.candidate, use_cache=args.hf_use_cache, threads=args.threads) if args.hf else OnnxT5(args.onnx, args.threads)
    t0 = time.perf_counter()
    results = run_rows(model, tok, rows, args.out.stem, progress_every=100)
    write_jsonl(args.out, results)
    meta = ({"kind": "hf", "decoding": CORE9_DECODING | {"use_cache": args.hf_use_cache}} if args.hf else {"kind": "onnx", **onnx_info(args.onnx)})
    meta |= {"input": rel(args.input), "input_sha256": sha256_file(args.input), "direction": args.direction, "shard": args.shard,
             **({"limit": args.limit} if args.limit else {}),
             "rows": len(results), "threads": args.threads, "seconds": round(time.perf_counter() - t0, 1), "runtime": runtime_info()}
    write_json(args.out.with_name(args.out.name.removesuffix(".jsonl") + ".meta.json"), meta)
    if not args.shard:
        summarize_files([args.out], args.out.with_name(args.out.name.removesuffix(".predictions.jsonl").removesuffix(".jsonl") + ".summary.json"))
    print(f"MT_EVAL done rows={len(results)} seconds={time.perf_counter() - t0:.0f} -> {rel(args.out)}")
    return 0


def parse_shard(spec: str) -> tuple[int, int]:
    """eval --shard i/n: rows[i::n], shards numbered from 0."""
    try:
        i, n = map(int, spec.split("/"))
    except ValueError:
        raise SystemExit(f"--shard {spec}: expected i/n") from None
    if not 0 <= i < n:
        raise SystemExit(f"--shard {spec}: need 0 <= i < n (shards are numbered from 0)")
    return i, n


def prediction_meta(path: Path) -> dict | None:
    """<name>.predictions.meta.json written next to an eval prediction file, if any."""
    meta = path.with_name(path.name.removesuffix(".jsonl") + ".meta.json")
    return json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else None


def merged_sources(paths: list[Path], file_rows: list[list[dict]]) -> tuple[str | None, list[dict]]:
    """Graph and inputs behind the prediction files being summarized. Every row key must be unique; files with a meta
    must hold the rows it counts, come from one graph and, per input file, be shards 0..n-1 of one n (no shard = the whole
    input) run with the same --direction and --limit. Returns the graph's SHA-256 (None unless every file has a meta) and
    one entry per input file."""
    seen: set[str] = set()
    for p, rows in zip(paths, file_rows):
        for r in rows:
            if r["key"] in seen:
                raise SystemExit(f"summarize: row {r['key']} appears twice (overlapping shards or files); {rel(p)}")
            seen.add(r["key"])
    metas = [prediction_meta(p) for p in paths]
    for p, rows, m in zip(paths, file_rows, metas):
        if m and m.get("rows") is not None and m["rows"] != len(rows):
            raise SystemExit(f"summarize: {rel(p)} has {len(rows)} rows, its meta says {m['rows']}")
    shas = {m.get("sha256") for m in metas if m}
    if len(shas) > 1:
        raise SystemExit(f"summarize: predictions from different graphs {sorted(map(str, shas))}")
    groups: dict[str, dict] = {}
    runs: dict[str, list[tuple]] = {}  # per input: (file, --direction, --limit) of each file
    for p, m in zip(paths, metas):
        if not m or not m.get("input_sha256"):
            continue
        g = groups.setdefault(m["input_sha256"], {"input": m.get("input"), "input_sha256": m["input_sha256"],
                                                  "direction": m.get("direction"), "rows": 0, "shards": []})
        g["rows"] += m.get("rows") or 0
        g["shards"].append(m.get("shard") or "0/1")
        if m.get("limit"):
            g["limit"] = m["limit"]
        runs.setdefault(m["input_sha256"], []).append((rel(p), m.get("direction"), m.get("limit") or None))
    for sha, g in groups.items():
        if len({run[1:] for run in runs[sha]}) > 1:  # no limit = None
            raise SystemExit(f"summarize: {g['input']}: files run with different --direction / --limit: "
                             + ", ".join(f"{f} (direction {d}, limit {limit})" for f, d, limit in runs[sha]))
        specs = sorted(parse_shard(s) for s in g["shards"])
        n = specs[0][1]
        if any(k != n for _, k in specs) or [i for i, _ in specs] != list(range(n)):
            raise SystemExit(f"summarize: {g['input']}: shards {g['shards']} are not exactly 0..{n - 1} of {n}")
        g["shards"] = n
    model_sha = next(iter(shas)) if shas and all(metas) else None
    return model_sha, list(groups.values())


def summarize_files(paths: list[Path], out: Path, hf_path: Path | None = None) -> dict:
    file_rows = [read_jsonl(p) for p in paths]
    rows = [r for fr in file_rows for r in fr]
    model_sha, inputs = merged_sources(paths, file_rows)
    hf = {r["key"]: r for r in read_jsonl(hf_path)} if hf_path else None
    summary = {"rows": len(rows), "model_sha256": model_sha, "inputs": inputs,
               "files": [{"path": rel(p), "sha256": sha256_file(p)} for p in paths],
               "metric_config": core9_metric_config(), "by_direction": summarize_rows(rows, core9_metric_config(), hf),
               "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    write_json(out, summary)
    for d, s in summary["by_direction"].items():
        m = s["all"]["app_policy"]
        print(f"{d}: rows={s['cap']['rows']} chrF++ core9={m['core9']['chrF++']:.2f} phase03={m['phase03']['chrF++']:.2f} "
              f"BLEU={m['core9']['BLEU']:.2f} cap={s['cap']} ms/step={s['timing']['ms_per_step']:.2f}")
    return summary


def cmd_summarize(args) -> int:
    summarize_files(args.files, args.out, args.hf_predictions)
    return 0


# --- record -------------------------------------------------------------------------------------------------------
def summary_kind(data: dict) -> str | None:
    """What a JSON file of t5_ref.py is to record and package_mt.py --quality: "compare" (a dict "systems": compare's
    summary.json), "eval" (a dict "by_direction": a <name>.summary.json of eval / summarize) or None (verify, bench,
    ram, sensitivity: no predictions summarized)."""
    if isinstance(data.get("systems"), dict):
        return "compare"
    if isinstance(data.get("by_direction"), dict):
        return "eval"
    return None


def summary_graphs(data: dict) -> set[str | None]:
    """SHA-256 of the graphs behind an eval / summarize summary: its model_sha256 (merged_sources, since 2026-12-11),
    else the sha256 in the <name>.predictions.meta.json next to each prediction file it lists (None: no meta). record and
    package_mt.py --quality take the summary only when this is exactly {the model's SHA-256}."""
    if data.get("model_sha256"):
        return {data["model_sha256"]}
    graphs = set()
    for f in data.get("files") or []:
        path = REPO / str(f.get("path", ""))
        meta = path.with_name(path.name.removesuffix(".jsonl") + ".meta.json")
        graphs.add(json.loads(meta.read_text(encoding="utf-8")).get("sha256") if meta.is_file() else None)
    return graphs


def summary_entry(path: Path, model_sha256: str) -> dict:
    """Path + hash of a --summary file, its content inline: from a compare summary only the recorded model's system
    (matched by sha256), HF fp32 and Student v1; an eval / summarize summary only when its predictions come from the
    recorded model (summary_graphs, as package_mt.py --quality requires); any other JSON (verify, bench, ram,
    sensitivity) as it is."""
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = {"path": rel(path), "sha256": sha256_file(path)}
    kind = summary_kind(data) if isinstance(data, dict) else None
    graphs = summary_graphs(data) if kind == "eval" else set()
    if kind == "compare":
        systems = {n: s for n, s in data["systems"].items()
                   if n == "hf_fp32" or s.get("meta", {}).get("sha256") == model_sha256}
        entry["content"] = {"systems": systems, "student_v1": data.get("student_v1"), "metric_config": data.get("metric_config"),
                            "recorded_model_in_summary": len(systems) > ("hf_fp32" in systems)}
    elif kind == "eval" and graphs != {model_sha256}:
        found = sorted("no recorded graph" if g is None else str(g) for g in graphs)
        raise SystemExit(f"record: {rel(path)} summarizes predictions of {', '.join(found) or 'no recorded graph'}, not of "
                         f"the recorded model ({model_sha256}); an eval summary names its graph in model_sha256, an older "
                         "one in the .predictions.meta.json of each file it lists")
    else:
        entry["content"] = data
    return entry


def cmd_record(args) -> int:
    info = onnx_info(args.onnx)
    build = info["build"] or {}
    cand_manifest = json.loads((args.candidate / "manifest.json").read_text(encoding="utf-8"))
    files = {}
    for name, pinned in sorted(cand_manifest["files"].items()):
        p = args.candidate / name
        files[name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
        files[name]["matches_candidate_manifest"] = files[name] == {"bytes": pinned["bytes"], "sha256": pinned["sha256"]}
    handoff_sha = sha256_file(HANDOFF)
    graph_script = HERE / "build_t5_onnx.py"
    run = {
        "stage": "phase04_app_mt_core9_export", "model": Path(args.onnx).name, "model_sha256": info["sha256"],
        "model_bytes": info["bytes"], "variant": args.variant or build.get("variant"),
        "quantization": {k: build.get(k) for k in ("variant", "block", "clip", "accuracy_level", "quantization")},
        "graph_script": {"path": rel(graph_script), "sha256": sha256_file(graph_script),
                         "note": "script at record time; the model's doc_string holds the build parameters"},
        "candidate": {"path": rel(args.candidate), "manifest_sha256": sha256_file(args.candidate / "manifest.json"),
                      "files": files, "all_match": all(f["matches_candidate_manifest"] for f in files.values())},
        "handoff": {"path": rel(HANDOFF), "sha256": handoff_sha, "expected_sha256": HANDOFF_SHA256,
                    "match": handoff_sha == HANDOFF_SHA256},
        "summaries": [summary_entry(p, info["sha256"]) for p in (args.summary or [])],
        "decoding": {"strategy": "greedy", "max_new_tokens": MAX_NEW_TOKENS, "app_cap": "min(391, 2 x source ids + 20)",
                     "decoder": "tools/mt/t5_ref.py greedy (Kotlin T5Translator is its port)"},
        "runtime": runtime_info(),
        "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    write_json(args.out, run)
    print(f"MT_RECORD model={run['model']} bytes={run['model_bytes']} candidate_ok={run['candidate']['all_match']} "
          f"handoff_ok={run['handoff']['match']} -> {rel(args.out)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("verify", help="ONNX vs HF fp32 (greedy ids, teacher-forced log-probs)")
    p.add_argument("--onnx", type=Path, required=True)
    p.add_argument("--n", type=int, default=40, help="sentences per direction (alternating General / IT Validation)")
    p.add_argument("--teacher-forced", type=int, default=5, help="sentences per direction with the full teacher-forced check")
    p.add_argument("--per-set", type=int, default=100)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("compare", help="HF fp32 and ONNX variants on the same sample")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hf", action="store_true", help="also translate with HF fp32 (reference for exact match)")
    p.add_argument("--onnx", action="append", default=[], metavar="NAME=PATH")
    p.add_argument("--per-set", type=int, default=100, help="rows per Phase 03 set and direction")
    p.add_argument("--redo", action="store_true", help="translate again even if predictions of the same graph exist")
    p.add_argument("--teacher-forced", action="store_true",
                   help="also score each ONNX model teacher-forced along the HF fp32 outputs (top-1 agreement per step)")
    p = sub.add_parser("sensitivity", help="weight-only 4-bit sensitivity of the Linear groups (HF fp32, teacher-forced)")
    p.add_argument("--dir", type=Path, required=True, help="compare output (sample_rows.jsonl, hf_fp32.predictions.jsonl)")
    p.add_argument("--block", type=int, choices=(16, 32, 64), default=16)
    p.add_argument("--torch-threads", type=int, default=8)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("bench", help="interleaved timing of several ONNX models on the same sentences")
    p.add_argument("--onnx", action="append", required=True, metavar="NAME=PATH")
    p.add_argument("--n", type=int, default=40, help="sentences (alternating EN->VI / VI->EN from the compare sample)")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--per-set", type=int, default=100)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("ram", help="memory of one ONNX Runtime session per model (fresh process each)")
    p.add_argument("--onnx", action="append", default=[], metavar="NAME=PATH")
    p.add_argument("--child", help=argparse.SUPPRESS)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("eval", help="translate a whole JSONL")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--direction", choices=DIRECTIONS, help="for a Phase 03 prediction file")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--onnx", type=Path)
    src.add_argument("--hf", action="store_true")
    p.add_argument("--out", type=Path, required=True, help="<name>.predictions.jsonl")
    p.add_argument("--shard", help="i/n: every n-th row starting at i (merge with summarize)")
    p.add_argument("--limit", type=int)
    p = sub.add_parser("summarize", help="merge eval shards")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hf-predictions", type=Path, help="HF fp32 predictions of the same rows (exact match)")
    p = sub.add_parser("record", help="run.json for a packaged model")
    p.add_argument("--onnx", type=Path, required=True)
    p.add_argument("--variant")
    p.add_argument("--summary", type=Path, action="append")
    p.add_argument("--out", type=Path, required=True)
    for name, p in sub.choices.items():
        p.add_argument("--candidate", type=Path, default=CANDIDATE)
        if name in ("verify", "compare", "eval", "bench"):
            p.add_argument("--threads", type=int, default=2 if name in ("compare", "bench") else 0,
                           help="ONNX Runtime intra-op threads")
        if name in ("verify", "compare", "eval"):
            p.add_argument("--hf-use-cache", action="store_true",
                           help="HF generate with use_cache=True (faster; Core 9 evaluated with use_cache=False)")
    args = ap.parse_args()
    return {"verify": cmd_verify, "compare": cmd_compare, "sensitivity": cmd_sensitivity, "bench": cmd_bench,
            "ram": cmd_ram, "eval": cmd_eval, "summarize": cmd_summarize, "record": cmd_record}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
