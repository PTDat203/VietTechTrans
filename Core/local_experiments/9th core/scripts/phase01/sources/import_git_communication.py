"""Nhập riêng scope Git đã chốt; không chọn/khóa holdout hoặc mở action.

Chạy từ root 9th: python -B scripts/phase01/sources/import_git_communication.py --execute
Không đổi pin/scope hiện tại. Output bất biến ở data/sources/git-core-vi-s01.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from core9.phase01.accepted_source import _source_metadata, bound_checkpoint, project_accepted, clean_accepted_records
from core9.phase01.configuration import load_scaffold
from core9.phase01.contracts import GROUPS
from core9.phase01.holdout_reader import _read_json, _safe_path
from core9.phase01.storage import (PipelineError, atomic_document, check_existing_document,
                                 digest, exclusive_writer)
from core9.phase01.text_checks import NORMALIZATION_VERSION, pair_key

SOURCE_ID = "git-core-vi-s01"
GROUP = "it_communication"
PIN = "adf4eafdf059779da4afe3c6b608962deec74b74f03bc3787c64c45535ca5014"
REVISION = "acba8bf9753134d9bde89f94369f775838a8c5fe"


def clean_records(records, references):
    """Cặp real đã map: audit, cơ học, exact tham chiếu/nội bộ, URL-email trơ."""
    return clean_accepted_records(records, references, groups=[GROUP])


def eligible_counts(records, purpose, targets):
    """Chỉ đếm quyền/pair rời nhau; không lấy mẫu hoặc tạo membership."""
    result = {}
    for group in GROUPS:
        rows = [r["pair"] for r in records if r["pair"]["group"] == group
                and purpose in r["pair"]["permitted_uses"]]
        validation = {pair_key(p) for p in rows if "validation" in p["permitted_uses"]}
        test = {pair_key(p) for p in rows if "test" in p["permitted_uses"] and not p["development_use"]}
        v, t = targets["validation"][group], targets["test"][group]
        shared = len(validation & test)
        need_shared = max(0, v - len(validation - test)) + max(0, t - len(test - validation))
        result[group] = {"validation": {"quota": v, "eligible": len(validation), "missing": max(0, v - len(validation))},
                         "test": {"quota": t, "eligible": len(test), "missing": max(0, t - len(test))},
                         "shared": shared, "missing_disjoint": max(0, need_shared - shared)}
    return result


def run(*, execute=False):
    if execute is not True:
        raise PipelineError("Cần --execute cho đúng scope đã được chủ dự án giao; chưa I/O")
    config = load_scaffold(ROOT)
    plan = config.holdout
    if plan["checkpoint_sha256"] != PIN or plan["source_ids"] != ["massive-1.0-en-vi-s01", "sap-software-documentation-envi-s01"]:
        raise PipelineError("Pin/scope hiện tại khác mốc được giao; không repin")
    protected = [ROOT / "configs/phase01" / name for name in
                 ("holdout.json", "project.toml", "policy.json", "generation.json")]
    protected.append(_safe_path(ROOT, plan["use_scope_ref"], prefix="data/holdout"))
    before = {p: p.read_bytes() for p in protected}
    source_root = (ROOT.parent / "8th core").resolve()
    checkpoint = _read_json(_safe_path(source_root, plan["accepted_registry_ref"], prefix="artifacts/phase01/registry"))
    payload = bound_checkpoint(checkpoint, source_project=str(source_root), checkpoint_sha256=PIN)
    documents = {"data/README.md": _safe_path(source_root, "data/README.md", prefix="data").read_text(encoding="utf-8-sig")}
    _, inventory, _ = _source_metadata(SOURCE_ID, payload["sources"][SOURCE_ID], documents)
    raw_area = f"data/raw/{SOURCE_ID}"
    metadata = _read_json(_safe_path(source_root, raw_area + "/download-metadata.json", prefix=raw_area))
    if metadata["revision"] != REVISION:
        raise PipelineError("Metadata Git sai revision")
    license_files = {}
    for name in ("COPYING", "po/README.md"):
        data = _safe_path(source_root, raw_area + "/" + name, prefix=raw_area).read_bytes()
        expected = next(f for f in metadata["files"] if f["path"] == name)
        if hashlib.sha256(data).hexdigest() != expected["sha256"]:
            raise PipelineError("License/README không khớp metadata")
        license_files[name] = data.decode("utf-8")
    # Chỉ phần comment copyright trước bảng thuật ngữ; không đọc các entry PO.
    header = []
    with _safe_path(source_root, raw_area + "/po/vi.po", prefix=raw_area).open(encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.startswith("#") or "BẢNG THUẬT NGỮ" in line:
                break
            header.append(line)
    credit = "".join(header)
    if ("same license as the git-core package" not in credit or
            "Translation Project, Vietnamese Team" not in credit or
            "Vũ Tiến Hưng" not in credit or "v2, not" not in license_files["COPYING"]):
        raise PipelineError("Chưa xác minh đủ header/credit/GPLv2")
    scope = {"source_project": str(source_root), "checkpoint_sha256": PIN, "sources": {
        SOURCE_ID: {"purposes": [plan["purpose"]], "splits": ["validation", "test"],
                    "rights_sha256": inventory["rights_sha256"], "credit": {"source_block": True}}}}
    projected = project_accepted(checkpoint, scope, documents, source_project=str(source_root),
        checkpoint_sha256=PIN, purpose=plan["purpose"], source_ids=[SOURCE_ID], groups=[GROUP])
    if len(projected["records"]) != 512:
        raise PipelineError("Scope thực nhận khác 512 accepted đã chốt; dừng")
    baseline = project_accepted(checkpoint, _read_json(protected[-1]), documents,
        source_project=str(source_root), checkpoint_sha256=PIN, purpose=plan["purpose"], source_ids=plan["source_ids"])
    kept, audit = clean_records(projected["records"], baseline["records"])
    credit_ref = "git-translation-credit"
    for row in kept:
        row["pair"]["source"]["attribution_ref"] = credit_ref
    evidence = {**projected["evidence"], credit_ref: credit}
    ids = {row["pair"]["pair_id"] for row in projected["records"]}
    originals = {identity: value for identity, value in payload["accepted"].items() if identity in ids}
    combined = baseline["records"] + kept
    report = {"source_checkpoint_sha256": PIN, "source_id": SOURCE_ID, "group": GROUP,
        "normalization_version": NORMALIZATION_VERSION, **audit,
        "eligible_combined": eligible_counts(combined, plan["purpose"], config.policy["targets"]),
        "it_communication_by_source": dict(Counter(row["pair"]["source"]["source_ref"] for row in combined
                                                   if row["pair"]["group"] == GROUP)),
        "holdout_selected": False, "holdout_locked": False,
        "quality_basis": "Core8 accepted real; không AI tuyển lại, kiểm cơ học không chứng minh nghĩa mới"}
    area = f"data/sources/{SOURCE_ID}"
    destination = _safe_path(ROOT, area + "/clean.json", prefix=area).parent
    artifacts = {"use-scope.json": scope,
        "accepted-original.json": {"source_project": str(source_root), "source_checkpoint_sha256": PIN,
                                   "source_id": SOURCE_ID, "accepted": originals},
        "clean.json": {**projected, "records": kept, "evidence": evidence},
        "credit.json": {"download_metadata": metadata, "COPYING": license_files["COPYING"],
                        "README.upstream.md": license_files["po/README.md"], "copyright_header": credit},
        "audit.json": report}
    destination.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(destination / ".writer"):
        for name, value in artifacts.items():
            check_existing_document(_safe_path(ROOT, area + "/" + name, prefix=area), value)
        for name, value in artifacts.items():
            atomic_document(destination / name, value, immutable=True)
    if before != {p: p.read_bytes() for p in protected}:
        raise PipelineError("Config/scope đã thay đổi trong lượt nhập; không báo hoàn tất")
    return report


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(execute=args.execute), ensure_ascii=False, indent=2))
