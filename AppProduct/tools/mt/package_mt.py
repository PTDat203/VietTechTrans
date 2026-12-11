"""Package the Main-Core MT into app/src/main/assets/mt/ (Phase 04, app side).

--source core9 (default): Student v2 = Core 9th A10/10, one T5 graph for both directions, manifest schema 3.0
(docs/contracts/mt_package_v3.md), following Core's handoff guide
(Core/local_experiments/9th core/docs/phase03/TIEP_NHAN_APP_PRODUCT.md):
  1. check the handoff manifest's bytes against the guide's external SHA-256 before trusting any pin in it, then every
     file the package uses: candidate/manifest.json, the 7 candidate files (bytes and SHA-256, against the candidate
     manifest and the guide's table), the glossary bundle, the freeze and the validation/test reports;
  2. build the graph (build_t5_onnx.build; default q44_b16c, the recommendation of evidence/phase04/mt_core9_variants)
     and check it is the file evaluated there: the build is deterministic, so it must have the SHA-256 of
     <variant>.meta.json;
  3. export the tokenizer files (t5_tokenizer_fixtures.export_tokenizer_files) into tokenizer/;
  4. translate golden_prompts.json both ways with the packaged graph under the app cap (t5_ref.translate)
     -> golden.jsonl, which the Kotlin port must reproduce id for id (T5GoldenTest; DeviceCheck on a phone);
  5. copy the glossary bundle byte for byte (glossary.json) and LICENSE_NOTES.md;
  6. write the JVM fixtures with tools/mt/t5_tokenizer_fixtures.py (.cache/mt/fixtures/t5_tokenizer*) and add decode
     rows of the golden outputs;
  7. write manifest.json: sizes and SHA-256, the metrics of Core's validation/test reports, the pins.
  The package is assembled in .cache/mt/package_staging and swapped in at the end: a failed run keeps the installed one.
--source phase03: Student v1 (two MarianMT models, schema 2.0, docs/contracts/mt_package_v2.md), as before: per
  direction check the checkpoint tree hash against Core's main_core_decision.json, build the graph
  (build_marian_onnx.py, default q4r), copy source.spm, write vocab.txt, golden.jsonl (marian_ref.beam_search) and the
  tokenizer fixtures (.cache/mt/fixtures/<direction>_tokenizer.jsonl), then manifest.json.
Nothing here is committed: the weights stay in Core (git LFS / ignored), like the speech models. Any hash mismatch
stops the run with its reason; the last line on success is APP_MT_PACKAGE=PASS.

Usage (repo venv, from AppProduct):
  python -I tools/mt/package_mt.py [--variant q44_b16c] [--quality DIR]
  python -I tools/mt/package_mt.py --source phase03 [--variant q4r] [--quality evidence/phase04/mt_export_q4r]
Core 9 variants are named as in evidence/phase04/mt_core9_variants: fp32 or <q8|q4|q4r|q4re8|q44>_b<16|32|64>[c][_a0]
(c = per-block clipping search, _a0 = MatMulNBits accuracy_level 0).
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
REPO = APP.parent
CORE = REPO / "Core"
sys.path.insert(0, str(HERE))

import build_t5_onnx  # noqa: E402
import t5_ref  # noqa: E402
import t5_tokenizer_fixtures  # noqa: E402
from build_marian_onnx import build  # noqa: E402
from marian_ref import PREFIX, OnnxMarian, beam_search, collapse_repeats, read_jsonl  # noqa: E402

DEFAULT_OUT = APP / "app/src/main/assets/mt"
FIXTURES = APP / ".cache/mt/fixtures"

# ---------------------------------------------------------------- Student v1 (--source phase03, schema 2.0)

DECISION_REL = "Core/evidence/phase03/main_core_decision.json"
EXPECTED_GENERATION = {"max_length": 512, "renormalize_logits": True}  # num_beams is per direction (4 / 6)
# Package variant -> build_marian_onnx.build(variant, block, clip). q4b16c since 2026-10-08 (DR-07 §13): ONNX
# Runtime 1.30 has a fast 8-bit kernel on ARM only with dotprod/i8mm; without them q8 dequantizes every
# weight matrix on every decoder step (15-30 s per sentence on such phones). 4-bit has ARM kernels for all.
# q4r since 2026-10-08 (DR-07 §14): the 4-bit LM head cost most of the remaining quality; storing it as 4-bit +
# 4-bit residual keeps 8-bit precision there with 4-bit kernels only.
VARIANTS = {"fp32": ("fp32", 32, False), "q8": ("q8", 32, False), "q4b16c": ("q4", 16, True), "q4r": ("q4r", 16, True)}
QUANTIZATION = {
    "q8": {"method": "matmul_nbits", "bits": 8, "block_size": 32, "symmetric": False, "clip_search": False, "accuracy_level": 4,
           "note": "8-bit weights per block of 32; activations quantized per block at compute time"},
    "q4b16c": {"method": "matmul_nbits", "bits": 4, "block_size": 16, "symmetric": False, "clip_search": True, "accuracy_level": 4,
               "note": "4-bit weights per block of 16, clipping range per block chosen for the least squared error; "
                       "int8 compute where the CPU has it (dotprod), fp32 compute otherwise"},
    "q4r": {"method": "matmul_nbits", "bits": 4, "block_size": 16, "symmetric": False, "clip_search": True, "accuracy_level": 4,
            "lm_head": "4-bit + 4-bit residual (two MatMulNBits, summed); embedding lookup uses both",
            "note": "as q4b16c for every Linear; the tied embedding / LM head is W ~ Q1 + Q2 with Q2 quantizing W - Q1"},
}
# The license notes of the Student v1 package (tools/mt/LICENSE_NOTES.md now describes Student v2).
PHASE03_LICENSE_NOTES = """\
# Giấy phép gói dịch (Main-Core Phase 03)

