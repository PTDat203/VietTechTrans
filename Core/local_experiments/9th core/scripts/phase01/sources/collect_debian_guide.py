"""Thu thập source package Installation Guide đã chọn; không build/install hoặc accepted."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.configuration import load_scaffold
from core9.phase01.holdout_reader import _read_json, _safe_path
from core9.phase01.source_po import inspect_po
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest, exclusive_writer
from core9.phase01.text_checks import pair_key
from collect_gnome_po import immutable_bytes

BASE = "https://deb.debian.org/debian/pool/main/i/installation-guide/"
VERSION = "20250803+deb13u1"
SOURCE_ID = "debian-installation-guide-20250803-deb13u1-vi-s01"
DSC = f"installation-guide_{VERSION}.dsc"
ARCHIVE = f"installation-guide_{VERSION}.tar.xz"


def fetch(url):
    if url not in (BASE + DSC, BASE + ARCHIVE):
        raise PipelineError("URL ngoài source package được giao")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "core9-source-collection"}), timeout=30) as response:
        if response.geturl() != url:
            raise PipelineError("Redirect source package ngoài ref đã giao")
        raw = response.read(30_000_001)
    if len(raw) > 30_000_000:
        raise PipelineError("Source package vượt30MB")
    return raw


def unpack_selected(dsc, archive):
    """Không extractall: chỉ đọc PO vi và notice, từ archive kiểm SHA256 của DSC."""
    text = dsc.decode("utf-8")
    section = re.search(r"(?m)^Checksums-Sha256:\r?\n((?:[ \t][^\r\n]*\r?\n)+)", text)
    if section is None:
        raise PipelineError("DSC thiếu SHA256")
    pins = {}
    for line in section[1].splitlines():
        sha, size, name = line.split()
        pins[name] = (sha, int(size))
    if pins.get(ARCHIVE) != (hashlib.sha256(archive).hexdigest(), len(archive)):
        raise PipelineError("Archive không khớp DSC")
    selected, roots = {}, set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as bundle:
        for member in bundle:
            parts = PurePosixPath(member.name).parts
            if not parts or ".." in parts or PurePosixPath(member.name).is_absolute():
                raise PipelineError("Archive path không an toàn")
            if len(parts) < 2:
                continue
            relative = PurePosixPath(*parts[1:]).as_posix()
            wanted = (relative in ("COPYING", "LICENSE", "README", "README.md", "debian/copyright") or
                      len(parts) == 4 and parts[1:3] == ("po", "vi") and parts[3].endswith(".po"))
            if not wanted:
                continue
            if not member.isfile() or member.size > 5_000_000 or relative in selected:
                raise PipelineError("Archive notice/PO không phải regular file duy nhất trong scope")
            roots.add(parts[0])
            with bundle.extractfile(member) as handle:
                selected[relative] = handle.read()
    if len(roots) != 1 or "debian/copyright" not in selected or not any(p.startswith("po/vi/") for p in selected):
        raise PipelineError("Source package thiếu PO vi/copyright hoặc nhiều root")
    if b"GPL" not in selected["debian/copyright"]:
        raise PipelineError("Copyright package chưa xác nhận GPL")
    return selected


def run(*, execute=False):
    if execute is not True:
        raise PipelineError("Chưa giao thu thập source package; chưa I/O/network")
    config = load_scaffold(ROOT)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Thu thập không mở actions/dispatch")
    area = f"data/sources/{SOURCE_ID}"
    directory = _safe_path(ROOT, area + "/download-metadata.json", prefix=area).parent
    metadata_path = directory / "download-metadata.json"
    previous = checked_document(_read_json(metadata_path)) if metadata_path.exists() else None
    if previous:
        if previous["source_id"] != SOURCE_ID or previous["version"] != VERSION:
            raise PipelineError("Metadata package khác pin; không repin")
        dsc = _safe_path(directory, "original/" + DSC, prefix="original").read_bytes()
        archive = _safe_path(directory, "original/" + ARCHIVE, prefix="original").read_bytes()
        if hashlib.sha256(dsc).hexdigest() != previous["dsc_sha256"]:
            raise PipelineError("DSC local thay đổi; không tải đè")
    else:
        original_dsc = _safe_path(directory, "original/" + DSC, prefix="original")
        original_archive = _safe_path(directory, "original/" + ARCHIVE, prefix="original")
        dsc = original_dsc.read_bytes() if original_dsc.exists() else fetch(BASE + DSC)
        archive = original_archive.read_bytes() if original_archive.exists() else fetch(BASE + ARCHIVE)
    directory.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(directory / ".writer"):
        immutable_bytes(_safe_path(directory, "original/" + DSC, prefix="original"), dsc)
        immutable_bytes(_safe_path(directory, "original/" + ARCHIVE, prefix="original"), archive)
    files = unpack_selected(dsc, archive)
    metadata = {"source_id": SOURCE_ID, "version": VERSION, "package_url": BASE,
        "dsc_url": BASE + DSC, "dsc_sha256": hashlib.sha256(dsc).hexdigest(),
        "archive_url": BASE + ARCHIVE, "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "checksum_basis": "HTTPS Debian archive + SHA256/size in DSC; không tuyên bố đã verify GPG signature",
        "retrieved_utc": previous["retrieved_utc"] if previous else datetime.now(timezone.utc).isoformat(),
        "files": {name: {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()} for name, raw in files.items()}}
    directory.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(directory / ".writer"):
        for name, raw in {DSC: dsc, ARCHIVE: archive, **files}.items():
            immutable_bytes(_safe_path(directory, "original/" + name, prefix="original"), raw)
        atomic_document(metadata_path, metadata, immutable=True)
    baseline = checked_document(_read_json(ROOT / "data/holdout/projection.json"))
    references = {pair_key(r["pair"]) for r in baseline["records"]}
    for entry in config.holdout.get("supplements", []):
        document = checked_document(_read_json(_safe_path(ROOT, entry["clean_ref"], prefix="data/sources")))
        if digest(document) != entry["clean_sha256"]:
            raise PipelineError("Nguồn tham chiếu khác pin")
        references.update(pair_key(r["pair"]) for r in document["records"])
    skipped = {"po/vi/gpl.po", "po/vi/administrivia.po", "po/vi/bookinfo.po"}
    candidates, seen, reports, headers, across = [], set(), {}, {}, 0
    for name, raw in sorted(files.items()):
        if not name.startswith("po/vi/") or name in skipped:
            continue
        pairs, report, header = inspect_po(raw, source_id=SOURCE_ID, references=references)
        reports[name], headers[name] = report, header
        for pair in pairs:
            key = pair_key(pair)
            if key in seen:
                across += 1
            else:
                seen.add(key)
                candidates.append({**pair, "po_path": name})
    report = {"source_id": SOURCE_ID, "version": VERSION, "target_group": "it_technical",
        "per_file": reports, "excluded_po_files": sorted(skipped & files.keys()),
        "translated_active_singular_nonfuzzy": sum(p["translated_active_singular_nonfuzzy"] for p in reports.values()),
        "duplicate_across_files": across, "unreviewed_candidates": len(candidates),
        "official_eligible_added": 0, "group_assignment": None, "holdout_selected": False, "holdout_locked": False,
        "quality_status": "Chưa duyệt nghĩa/group; không lấy số ứng viên làm clean eligible."}
    credit = {"source_id": SOURCE_ID, "version": VERSION, "headers": headers,
        "copyright": files["debian/copyright"].decode("utf-8"),
        "notice": "Giữ source package, authors/translators, GPL và source references; chỉ trích PO vi đúng scope, không sửa text hoặc tự gán group/accepted."}
    with exclusive_writer(directory / ".writer"):
        immutable_bytes(_safe_path(ROOT, area + "/candidates.jsonl", prefix=area), b"".join(canonical(p) + b"\n" for p in candidates))
        for name, value in (("credit.json", credit), ("collection-report.json", report)):
            atomic_document(_safe_path(ROOT, area + "/" + name, prefix=area), value, immutable=True)
    return {"directory": str(directory), **{k:v for k,v in report.items() if k != "per_file"}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(execute=args.execute), ensure_ascii=False, indent=2))
