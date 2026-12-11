"""Tiers 1 and 2 of the text-rule policy evidence (docs/contracts/mt_app_rule_policy_v1.md §8) for the Student v2
package (schema 3.0, Core 9th A10/10) on the fixed case set app/src/main/assets/text/mt_rule_cases_v1.json: the T5
counterpart of run_rule_tiers.py (Student v1, Marian). Tier 3 is the APK (Settings → "Bộ case rule dịch"); pass the
file pulled from the device with --tier3 to keep it next to tiers 1-2 and compare it with them.

  tier 1  Student v2 before compression: the candidate's safetensors in fp32, Hugging Face generate() with Core 9's
          decoding (greedy, max_new_tokens 391, use_cache False), t5_ref.HfT5.
  tier 2  the packaged graph through t5_ref.OnnxT5 (onnxruntime CPU), twice:
          "pure"  Core 9's decoding, no app rule: export and quantization only;
          "app"   the app's engine policy: R10 cap min(391, 2 x ids + 20), `unfinished` when </s> is not reached,
                  and R11 (marian_ref.collapse_repeats, the port of OutputCleanup.collapseRepeats).
R09 (a source over 500 ids is split into segments) is not applied here, as in run_rule_tiers.py; it shows in tier 3.
No UI rule (R03-R08, R12) is applied: every case with text is translated, also those the app keeps (R03/R04), so the
evidence shows what the model would have produced. Inputs get R01 only (as the app normalizes them).

  python -I tools/mt/run_rule_tiers_t5.py [--onnx <file with the bytes of assets/mt/model.onnx>] [--tier3 <jsonl>]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
sys.path.insert(0, str(HERE))
import t5_ref  # noqa: E402
from marian_ref import collapse_repeats  # noqa: E402
from run_rule_tiers import CASES, NL, normalize  # noqa: E402

MT_DIR = APP / "app/src/main/assets/mt"
MANIFEST = MT_DIR / "manifest.json"
OUT = APP / "evidence/phase04/mt_rules_v1_core9"


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(NL.join(json.dumps(r, ensure_ascii=False) for r in rows) + NL, encoding="utf-8", newline=NL)


def check_sources(manifest: dict, onnx: Path) -> dict:
    """The graph must be the packaged one and the fp32 weights the ones the package was built from."""
    model_sha = next(f["sha256"] for f in manifest["files"] if f["path"] == manifest["model"]["file"])
    onnx_sha = t5_ref.sha256_file(onnx)
    if onnx_sha != model_sha:
        raise SystemExit(f"{onnx}: sha256 {onnx_sha} is not the packaged model ({model_sha})")
    src = manifest["source"]
    cand_manifest = t5_ref.sha256_file(t5_ref.CANDIDATE / "manifest.json")
    if cand_manifest != src["candidate_manifest_sha256"]:
        raise SystemExit(f"candidate manifest {cand_manifest} is not the package's source ({src['candidate_manifest_sha256']})")
    weights = t5_ref.sha256_file(t5_ref.CANDIDATE / "model.safetensors")
    if weights != src["files"]["model.safetensors"]:
        raise SystemExit(f"candidate model.safetensors {weights} is not the package's source ({src['files']['model.safetensors']})")
    return {"package_id": manifest["package_id"], "package_version": manifest["package_version"],
            "manifest_sha256": t5_ref.sha256_file(MANIFEST), "model_sha256": model_sha}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--onnx", type=Path, default=MT_DIR / "model.onnx",
                    help="the packaged graph, or a file with the same bytes (checked against the manifest)")
    ap.add_argument("--tier3", type=Path, help="tier 3 JSONL pulled from the device (RuleCaseRunner), copied and compared")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "3.0":
        raise SystemExit(f"{MANIFEST}: schema {manifest.get('schema_version')}; this runner is for 3.0 (run_rule_tiers.py for 2.x)")
    pkg = check_sources(manifest, args.onnx)
    # Tier 3 is read before tiers 1-2 are rewritten, so a bad file stops the run before any output changes.
    tier3 = [json.loads(line) for line in args.tier3.read_text(encoding="utf-8").splitlines() if line.strip()] if args.tier3 else None
    candidate = {"run_id": manifest["source"]["run_id"], "candidate": manifest["source"]["candidate"],
                 "candidate_manifest_sha256": manifest["source"]["candidate_manifest_sha256"],
                 "weights_sha256": manifest["source"]["files"]["model.safetensors"], "dtype": "float32",
                 "decoding": t5_ref.CORE9_DECODING}

    tok = t5_ref.load_tokenizer(t5_ref.CANDIDATE)
    hf = t5_ref.HfT5(t5_ref.CANDIDATE, use_cache=False, threads=args.threads)
    onnx = t5_ref.OnnxT5(args.onnx, args.threads)
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    args.out.mkdir(parents=True, exist_ok=True)
    rows = {"tier1_student_fp32": [], "tier2_pure": [], "tier2_app": []}
    for c in cases:
        text = normalize(c["input"])
        if not text:
            continue
        d = c["direction"]
        t1 = t5_ref.translate(hf, tok, d, text, app_policy=False)
        base = {"id": c["id"], "rule": c["rule"], "direction": d, "input_normalized": text, "source_ids": t1["input_ids"],
                "source_ids_count": len(t1["input_ids"])}
        rows["tier1_student_fp32"].append({**base, "output": t1["prediction"], "unfinished": t1["unfinished"],
                                           "out_ids_count": len(t1["output_ids"]), "mt_ms": t1["ms"], **candidate})
        for name, app in (("tier2_pure", False), ("tier2_app", True)):
            t0 = time.perf_counter()
            r = t5_ref.translate(onnx, tok, d, text, app_policy=app)
            ms = (time.perf_counter() - t0) * 1000
            row = {**base, "output_raw": r["prediction"], "unfinished": r["unfinished"], "out_ids_count": len(r["output_ids"]),
                   "max_new_tokens": r["max_new_tokens"], "mt_ms": round(ms, 1), **pkg}
            if app:
                row["output"] = collapse_repeats(r["prediction"])
                row["repeat_cleanup_applied"] = row["output"] != r["prediction"]
            else:
                row["output"] = r["prediction"]
            rows[name].append(row)
        print(f"{d} {c['id']}: fp32 {rows['tier1_student_fp32'][-1]['output'][:60]!r} | app {rows['tier2_app'][-1]['output'][:60]!r}"
              + (" [unfinished]" if rows["tier2_app"][-1]["unfinished"] else ""), flush=True)
    for name, data in rows.items():
        write_jsonl(args.out / f"{name}.jsonl", data)

    t1 = {r["id"]: r for r in rows["tier1_student_fp32"]}
    pure = {r["id"]: r for r in rows["tier2_pure"]}
    app = {r["id"]: r for r in rows["tier2_app"]}
    summary = {
        "case_set": "mt_rule_cases_v1", "package": pkg, "candidate": candidate, "cases_with_text": len(t1),
        "tier2_pure_equals_tier1": sum(pure[i]["output"] == t1[i]["output"] for i in t1),
        "tier2_app_equals_tier2_pure": sum(app[i]["output"] == pure[i]["output"] for i in t1),
        "unfinished": {"tier1": [i for i in t1 if t1[i]["unfinished"]], "tier2_pure": [i for i in t1 if pure[i]["unfinished"]],
                       "tier2_app": [i for i in t1 if app[i]["unfinished"]]},
        "repeat_cleanup_applied": [i for i in t1 if app[i]["repeat_cleanup_applied"]],
        "differences_tier1_vs_tier2_pure": {i: {"tier1": t1[i]["output"], "tier2_pure": pure[i]["output"]}
                                            for i in t1 if pure[i]["output"] != t1[i]["output"]},
        "note": "No UI rule applied (R03-R08, R12) and no R09 segmentation; tier 3 (APK) is tier3_apk_emulator.jsonl.",
    }
    if tier3 is not None:
        target = args.out / "tier3_apk_emulator.jsonl"
        if args.tier3.resolve() != target.resolve():  # re-running with the evidence's own tier 3 keeps it in place
            shutil.copyfile(args.tier3, target)
        translated = [r for r in tier3 if r.get("decision") == "translate" and r.get("segment_count") == 1 and r["id"] in app]
        summary["tier3"] = {
            "file": "tier3_apk_emulator.jsonl", "cases": len(tier3), "as_expected": sum(r.get("as_expected") is True for r in tier3),
            "package_ids": sorted({r.get("package_id") for r in tier3}), "manifest_sha256": sorted({r.get("manifest_sha256") for r in tier3}),
            "model_sha256_matches_package": all(r.get("model_sha256") == pkg["model_sha256"] for r in tier3 if r.get("model_sha256")),
            "runs": sorted({r.get("run") for r in tier3}),
            "translated_one_segment": len(translated),
            "output_equals_tier2_app": sum(r["output"] == app[r["id"]]["output"] for r in translated),
            "differences_vs_tier2_app": {r["id"]: {"tier3": r["output"], "tier2_app": app[r["id"]]["output"]}
                                         for r in translated if r["output"] != app[r["id"]]["output"]},
            "unfinished": [r["id"] for r in tier3 if r.get("unfinished")],
            "segmented": {r["id"]: r.get("segment_count") for r in tier3 if (r.get("segment_count") or 0) > 1},
        }
    (args.out / "tiers_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + NL, encoding="utf-8", newline=NL)
    print(f"APP_MT_RULE_TIERS=RECORDED tier1={len(t1)} tier2_pure_equals_tier1={summary['tier2_pure_equals_tier1']} "
          f"tier2_app_equals_tier2_pure={summary['tier2_app_equals_tier2_pure']}"
          + (f" tier3_as_expected={summary['tier3']['as_expected']}/{summary['tier3']['cases']} "
             f"tier3_equals_tier2_app={summary['tier3']['output_equals_tier2_app']}/{summary['tier3']['translated_one_segment']}"
             if args.tier3 else "") + f" -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