Gói này chứa hai mô hình dịch đã chuyển sang ONNX và lượng tử hoá 8-bit cho điện thoại.
Trọng số gốc nằm ở `Core/models/phase03/` (không phát tán trong repo).

| Thành phần | Nguồn | Giấy phép |
|---|---|---|
| Kiến trúc và trọng số khởi tạo Student EN→VI | `Helsinki-NLP/opus-mt-en-vi` rev `989c9fb9ec63987901022baf0182dcec3e149be6` | Apache-2.0 |
| Kiến trúc và trọng số khởi tạo Student VI→EN | `Helsinki-NLP/opus-mt-vi-en` rev `c8d2853e77f5fae31124d993e0b35176b1c8914e` | Apache-2.0 |
| Teacher dùng để chưng cất (sequence-level KD) | `VietAI/envit5-translation` + LoRA Phase 02 | OpenRAIL |
| Tokenizer (`source.spm`, `vocab.txt`) | Đi kèm hai checkpoint OPUS-MT | Apache-2.0 |
| Dữ liệu IT dùng để train | Core Phase 01 (xem manifest dữ liệu của Core) | Theo từng nguồn dữ liệu |

Ghi chú:

- Student học từ bản dịch do Teacher sinh ra. Giấy phép OpenRAIL coi mô hình tạo ra bằng
  chưng cất từ đầu ra của mô hình gốc là "Derivative of the Model", nên các giới hạn sử dụng
  (use-based restrictions) của OpenRAIL đi kèm gói này. App là đồ án phi thương mại.
- Giữ thông báo Apache-2.0 và ghi công Helsinki-NLP (OPUS-MT), VietAI (EnViT5).
- Chuyển đổi và lượng tử hoá: `AppProduct/tools/mt/build_marian_onnx.py`; đóng gói:
  `AppProduct/tools/mt/package_mt.py`.
