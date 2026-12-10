"""Thu thập PO GNOME/Evolution đúng snapshot; không nhập vào scope/holdout/train."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.configuration import load_scaffold
from core9.phase01.holdout_reader import _read_json, _safe_path
from core9.phase01.source_po import inspect_po
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, exclusive_writer
from core9.phase01.text_checks import pair_key

REPOSITORY = "https://github.com/GNOME/gnome-user-docs"
API = "https://api.github.com/repos/GNOME/gnome-user-docs/"
RAW = "https://raw.githubusercontent.com/GNOME/gnome-user-docs/"
SOURCE_ID = "gnome-user-docs-43-vi-s01"
TAG = "43.0"
REPOS = ("GNOME/gnome-user-docs", "GNOME/evolution", "GNOME/evolution-data-server")


def fetch(url):
    if not any(url.startswith(f"https://api.github.com/repos/{repo}/") or
               url.startswith(f"https://raw.githubusercontent.com/{repo}/") for repo in REPOS):
        raise PipelineError("URL ngoài đúng nguồn đã giao")
    request = urllib.request.Request(url, headers={"User-Agent": "core9-source-collection", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.geturl() != url:
            raise PipelineError("Redirect nguồn; dừng để kiểm ref")
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise PipelineError("File vượt phạm vi5MB")
    return raw


def immutable_bytes(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise PipelineError("File nguồn đã tồn tại khác bytes; không ghi đè")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(raw); handle.flush(); os.fsync(handle.fileno())
    if path.read_bytes() != raw:
        raise PipelineError("Đọc lại file nguồn không khớp")


def run(*, execute=False, source="gnome-user-docs"):
    if execute is not True:
        raise PipelineError("Chưa giao thu thập nguồn; chưa network/I/O")
    config = load_scaffold(ROOT)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Thu thập không mở actions/dispatch")
    if source == "gnome-user-docs":
        repository, source_id, tag, po_path, target = REPOSITORY, SOURCE_ID, TAG, "gnome-help/vi/vi.po", "it_technical"
    elif source in ("evolution", "evolution-data-server"):
        repository, source_id, tag, po_path, target = ("https://github.com/GNOME/" + source,
            source + "-3-46-4-vi-s01", "3.46.4", "po/vi.po", "it_communication")
    else:
        raise PipelineError("Nguồn ngoài ba repository đã giao")
    repo = repository.removeprefix("https://github.com/")
    api, raw_base = f"https://api.github.com/repos/{repo}/", f"https://raw.githubusercontent.com/{repo}/"
    directory = _safe_path(ROOT, f"data/sources/{source_id}/download-metadata.json", prefix=f"data/sources/{source_id}").parent
    metadata_path = directory / "download-metadata.json"
    previous = checked_document(_read_json(metadata_path)) if metadata_path.exists() else None
    files = {}
    if previous:
        if previous["repository"] != repository or previous["tag"] != tag or previous["source_id"] != source_id:
            raise PipelineError("Snapshot local khác scope; không repin")
        commit, tag_sha = previous["commit"], previous["tag_object_sha"]
        for name, item in previous["files"].items():
            path = _safe_path(directory, "original/" + name, prefix="original")
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != item["sha256"]:
                raise PipelineError("Original local thay đổi; không tải lại để đè")
            files[name] = {"url": item["url"], "raw": raw}
    else:
        reference = json.loads(fetch(api + "git/ref/tags/" + tag))
        obj, tag_sha = reference["object"], reference["object"]["sha"]
        for _ in range(3):
            if obj["type"] == "commit": break
            if obj["type"] != "tag": raise PipelineError("Tag không trỏ commit")
            obj = json.loads(fetch(api + "git/tags/" + obj["sha"]))["object"]
        if obj["type"] != "commit" or len(obj["sha"]) != 40:
            raise PipelineError("Không pin được commit")
        commit = obj["sha"]
        root_names = {e["name"] for e in json.loads(fetch(api + "contents/?ref=" + commit))}
        readme = "README.md" if "README.md" in root_names else "README" if "README" in root_names else None
        if readme is None:
            raise PipelineError("Snapshot không có README nguồn")
        notices = ["COPYING", readme]
        notices += [name for name in ("COPYING.LGPL2", "COPYING.LGPL3") if name in root_names]
        for name in (*notices, po_path):
            url = raw_base + commit + "/" + name
            files[name] = {"url": url, "raw": fetch(url)}
    if source == "gnome-user-docs" and b"Creative Commons Attribution 3.0" not in files["COPYING"]["raw"]:
        raise PipelineError("License snapshot không khớp phạm vi CC-BY3.0 đã chọn")
    if source != "gnome-user-docs" and not any(marker in files["COPYING"]["raw"] for marker in (b"LGPL", b"GNU LIBRARY GENERAL PUBLIC LICENSE", b"GNU LESSER GENERAL PUBLIC LICENSE")):
        raise PipelineError("Snapshot chưa có license LGPL dự kiến; không suy quyền từ tên repo")
    baseline = checked_document(_read_json(ROOT / "data/holdout/projection.json"))
    reference_keys = {pair_key(row["pair"]) for row in baseline["records"]}
    for entry in config.holdout.get("supplements", []):
        document = checked_document(_read_json(_safe_path(ROOT, entry["clean_ref"], prefix="data/sources")))
        from core9.phase01.storage import digest
        if digest(document) != entry["clean_sha256"]:
            raise PipelineError("Nguồn tham chiếu khác checksum đã pin")
        reference_keys.update(pair_key(row["pair"]) for row in document["records"])
    metadata = {"source_id": source_id, "repository": repository, "tag": tag,
        "tag_object_sha": tag_sha, "commit": commit,
        "retrieved_utc": previous["retrieved_utc"] if previous else datetime.now(timezone.utc).isoformat(),
        "files": {name: {"url": f["url"], "bytes": len(f["raw"]), "sha256": hashlib.sha256(f["raw"]).hexdigest()} for name, f in files.items()},
        "source_role": "public_source_collection_unreviewed", "holdout_binding_changed": False}
    directory.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(directory / ".writer"):
        for name, f in files.items():
            immutable_bytes(_safe_path(directory, "original/" + name, prefix="original"), f["raw"])
        atomic_document(metadata_path, metadata, immutable=True)
    # Original và pin đã lưu trước parsing; lỗi code/contract không làm mất đầu vào.
    candidates, report, header = inspect_po(files[po_path]["raw"], source_id=source_id, references=reference_keys)
    credit = {"source_id": source_id, "repository": repository, "commit": commit,
        "license": files["COPYING"]["raw"].decode("utf-8"), "po_header": header,
        "attribution_locator": ("Giữ nguyên source references/comment trong PO và candidates; chưa xác nhận đủ credit từng trang để cấp membership."
            if source == "gnome-user-docs" else "Giữ nguyên copyright/translator header, source references và license từng file; chưa cấp membership."),
        "notice": "Original PO giữ nguyên bytes. Trích msgid/msgstr/context/reference thành ứng viên; không sửa text, không tự gán group hoặc accepted."}
    report.update(source_id=source_id, commit=commit, reference_unique_pairs=len(reference_keys),
                  target_group=target, holdout_selected=False, holdout_locked=False)
    directory.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(directory / ".writer"):
        for name, f in files.items():
            path = _safe_path(directory, "original/" + name, prefix="original")
            immutable_bytes(path, f["raw"])
        immutable_bytes(_safe_path(ROOT, f"data/sources/{source_id}/candidates.jsonl", prefix=f"data/sources/{source_id}"), b"".join(canonical(p) + b"\n" for p in candidates))
        for name, value in (("download-metadata.json", metadata), ("credit.json", credit), ("collection-report.json", report)):
            atomic_document(_safe_path(ROOT, f"data/sources/{source_id}/" + name, prefix=f"data/sources/{source_id}"), value, immutable=True)
    return {"directory": str(directory), **report}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--source", choices=("gnome-user-docs", "evolution", "evolution-data-server"), default="gnome-user-docs")
    args = parser.parse_args()
    print(json.dumps(run(execute=args.execute, source=args.source), ensure_ascii=False, indent=2))
