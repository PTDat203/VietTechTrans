"""Nhập đúng accepted real của ba nguồn còn lại, hai group thiếu; không chọn holdout."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.accepted_source import (_source_metadata, bound_checkpoint, clean_accepted_records, project_accepted)
from core9.phase01.configuration import load_scaffold
from core9.phase01.holdout_reader import _read_json, _safe_path
from core9.phase01.storage import (PipelineError, atomic_document, canonical, checked_document,
                                  check_existing_document, digest, exclusive_writer)
from core9.phase01.text_checks import pair_key

SOURCE_IDS = ("manythings-vie-eng-full-s01", "sumo-django-vi-s01", "sumo-js-vi-s01")
GROUPS = ("it_communication", "it_technical")


def selected_attribution(path, selected, snapshot_sha256):
    """Chỉ parse các ordinal được giao để lấy credit; các dòng khác chỉ hash bytes.

    Không trả/copy EN/VI của raw. Hash toàn file xác nhận đúng snapshot chứa
    locator/credit; không nhập các dòng ngoài 46 accepted được giao.
    """
    wanted = {row["ordinal"]: identity for identity, row in selected.items()}
    if len(wanted) != len(selected):
        raise PipelineError("Locator attribution trùng ordinal")
    result, hasher = {}, hashlib.sha256()
    with path.open("rb") as handle:
        for ordinal, line in enumerate(handle):
            hasher.update(line)
            if ordinal not in wanted:
                continue
            value = json.loads(line.decode("utf-8"))
            if pair_key(value) != pair_key(selected[wanted[ordinal]]):
                raise PipelineError("Locator credit không khớp actual pair đã accepted")
            attribution = value.get("attribution")
            upstream_line = value.get("upstream_line")
            if (not isinstance(attribution, str) or "CC-BY" not in attribution or
                    "tatoeba.org" not in attribution or type(upstream_line) is not int or upstream_line < 0):
                raise PipelineError("Thiếu credit/license/locator từng pair; không suy từ block chung")
            result[wanted[ordinal]] = canonical({"attribution": attribution,
                "source_ordinal": ordinal, "upstream_line": upstream_line}).decode("utf-8")
    if hasher.hexdigest() != snapshot_sha256 or set(result) != set(selected):
        raise PipelineError("Snapshot attribution hoặc locator không khớp pin")
    return result


def po_credit_header(path, expected_sha256):
    hasher, lines, in_header = hashlib.sha256(), [], True
    with path.open("rb") as handle:
        for line in handle:
            hasher.update(line)
            if not in_header:
                continue
            decoded = line.decode("utf-8-sig")
            if decoded.startswith("#:") or (decoded.startswith('msgid "') and not decoded.startswith('msgid ""')):
                in_header = False
                continue
            lines.append(decoded)
            if len(lines) > 200:
                raise PipelineError("Header PO vượt phạm vi dự kiến")
    header = "".join(lines)
    if hasher.hexdigest() != expected_sha256 or "Copyright" not in header or "Mozilla" not in header:
        raise PipelineError("Header/original PO không khớp metadata")
    return header


def run(*, execute=False):
    if execute is not True:
        raise PipelineError("Chưa giao nhập accepted còn lại; chưa I/O")
    config = load_scaffold(ROOT)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Nhập nguồn không mở generation/processing/dispatch")
    plan = config.holdout
    source_root = (ROOT.parent / "8th core").resolve()
    checkpoint = _read_json(_safe_path(source_root, plan["accepted_registry_ref"], prefix="artifacts/phase01/registry"))
    payload = bound_checkpoint(checkpoint, source_project=str(source_root), checkpoint_sha256=plan["checkpoint_sha256"])
    documents = {"data/README.md": _safe_path(source_root, "data/README.md", prefix="data").read_text(encoding="utf-8-sig")}
    baseline = checked_document(_read_json(_safe_path(ROOT, plan["projection_ref"], prefix="data/holdout")))
    previous = checked_document(_read_json(ROOT / "data/holdout/80k-v1/eligibility.json"))
    if digest(baseline) != previous["projection_sha256"]:
        raise PipelineError("Projection tham chiếu thay đổi; không repin")
    lock = checked_document(_read_json(_safe_path(ROOT, plan["locked_membership_ref"], prefix="data/holdout")))
    reference = list(baseline["records"])
    reference_keys = {pair_key(r["pair"]) for r in reference}
    if not all(pair_key(p) in reference_keys for split in ("validation", "test") for p in lock[split]):
        raise PipelineError("Projection không còn bao phủ lock cha")
    report = {"source_checkpoint_sha256": plan["checkpoint_sha256"], "revision": payload["revision"],
              "groups": list(GROUPS), "sources": {}, "excluded": {}, "supplements": []}
    for sid in SOURCE_IDS:
        source, inventory, body = _source_metadata(sid, payload["sources"][sid], documents)
        selected = {identity: row for identity, row in payload["accepted"].items()
                    if row.get("source_ref") == sid and row.get("data_type") == "real" and row.get("coverage_stratum") in GROUPS}
        directory = _safe_path(source_root, source["path"], prefix="data/raw").parent
        def source_file(name):
            return _safe_path(source_root, (directory / name).relative_to(source_root).as_posix(), prefix="data/raw")
        credit = {"source_id": sid, "documents": {}, "copyright_header": "",
            "upstream_metadata": None,
            "notice": "Nguồn EN/VI giữ nguyên accepted Core8 và group đã duyệt; đã chuyển format/normalize tại Core8. Core9 kiểm cơ học/exact, không sửa text. Giữ giấy phép, notice và attribution nguồn khi dùng/phân phối; không suy giấy phép model."}
        if sid == "manythings-vie-eng-full-s01":
            about_bytes = source_file("_about.txt").read_bytes()
            about_sha = hashlib.sha256(about_bytes).hexdigest()
            if about_sha not in body:
                raise PipelineError("About/license không khớp rights block")
            credit["documents"]["_about.txt"] = {"sha256": about_sha, "text": about_bytes.decode("utf-8")}
            credit["copyright_header"] = "ManyThings.org / Tatoeba; CC-BY 2.0 (France); sentence IDs/owners giữ theo attribution từng cặp."
            credit_scope = {"by_pair": selected_attribution(source_file(Path(source["path"]).name),
                                                           selected, source["snapshot_sha256"])}
        else:
            metadata = _read_json(source_file("download-metadata.json"))
            if metadata.get("revision") != "6a1fa70f5676900d9cbbf3117c384c33551f5943":
                raise PipelineError("SUMO revision sai")
            credit["upstream_metadata"] = metadata
            files = metadata.get("files", metadata.get("notices_reused_locally", {}))
            for name in ("LICENSE", "README.upstream.md"):
                data = source_file(name).read_bytes()
                sha = hashlib.sha256(data).hexdigest()
                if files[name]["sha256"] != sha:
                    raise PipelineError("SUMO license/README hash sai")
                credit["documents"][name] = {"sha256": sha, "text": data.decode("utf-8")}
            if "Mozilla Public License v2.0" not in credit["documents"]["README.upstream.md"]["text"]:
                raise PipelineError("README chưa xác nhận license bản dịch")
            po_name = "django.po" if sid == "sumo-django-vi-s01" else "djangojs.po"
            po_sha = metadata["file"]["sha256"] if "file" in metadata else metadata["files"][po_name]["sha256"]
            credit["copyright_header"] = po_credit_header(source_file(po_name), po_sha)
            credit_scope = {"source_block": True}
        scope = {"source_project": str(source_root), "checkpoint_sha256": plan["checkpoint_sha256"], "sources": {
            sid: {"purposes": [plan["purpose"]], "splits": ["validation", "test"],
                  "rights_sha256": inventory["rights_sha256"], "credit": credit_scope}}}
        projected = project_accepted(checkpoint, scope, documents, source_project=str(source_root),
            checkpoint_sha256=plan["checkpoint_sha256"], purpose=plan["purpose"], source_ids=[sid], groups=list(GROUPS))
        kept, audit = clean_accepted_records(projected["records"], reference, groups=GROUPS)
        ref = f"core9-source-credit:{sid}"
        for row in kept:
            if row["pair"]["source"]["attribution_ref"] is None:
                row["pair"]["source"]["attribution_ref"] = ref
        clean = {**projected, "records": kept,
                 "evidence": {**projected["evidence"], ref: canonical(credit).decode("utf-8")}}
        area = f"data/sources/{sid}"
        entry = {"source_id": sid, "groups": list(GROUPS)}
        artifacts = {"clean.json": clean, "use-scope.json": scope, "credit.json": credit,
            "accepted-original.json": {"source_project": str(source_root), "source_checkpoint_sha256": plan["checkpoint_sha256"], "accepted": selected},
            "audit.json": {**audit, "by_group": dict(Counter(r["pair"]["group"] for r in kept)),
                           "quality_basis": "Core8 accepted real; không AI review mới; kiểm cơ học không chứng minh nghĩa."}}
        destination = _safe_path(ROOT, area + "/clean.json", prefix=area).parent
        destination.mkdir(parents=True, exist_ok=True)
        with exclusive_writer(destination / ".writer"):
            for name, value in artifacts.items():
                check_existing_document(_safe_path(ROOT, area + "/" + name, prefix=area), value)
            for name, value in artifacts.items():
                atomic_document(destination / name, value, immutable=True)
        for name, file in (("clean", "clean.json"), ("scope", "use-scope.json"), ("credit", "credit.json")):
            entry[name + "_ref"] = area + "/" + file
            entry[name + "_sha256"] = digest(artifacts[file])
        report["supplements"].append(entry)
        report["sources"][sid] = {"accepted_real_by_group": dict(Counter(r["coverage_stratum"] for r in selected.values())),
                                  **artifacts["audit.json"], "directory": area}
        reference.extend(kept)
    report["excluded"]["manythings-vie-eng-canary4-s01"] = "Không có accepted thuộc hai group cần bổ sung trong snapshot đã pin; không lấy raw/pending hoặc đổi group."
    path = _safe_path(ROOT, "data/holdout/80k-v2/source-review.json", prefix="data/holdout/80k-v2")
    with exclusive_writer(ROOT / "data/holdout/.holdout-writer"):
        atomic_document(path, report, immutable=True)
    return report


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(execute=args.execute), ensure_ascii=False, indent=2))