"""

# ---------------------------------------------------------------- Student v2 (--source core9, schema 3.0)

CORE9_RUN_REL = "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001"
CORE9_RUN = REPO / CORE9_RUN_REL
CORE9_CANDIDATE = CORE9_RUN / "candidate"
CORE9_HANDOFF_REL = CORE9_RUN_REL + "/handoff/phase04-handoff.json"
# Pins of the handoff guide (TIEP_NHAN_APP_PRODUCT.md): §1 the handoff manifest's bytes (external hash: check it
# before trusting the pins inside), §2 candidate/manifest.json, the glossary bundle and the table of the 7 candidate files.
CORE9_HANDOFF_SHA256 = "88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2"
CORE9_CANDIDATE_MANIFEST_SHA256 = "7eb59ceda217f983474de8ca3ec04ffffb0cec048724673330294b552352df9c"
CORE9_GLOSSARY_SHA256 = "5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472"
CORE9_CANDIDATE_FILES = {  # name -> (bytes, sha256)
    "config.json": (1733, "f8bac1b92a8cfb505b59c5f37bb3568e25cdaefd2443dcb71035b7336dc2ca5f"),
    "generation_config.json": (149, "34f49d5043dafc40ac0f60a26f3ba19690bd2f2f4ea4957bdafa51d05feee63e"),
    "model.safetensors": (547073016, "c1b9fcda2796a827bbf1e44c2f4eea24976e018ffc93eb2e40c6bce55c8bd8ef"),
    "special_tokens_map.json": (1164, "5fba4efb01c8bf3599a86cbf4ad1164688baed1ce88a1fc691a93ecbbc150b4a"),
    "spiece.model": (1102207, "3b4eda923bbac1726e8fda66254a8783ecc705be5577149ee8c98074efdb5de5"),
    "tokenizer.json": (6407863, "a8e295fc68ea5e19e71dd40c0a235388a9003412b0501f9a068845d4d0e5d7e6"),
    "tokenizer_config.json": (7152, "ef3eda1059e41f3a40edf148131e4b2d0620e683cf6a36c915d8889856a42322"),
}
CORE9_PACKAGE_PREFIX = "vtt-core9-a10-"
CORE9_PACKAGE_VERSION = "2.0.0"
# evidence/phase04/mt_core9_variants/README.md: closest to HF fp32 of the graphs every supported phone can run.
CORE9_DEFAULT_VARIANT = "q44_b16c"
CORE9_EVIDENCE = APP / "evidence/phase04/mt_core9_variants"
CORE9_VARIANT_RE = re.compile(r"(?P<base>q8|q4|q4r|q4re8|q44)_b(?P<block>16|32|64)(?P<clip>c?)(?P<a0>_a0)?")
STAGING = APP / ".cache/mt/package_staging"
# Keys of the model's build parameters (doc_string of build_t5_onnx.build), also the "quantization" of the evidence
# run.json written by t5_ref.py record: tools/check_apk.py compares them.
QUANT_KEYS = ("variant", "block", "clip", "accuracy_level", "quantization")
CORE9_QUANT_NOTES = {
    "fp32": "no quantization (the graph that proves parity with Hugging Face)",
    "q8": "every Linear and the lm_head 8-bit (MatMulNBits); embedding rows from an 8-bit table",
    "q4": "every Linear, the lm_head and the embedding rows 4-bit",
    "q4r": "every Linear 4-bit; lm_head and embedding rows 4-bit + 4-bit residual (two MatMulNBits summed)",
    "q4re8": "every Linear 4-bit; lm_head 4-bit + 4-bit residual; embedding rows from an 8-bit table (block 64)",
    "q44": "every Linear and the lm_head 4-bit + 4-bit residual (two 4-bit MatMulNBits summed: close to 8-bit precision "
           "with 4-bit kernels only); embedding rows from an 8-bit table (block 64)",
}
GENERATION_CONFIG_KEYS = {"_from_model_config", "decoder_start_token_id", "eos_token_id", "pad_token_id", "transformers_version"}
REVISION_RE = re.compile(r"(?:^|/)(r\d+)(?:/|$)")  # as glossary.Glossary.parse in the app


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_tree(directory: Path) -> str:
    """Same algorithm as Core/tools/run_phase03_teacher_targets.py."""
    digest = hashlib.sha256()
    for path in sorted(item for item in directory.rglob("*") if item.is_file()):
        digest.update(path.relative_to(directory).as_posix().encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        digest.update(b"\0")
    return digest.hexdigest()


def load_decision(ref: str) -> tuple[dict, str, str]:
    """From the working tree if present, else from git (the decision lives on `main`)."""
    path = REPO / DECISION_REL
    if path.is_file():
        data, source = path.read_bytes(), DECISION_REL
    else:
        data = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{DECISION_REL}"], capture_output=True, check=True).stdout
        commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", ref], capture_output=True, check=True, text=True).stdout.strip()
        source = f"git {commit}:{DECISION_REL}"
    return json.loads(data), hashlib.sha256(data).hexdigest(), source


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def fixture_texts(direction: str, prompts: dict) -> list[str]:
    """Edge cases + all General Validation + every 4th IT Validation source (Core data, not committed)."""
    src = "en" if direction == "en_to_vi" else "vi"
    texts = list(prompts["tokenizer_edge_cases"]) + list(prompts[direction])
    general = CORE / "data/processed/general_validation_en_vi/general_validation.jsonl"
    it_val = CORE / "data/processed/it_en_vi/validation.jsonl"
    if general.is_file():
        texts += [r[src] for r in read_jsonl(general)]
    if it_val.is_file():
        texts += [r[f"{src}_clean"] for r in read_jsonl(it_val)[::4]]
    return texts


def package_direction(direction: str, d: dict, args, prompts: dict) -> dict:
    from transformers import AutoTokenizer

    if d["status"] != "frozen_for_phase04":
        raise SystemExit(f"{direction}: decision status is {d['status']}, not frozen_for_phase04")
    ckpt = CORE / d["checkpoint"]["path"]
    tree = sha256_tree(ckpt)
    if tree != d["checkpoint"]["sha256_tree"]:
        raise SystemExit(f"{direction}: checkpoint tree hash {tree} differs from the decision")
    gen_cfg = json.loads((ckpt / "generation_config.json").read_text(encoding="utf-8"))
    for key, value in EXPECTED_GENERATION.items():
        if gen_cfg.get(key) != value:
            raise SystemExit(f"{direction}: generation_config {key}={gen_cfg.get(key)} is not supported by the app")
    pad, eos, start = gen_cfg["pad_token_id"], gen_cfg["eos_token_id"], gen_cfg["decoder_start_token_id"]
    if gen_cfg.get("bad_words_ids") != [[pad]] or gen_cfg.get("forced_eos_token_id") != eos:
        raise SystemExit(f"{direction}: unexpected bad_words_ids/forced_eos_token_id")

    out = args.out / direction
    out.mkdir(parents=True, exist_ok=True)
    import onnx
    variant, block, clip = VARIANTS[args.variant]
    onnx.save_model(build(ckpt, variant, block=block, clip=clip), out / "model.onnx")
    shutil.copyfile(ckpt / "source.spm", out / "source.spm")
    vocab = json.loads((ckpt / "vocab.json").read_text(encoding="utf-8"))
    tokens = sorted(vocab, key=vocab.get)
    if [vocab[t] for t in tokens] != list(range(len(tokens))) or any(("\n" in t or "\r" in t) for t in tokens):
        raise SystemExit(f"{direction}: vocab.json ids are not 0..V-1 or a token contains a line break")
    (out / "vocab.txt").write_text("\n".join(tokens) + "\n", encoding="utf-8", newline="\n")

    tok = AutoTokenizer.from_pretrained(ckpt, local_files_only=True)
    model = OnnxMarian(out / "model.onnx")
    golden = []
    for prompt in prompts[direction]:
        ids = tok(PREFIX[direction] + prompt)["input_ids"]
        gen = beam_search(model, ids, start, eos, num_beams=gen_cfg["num_beams"], max_length=gen_cfg["max_length"])
        golden.append({"source": prompt, "input_ids": ids, "output_ids": gen, "text": tok.decode(gen, skip_special_tokens=True)})
    write_jsonl(out / "golden.jsonl", golden)
    fixtures = [{"text": t, "ids": tok(PREFIX[direction] + t)["input_ids"]} for t in fixture_texts(direction, prompts)]
    fixtures += [{"decode_ids": g["output_ids"], "text": g["text"]} for g in golden]
    write_jsonl(APP / ".cache/mt/fixtures" / f"{direction}_tokenizer.jsonl", fixtures)
    print(f"{direction}: model {(out / 'model.onnx').stat().st_size / 1e6:.1f} MB, golden {len(golden)}, fixtures {len(fixtures)}")

    quality = {"phase03_checkpoint": {
        role: {"rows": e["rows"], "chrF++": e["student_metrics"]["chrF++"], "sacreBLEU": e["student_metrics"]["sacreBLEU"]}
        for role, e in d["evaluation"].items()}}
    if args.quality:
        exported = {}
        for role in ("selection_validation", "general_validation"):
            path = args.quality / f"{direction}_{role}.summary.json"
            if path.is_file():
                exported[role] = json.loads(path.read_text(encoding="utf-8")) | {"summary_sha256": sha256_file(path)}
        quality["exported"] = exported or None
    return {
        "model": f"{direction}/model.onnx",
        "tokenizer": {
            "type": "marian_sentencepiece_unigram", "source_spm": f"{direction}/source.spm", "vocab": f"{direction}/vocab.txt",
            "vocab_size": len(tokens), "eos_id": eos, "unk_id": vocab["<unk>"], "pad_id": pad,
        },
        "input_prefix": PREFIX[direction],
        "generation": {
            "strategy": "beam_search", "num_beams": gen_cfg["num_beams"], "max_length": gen_cfg["max_length"],
            "length_penalty": gen_cfg.get("length_penalty", 1.0), "early_stopping": gen_cfg.get("early_stopping", False),
            "decoder_start_token_id": start, "eos_token_id": eos, "forced_eos_token_id": eos,
            "bad_words_ids": [[pad]], "renormalize_logits": True,
        },
        "input_length_policy": {"max_input_tokens": json.loads((ckpt / "config.json").read_text())["max_position_embeddings"],
                                "on_exceed": "split_sentences"},
        "source_checkpoint": {"run_id": d["run_id"], "path": d["checkpoint"]["path"], "sha256_tree": tree, "student": d["student"]},
        "golden_file": f"{direction}/golden.jsonl",
        "quality": quality,
    }


def package_phase03(args) -> int:
    """Student v1: two MarianMT graphs, manifest schema 2.0."""
    import onnxruntime

    decision, decision_sha, decision_source = load_decision(args.decision_ref)
    prompts = json.loads((HERE / "golden_prompts.json").read_text(encoding="utf-8"))
    if args.out.exists():
        shutil.rmtree(args.out)
    directions = {direction: package_direction(direction, decision["decisions"][direction], args, prompts) for direction in PREFIX}
    (args.out / "LICENSE_NOTES.md").write_text(PHASE03_LICENSE_NOTES, encoding="utf-8", newline="\n")

    files = [{"path": p.relative_to(args.out).as_posix(), "bytes": p.stat().st_size, "sha256": sha256_file(p)}
             for p in sorted(args.out.rglob("*")) if p.is_file()]
    manifest = {
        "schema_version": "2.0",
        "package_id": f"vtt-main-core-phase03-{args.variant}",
        "package_version": "1.0.0",
        "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "model_role": "main_core",
        "architecture": "MarianMT",
        "runtime": {"engine": "onnxruntime", "engine_version": onnxruntime.__version__, "execution_provider": "cpu",
                    "abis": ["arm64-v8a", "x86_64"], "opset": 17, "graph": "tools/mt/build_marian_onnx.py"},
        "quantization": QUANTIZATION.get(args.variant, {"method": "none"}),
        "input_normalization": "phase01_nfc_whitespace_v1",
        "directions": directions,
        "files": files,
        "core_refs": [{"path": DECISION_REL, "sha256": decision_sha, "source": decision_source}],
        "license_notes": "LICENSE_NOTES.md",
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    total = sum(f["bytes"] for f in files) / 1e6
    print(f"APP_MT_PACKAGE=PASS variant={args.variant} files={len(files)} total={total:.1f} MB -> {args.out}")
    return 0


# ---------------------------------------------------------------- Student v2 helpers

def rel(path: Path) -> str:
    """Path relative to the repo root, as manifests and evidence record it."""
    try:
        return Path(path).resolve().relative_to(REPO).as_posix()
    except ValueError:
        return Path(path).as_posix()


def dig(data, *keys):
    """data[k1][k2]..., or None when a level is missing or not an object."""
    for key in keys:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def need(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f"core9: {message}")


def pinned_bytes(path: Path, sha256: str, what: str) -> bytes:
    """Bytes of a pinned file; stops when it is missing or another file (another run, a git-lfs pointer)."""
    need(path.is_file(), f"{what}: {rel(path)} is missing")
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    need(actual == sha256, f"{what}: {rel(path)} has sha256 {actual}, pinned {sha256}")
    return data


def pinned_json(path: Path, sha256: str, what: str) -> dict:
    return json.loads(pinned_bytes(path, sha256, what).decode("utf-8"))


def check_pinned_file(path: Path, size: int, sha256: str, what: str) -> None:
    """Size first (a git-lfs pointer is a few hundred bytes), then the streamed SHA-256."""
    need(path.is_file(), f"{what}: {rel(path)} is missing")
    actual_size = path.stat().st_size
    need(actual_size == size, f"{what}: {rel(path)} is {actual_size} bytes, pinned {size} (git-lfs pointer or another file)")
    actual = sha256_file(path)
    need(actual == sha256, f"{what}: {rel(path)} has sha256 {actual}, pinned {sha256}")


def verify_core9() -> dict:
    """Checklist item 3 of the handoff guide: the handoff bytes against the external hash, then every pin the package
    uses, each file against its pin (refs resolve against the Phase 3 run, guide §1). Nothing is repinned."""
    handoff = pinned_json(CORE9_RUN / "handoff/phase04-handoff.json", CORE9_HANDOFF_SHA256, "handoff manifest")
    need(handoff.get("kind") == "phase04-student-handoff", f"handoff kind {handoff.get('kind')!r}")
    need(dig(handoff, "binding", "run_id") == CORE9_RUN.name, f"handoff run {dig(handoff, 'binding', 'run_id')!r}")
    need(handoff.get("model_ref") == f"jobs/phase03/{CORE9_RUN.name}/candidate", f"handoff model_ref {handoff.get('model_ref')!r}")
    cand_pin, glossary_pin = dig(handoff, "binding", "candidate"), handoff.get("glossary")
    need(cand_pin == {"ref": "candidate/manifest.json", "sha256": CORE9_CANDIDATE_MANIFEST_SHA256},
         f"handoff binding.candidate {cand_pin} is not the guide's candidate manifest {CORE9_CANDIDATE_MANIFEST_SHA256}")
    need(glossary_pin == {"ref": "lookup/package.json", "sha256": CORE9_GLOSSARY_SHA256},
         f"handoff glossary {glossary_pin} is not the guide's bundle {CORE9_GLOSSARY_SHA256}")

    candidate = pinned_json(CORE9_RUN / cand_pin["ref"], cand_pin["sha256"], "candidate manifest")
    listed = {name: (dig(f, "bytes"), dig(f, "sha256")) for name, f in (candidate.get("files") or {}).items()}
    diff = sorted(set(listed.items()) ^ set(CORE9_CANDIDATE_FILES.items()))
    need(not diff, f"candidate/manifest.json files differ from the guide's 7-file table: {diff}")
    for name, (size, sha) in CORE9_CANDIDATE_FILES.items():
        check_pinned_file(CORE9_CANDIDATE / name, size, sha, f"candidate {name}")

    glossary = pinned_bytes(CORE9_RUN / glossary_pin["ref"], glossary_pin["sha256"], "glossary bundle")
    freeze_pin, test_pin = handoff["freeze"], handoff["test"]
    freeze = pinned_json(CORE9_RUN / freeze_pin["ref"], freeze_pin["sha256"], "freeze")
    val_pin = dig(freeze, "evidence", "validation")
    reports = {"validation": (CORE9_RUN / val_pin["ref"], pinned_json(CORE9_RUN / val_pin["ref"], val_pin["sha256"], "validation report")),
               "test": (CORE9_RUN / test_pin["ref"], pinned_json(CORE9_RUN / test_pin["ref"], test_pin["sha256"], "test report"))}
    for split, (path, report) in reports.items():
        need(report.get("split") == split and dig(report, "binding", "candidate", "sha256") == CORE9_CANDIDATE_MANIFEST_SHA256,
             f"{rel(path)} is not the {split} report of this candidate")
    return {"handoff": handoff, "candidate": candidate, "glossary": glossary, "reports": reports}


def core9_variant(label: str) -> tuple[str, int, bool, int]:
    """Variant label (evidence/phase04/mt_core9_variants naming) -> build_t5_onnx.build (variant, block, clip, accuracy_level)."""
    if label == "fp32":
        return "fp32", 32, False, 4
    m = CORE9_VARIANT_RE.fullmatch(label)
    if m is None:
        raise SystemExit(f"--variant {label!r}: expected fp32 or <q8|q4|q4r|q4re8|q44>_b<16|32|64>[c][_a0], "
                         f"e.g. {CORE9_DEFAULT_VARIANT}")
    return m["base"], int(m["block"]), bool(m["clip"]), 0 if m["a0"] else 4


def core9_generation(gen_cfg: dict, reports: dict) -> dict:
    """Greedy decoding as Core evaluated it (protocol.decoding of the reports) with the candidate's ids. A generation
    setting the app's greedy port (t5.Greedy.kt = t5_ref.greedy) does not implement stops the packaging."""
    extra = sorted(set(gen_cfg) - GENERATION_CONFIG_KEYS)
    need(not extra, f"generation_config.json sets {extra}: the app's greedy decoder does not implement them")
    decoding = dig(reports["test"][1], "protocol", "decoding")
    need(decoding == dig(reports["validation"][1], "protocol", "decoding"), "validation and test reports decode differently")
    need(decoding.get("num_beams") == 1 and decoding.get("do_sample") is False, f"Core decoding {decoding} is not greedy")
    need(decoding.get("max_new_tokens") == t5_ref.MAX_NEW_TOKENS,
         f"Core max_new_tokens {decoding.get('max_new_tokens')}, t5_ref decodes with {t5_ref.MAX_NEW_TOKENS}")
    ids = (gen_cfg.get("decoder_start_token_id"), gen_cfg.get("eos_token_id"), gen_cfg.get("pad_token_id"))
    need(ids == (t5_ref.START_ID, t5_ref.EOS_ID, t5_ref.PAD_ID), f"generation ids (start, eos, pad) {ids}")
    return {"strategy": "greedy", "max_new_tokens": decoding["max_new_tokens"], "decoder_start_token_id": ids[0],
            "eos_token_id": ids[1], "pad_token_id": ids[2]}


def core9_quantization(build_params: dict) -> dict:
    """The build parameters of the graph (QUANT_KEYS, as the evidence run.json records them) and a readable note."""
    variant = build_params.get("variant")
    q = {"method": "none" if variant == "fp32" else "matmul_nbits", **{k: build_params.get(k) for k in QUANT_KEYS}}
    note = CORE9_QUANT_NOTES[variant]
    if variant != "fp32":
        if build_params.get("clip"):
            note += "; clipping range per block chosen for the least squared error"
        note += ("; activations quantized per block at compute time, int8 kernels where the CPU has them (dotprod/i8mm), "
                 "fp32 compute otherwise" if build_params.get("accuracy_level") == 4 else "; fp32 compute (accuracy_level 0)")
    return q | {"note": note}


def core9_golden(model_path: Path, tok, prompts: dict, max_new_tokens: int) -> list[dict]:
    """golden.jsonl: each hand-written prompt as the app translates it (t5_ref.translate, app cap R10; 2 intra-op
    threads like T5GoldenTest and the variant evidence): ids in and out, the R10 flags, the decoded text (raw_text),
    Core's B ("prediction": output prefix removed) and the text after the app's repeat cleanup R11 ("text").
    No timings: the same graph gives the same file."""
    model = t5_ref.OnnxT5(model_path, threads=2)
    rows = []
    for direction in t5_ref.DIRECTIONS:
        for source in prompts[direction]:
            r = t5_ref.translate(model, tok, direction, source, app_policy=True, max_new_tokens=max_new_tokens)
            rows.append({"direction": direction, "source": source, "input_ids": r["input_ids"], "output_ids": r["output_ids"],
                         "eos_found": r["eos_found"], "cap_hit": r["cap_hit"], "unfinished": r["unfinished"],
                         "max_new_tokens": r["max_new_tokens"], "raw_text": r["raw_prediction"],
                         "prediction": r["prediction"], "text": collapse_repeats(r["prediction"])})
    del model
    return rows


def core9_fixtures(tok, golden: list[dict]) -> dict:
    """JVM fixtures: the CLI of t5_tokenizer_fixtures.py (same export function as the package's tokenizer/, so the
    parity test checks the files the app ships) plus decode rows of the golden outputs (generated ids with the output
    prefix and </s>, which no tokenizer-made row has)."""
    proc = subprocess.run([sys.executable, "-I", str(HERE / "t5_tokenizer_fixtures.py"), "--candidate", str(CORE9_CANDIDATE),
                           "--out", str(FIXTURES)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise SystemExit(f"core9: t5_tokenizer_fixtures.py failed (exit {proc.returncode}):\n{proc.stderr[-3000:]}")
    try:
        stats = json.loads(proc.stdout)
    except ValueError:
        stats = {}
    rows = t5_tokenizer_fixtures.decode_rows(tok, [g["output_ids"] for g in golden])
    need(all(r["text"] == g["raw_text"] for r, g in zip(rows, golden)), "decoded golden outputs differ from raw_text")
    path = FIXTURES / "t5_tokenizer.jsonl"
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r | {"kind": "golden_output_decode"}, ensure_ascii=False) + "\n")
    return {"rows": (stats.get("fixture_rows") or 0) + len(rows), "golden_decode_rows": len(rows), "file": rel(path)}


def core_report_quality(path: Path, report: dict) -> dict:
    """Metrics of a Core 9 report (all rows and per group, as Core scored them), with the report's sha256."""
    def metric(m: dict) -> dict:
        return {"chrF++": m["chrf++"], "BLEU": m["bleu"], "count": m["count"]}

    out = {"report": rel(path), "sha256": sha256_file(path), "rows": report.get("count"),
           "source_max_tokens": dig(report, "protocol", "source_max_tokens")}
    for direction, groups in report["metrics"].items():
        stats = dig(report, "generation_statistics", "by_direction", direction, "all") or {}
        out[direction] = metric(groups["all"]) | {
            "cap_hits": stats.get("cap_hits"), "without_eos": stats.get("without_eos"),
            "groups": {group: metric(m) for group, m in groups.items() if group != "all"}}
    signatures = dig(report, "metrics", "en_to_vi", "all", "signatures") or {}
    out["signatures"] = {"chrF++": signatures.get("chrf++"), "BLEU": signatures.get("bleu")}
    return out


def compact_direction(by_direction: dict) -> dict:
    """One direction of t5_ref.summarize_rows: app-policy chrF++/BLEU of all rows and each set/group, cap counts."""
    out = {}
    for part, res in by_direction.items():
        m = dig(res, "app_policy")
        if isinstance(m, dict) and "core9" in m:
            out[part] = {"rows": m["rows"], "chrF++": m["core9"]["chrF++"], "BLEU": m["core9"]["BLEU"]}
    for key in ("cap", "exact_vs_hf"):
        if key in by_direction:
            out[key] = by_direction[key]
    return out


def core9_exported(folder: Path, model_sha: str) -> dict:
    """quality.exported: the t5_ref.py summaries in folder (eval/summarize: <name>.summary.json; compare: summary.json),
    each of which must come from the packaged graph (matched by SHA-256). t5_ref.py record classifies and accepts them
    with the same helpers (t5_ref.summary_kind, t5_ref.summary_graphs)."""
    paths = sorted(folder.glob("*summary.json"))
    need(bool(paths), f"--quality {folder}: no *summary.json")
    summaries = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        entry = {"file": rel(path), "sha256": sha256_file(path)}
        kind = t5_ref.summary_kind(data)
        if kind == "compare":  # compare: pick the packaged graph's system
            names = [n for n, s in data["systems"].items() if dig(s, "meta", "sha256") == model_sha]
            need(bool(names), f"{rel(path)}: no system was computed with the packaged model.onnx ({model_sha})")
            entry["system"] = names[0]
            by_direction = data["systems"][names[0]].get("by_direction") or {}
        elif kind == "eval":  # eval / summarize: every prediction file from this graph
            # The summary names its graph since 2026-12-11 (t5_ref.merged_sources); older ones only through the
            # <name>.predictions.meta.json next to each prediction file.
            shas = t5_ref.summary_graphs(data)
            need(shas == {model_sha}, f"{rel(path)}: predictions come from {sorted(map(str, shas))}, not the packaged "
                                      f"model.onnx ({model_sha})")
            by_direction = data["by_direction"]
        else:
            raise SystemExit(f"core9: {rel(path)} is not a t5_ref.py summary")
        entry["by_direction"] = {d: compact_direction(v) for d, v in by_direction.items()}
        summaries.append(entry)
    return {"model_sha256": model_sha, "summaries": summaries}


def git_commit(path_rel: str) -> str | None:
    """Short hash of the last commit that touched path_rel (None without git)."""
    try:
        out = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%h", "--", path_rel],
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return out or None


def install(staging: Path, out: Path) -> None:
    """Swap the finished package in. The installed one is moved aside by a rename only (next to it, so on the same
    drive): when a file in it is in use (Windows), it stays whole and the run stops, the new package complete in
    staging. It is deleted once the new one is in place."""
    previous = out.with_name(out.name + ".previous")
    if previous.exists():
        shutil.rmtree(previous)
    if out.exists():
        try:
            os.replace(out, previous)
        except OSError as exc:
            raise SystemExit(f"core9: cannot move {out} aside ({exc}); close what uses it and run again "
                             f"(the new package is complete in {staging})") from None
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staging), str(out))
    except OSError:
        if previous.exists() and not out.exists():
            os.replace(previous, out)
        raise
    if previous.exists():
        shutil.rmtree(previous)


def package_core9(args) -> int:
    """Student v2 = Core 9th A10/10: one T5 graph for both directions, manifest schema 3.0 (module docstring)."""
    import onnx
    import onnxruntime

    label = args.variant
    variant, block, clip, accuracy_level = core9_variant(label)
    need(args.out.resolve() != STAGING.resolve(), f"--out must not be the staging folder {rel(STAGING)}")
    core = verify_core9()
    print(f"core9: handoff {CORE9_HANDOFF_SHA256[:12]}… = external hash; candidate manifest, {len(CORE9_CANDIDATE_FILES)} "
          f"candidate files, glossary bundle, freeze, validation and test reports match their pins")
    config = json.loads((CORE9_CANDIDATE / "config.json").read_text(encoding="utf-8"))
    gen_cfg = json.loads((CORE9_CANDIDATE / "generation_config.json").read_text(encoding="utf-8"))
    generation = core9_generation(gen_cfg, core["reports"])
    prompts = json.loads((HERE / "golden_prompts.json").read_text(encoding="utf-8"))
    for direction, (input_prefix, output_prefix) in {"en_to_vi": ("en: ", "vi:"), "vi_to_en": ("vi: ", "en:")}.items():
        need((t5_ref.PREFIX[direction], t5_ref.OUTPUT_LANG[direction] + ":") == (input_prefix, output_prefix),
             f"t5_ref prefixes of {direction} differ from the contract")

    if STAGING.exists():
        shutil.rmtree(STAGING)
    (STAGING / "tokenizer").mkdir(parents=True)

    # 1. Graph: checked like build_t5_onnx.py's CLI, then against the evaluated file of the same variant.
    model = build_t5_onnx.build(CORE9_CANDIDATE, variant, block=block, clip=clip, accuracy_level=accuracy_level)
    build_params = json.loads(model.doc_string)
    opset = next(o.version for o in model.opset_import if o.domain in ("", "ai.onnx"))
    domains = sorted({n.domain or "" for a in model.graph.node[0].attribute for n in a.g.node})
    need(set(domains) <= {"", "com.microsoft"}, f"ops outside the default ONNX domain and com.microsoft: {domains}")
    model_path = STAGING / "model.onnx"
    onnx.save_model(model, model_path)
    del model
    gc.collect()
    onnx.checker.check_model(str(model_path))
    model_sha = sha256_file(model_path)
    need(build_params.get("model_safetensors_sha256") == CORE9_CANDIDATE_FILES["model.safetensors"][1],
         "the graph was built from another model.safetensors")
    meta_path = CORE9_EVIDENCE / f"{label}.meta.json"
    evaluated = json.loads(meta_path.read_text(encoding="utf-8")).get("sha256") if meta_path.is_file() else None
    need(evaluated in (None, model_sha), f"model.onnx sha256 {model_sha} is not the graph evaluated as {label} "
                                         f"({evaluated}, {rel(meta_path)}); evaluate this build before packaging it")
    print(f"core9: model.onnx {label} {model_path.stat().st_size / 1e6:.1f} MB, sha256 {model_sha[:12]}… "
          + (f"= evaluated graph ({rel(meta_path)})" if evaluated else "(no evaluation of this variant in "
             f"{rel(CORE9_EVIDENCE)})"))

    # 2. Tokenizer files, the ids the package declares, and the graph's vocabulary.
    meta = t5_tokenizer_fixtures.export_tokenizer_files(CORE9_CANDIDATE / "tokenizer.json", STAGING / "tokenizer", meta_file=False)
    need(meta["vocab_size"] == config["vocab_size"], f"tokenizer vocab {meta['vocab_size']} != model vocab {config['vocab_size']}")
    need((meta["pad_id"], meta["eos_id"]) == (generation["pad_token_id"], generation["eos_token_id"]),
         f"tokenizer pad/eos {(meta['pad_id'], meta['eos_id'])} differ from generation_config")
    vocab_lines = (STAGING / "tokenizer/vocab.txt").read_bytes().count(b"\n")
    need(vocab_lines == meta["vocab_size"], f"vocab.txt has {vocab_lines} lines for {meta['vocab_size']} tokens")

    # 3. Golden rows and 4. glossary + license notes.
    tok = t5_ref.load_tokenizer(CORE9_CANDIDATE)
    golden = core9_golden(model_path, tok, prompts, generation["max_new_tokens"])
    write_jsonl(STAGING / "golden.jsonl", golden)
    unfinished = [g["source"] for g in golden if g["unfinished"]]
    per_direction = ", ".join(f"{d} {sum(g['direction'] == d for g in golden)}" for d in t5_ref.DIRECTIONS)
    print(f"core9: golden {len(golden)} rows ({per_direction}), unfinished {len(unfinished)}"
          + (f": {unfinished}" if unfinished else ""))
    (STAGING / "glossary.json").write_bytes(core["glossary"])
    need(sha256_file(STAGING / "glossary.json") == CORE9_GLOSSARY_SHA256, "glossary.json changed while copying")
    bundle = json.loads(core["glossary"].decode("utf-8"))
    need(bundle.get("kind") == "phase03-glossary-bundle" and bundle.get("schema_version") == 1,
         f"glossary bundle kind {bundle.get('kind')!r} schema {bundle.get('schema_version')!r} (the app reads phase03-glossary-bundle 1)")
    refs = [dig(bundle, "revision_binding", "update_ref"), bundle.get("package_ref"), dig(bundle, "revision_binding", "package_ref")]
    revision = next((m.group(1) for ref in refs if isinstance(ref, str) for m in [REVISION_RE.search(ref)] if m), None)
    shutil.copyfile(HERE / "LICENSE_NOTES.md", STAGING / "LICENSE_NOTES.md")
    # Before the fixtures: a --quality folder that does not describe this graph stops the run here.
    quality = {"core_reports": {split: core_report_quality(path, report) for split, (path, report) in core["reports"].items()},
               "exported": core9_exported(args.quality, model_sha) if args.quality else None}

    # 5. JVM fixtures (outside the package).
    fixtures = core9_fixtures(tok, golden)
    print(f"core9: JVM fixtures {fixtures['rows']} rows (+{fixtures['golden_decode_rows']} golden decode rows) -> {fixtures['file']}")

    # 6. Manifest (contract §3).
    files = sorted(({"path": p.relative_to(STAGING).as_posix(), "bytes": p.stat().st_size, "sha256": sha256_file(p)}
                    for p in STAGING.rglob("*") if p.is_file()), key=lambda f: f["path"])
    test_report = core["reports"]["test"][1]
    manifest = {
        "schema_version": "3.0",
        "package_id": CORE9_PACKAGE_PREFIX + label,
        "package_version": CORE9_PACKAGE_VERSION,
        "created_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "model_role": "main_core",
        "architecture": "T5",
        "runtime": {"engine": "onnxruntime", "engine_version": onnxruntime.__version__, "execution_provider": "cpu",
                    "abis": ["arm64-v8a", "x86_64"], "opset": opset, "graph": "tools/mt/build_t5_onnx.py"},
        "quantization": core9_quantization(build_params),
        "input_normalization": "phase01_nfc_whitespace_v1",
        "model": {"file": "model.onnx", "layers": config["num_layers"], "heads": config["num_heads"], "head_dim": config["d_kv"],
                  "d_model": config["d_model"], "vocab_size": config["vocab_size"]},
        "tokenizer": {"type": "t5_bpe_metaspace", "vocab": "tokenizer/vocab.txt", "merges": "tokenizer/merges.txt",
                      "charsmap": "tokenizer/charsmap.bin", "vocab_size": meta["vocab_size"], "pad_id": meta["pad_id"],
                      "eos_id": meta["eos_id"], "unk_id": meta["unk_id"], "fuse_unk": meta["fuse_unk"],
                      "special_tokens": meta["special_tokens"]},
        "generation": generation,
        "directions": {d: {"input_prefix": t5_ref.PREFIX[d], "output_prefix": t5_ref.OUTPUT_LANG[d] + ":", "model": "model.onnx",
                           "golden_file": "golden.jsonl"} for d in t5_ref.DIRECTIONS},
        "input_length_policy": {"max_input_tokens": dig(test_report, "protocol", "source_max_tokens"), "on_exceed": "split_sentences"},
        "glossary": {"file": "glossary.json", "version": bundle.get("version"), "revision": revision, "complete": bundle.get("complete"),
                     "entries": len(bundle.get("entries") or []), "sha256": CORE9_GLOSSARY_SHA256},
        "source": {"core": "9th core", "commit": git_commit(CORE9_RUN_REL), "run_id": CORE9_RUN.name,
                   "candidate": core["candidate"].get("candidate"),
                   "handoff": {"path": CORE9_HANDOFF_REL, "sha256": CORE9_HANDOFF_SHA256},
                   "candidate_manifest_sha256": CORE9_CANDIDATE_MANIFEST_SHA256,
                   "files": {name: sha for name, (_, sha) in sorted(CORE9_CANDIDATE_FILES.items())}},
        "quality": quality,
        "files": files,
        "core_refs": [{"path": CORE9_HANDOFF_REL, "sha256": CORE9_HANDOFF_SHA256, "source": "working tree"}],
        "license_notes": "LICENSE_NOTES.md",
    }
    (STAGING / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    install(STAGING, args.out)
    total = sum(f["bytes"] for f in files) / 1e6
    run_json = APP / "evidence/phase04" / f"mt_core9_{label}" / "run.json"
    recorded = json.loads(run_json.read_text(encoding="utf-8")).get("model_sha256") if run_json.is_file() else None
    if recorded != model_sha:  # check_apk.py links the APK's model to this file (DR-11 §7)
        def app_rel(path: Path) -> str:  # the command runs from AppProduct/
            try:
                return Path(path).resolve().relative_to(APP).as_posix()
            except ValueError:
                return Path(path).resolve().as_posix()
        print(f"core9: {app_rel(run_json)} {'is missing' if recorded is None else 'records another model'}; before check_apk.py "
              f"run (from AppProduct/):\n  python -I tools/mt/t5_ref.py record --onnx {app_rel(args.out / 'model.onnx')} "
              f"--summary evidence/phase04/mt_core9_variants/summary.json --out {app_rel(run_json)}")
    print(f"APP_MT_PACKAGE=PASS source=core9 package={manifest['package_id']} files={len(files)} total={total:.1f} MB -> {args.out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=("core9", "phase03"), default="core9",
                    help="core9: Student v2 (Core 9th A10/10, schema 3.0, default); phase03: Student v1 (MarianMT, schema 2.0)")
    ap.add_argument("--variant", help=f"core9: fp32 or <q8|q4|q4r|q4re8|q44>_b<16|32|64>[c][_a0] (default {CORE9_DEFAULT_VARIANT}); "
                                      f"phase03: one of {', '.join(VARIANTS)} (default q4r)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--decision-ref", default="main", help="phase03: git ref holding the decision when it is not in the working tree")
    ap.add_argument("--quality", type=Path, help="core9: folder with t5_ref.py summaries of the packaged graph; "
                                                 "phase03: <direction>_<role>.summary.json from marian_ref.py eval")
    args = ap.parse_args()
    if args.source == "phase03":
        args.variant = args.variant or "q4r"
        if args.variant not in VARIANTS:
            ap.error(f"--variant {args.variant!r}: phase03 variants are {', '.join(VARIANTS)}")
        return package_phase03(args)
    args.variant = args.variant or CORE9_DEFAULT_VARIANT
    return package_core9(args)


if __name__ == "__main__":
    raise SystemExit(main())
