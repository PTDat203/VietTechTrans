"""Chỉ lấy header credit/license của trang GNOME được PO đã pin trỏ tới."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.configuration import load_scaffold
from core9.phase01.storage import PipelineError, atomic_document, checked_document, digest, unique_object

SOURCE = "gnome-user-docs-43-vi-s01"
COMMIT = "83bec24dc34b9a434a276924d5cddd09ae18b29a"
BASE = f"https://raw.githubusercontent.com/GNOME/gnome-user-docs/{COMMIT}/gnome-help/"


def application_unit_proofs(candidates, archive_raw, *, source_id, commit):
    """Chỉ chứng minh locator/EN literal/header; không duyệt nghĩa hoặc cấp quyền.

    PO cũ có thể dùng đường trước khi repo chuyển vào src/. Chỉ thử đúng hai
    path ấy và yêu cầu toàn EN xuất hiện nguyên bytes, không đoán từ basename.
    Thiếu/khác/ambiguous giữ pending; không tìm kiếm toàn cây hoặc sửa text.
    """
    repositories = {"evolution-3-46-4-vi-s01": "evolution", "evolution-data-server-3-46-4-vi-s01": "evolution-data-server"}
    if source_id not in repositories or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise PipelineError("Application rights ngoài đúng repository/commit")
    wanted, paths = set(), {}
    for row in candidates:
        for ref in row["references"]:
            path = ref.rsplit(":", 1)[0].removeprefix("../")
            relative = PurePosixPath(path)
            if relative.is_absolute() or ".." in relative.parts or relative.suffix not in (".c", ".h"):
                raise PipelineError("Application locator không an toàn")
            choices = (path, "src/" + path) if not path.startswith("src/") else (path,)
            paths[ref] = choices
            wanted.update(choices)
    prefix = repositories[source_id] + "-" + commit + "/"
    contents, units = {}, {}
    with tarfile.open(fileobj=io.BytesIO(archive_raw), mode="r:gz") as archive:
        for item in archive:
            if not item.name.startswith(prefix) or item.name[len(prefix):] not in wanted:
                continue
            path = item.name[len(prefix):]
            if path in units:
                raise PipelineError("Application archive có member lặp")
            if not item.isfile() or item.size > 2_000_000:
                units[path] = {"status": "unsupported_member"}
                continue
            raw = archive.extractfile(item).read()
            if sum(len(v) for v in contents.values()) + len(raw) > 100_000_000:
                raise PipelineError("Phần source được chỉ định vượt100MB")
            header = re.match(br"\s*(?:/\*.*?\*/\s*)*", raw, re.S).group()
            units[path] = {"status": "unit_available", "member_sha256": hashlib.sha256(raw).hexdigest(),
                           "copyright_header": header.decode("utf-8")}
            contents[path] = raw
    proofs = {}
    for index, row in enumerate(candidates):
        matches, supported = {}, bool(row["references"])
        for ref in row["references"]:
            found = [p for p in paths[ref] if p in contents and row["en"].encode("utf-8") in contents[p]]
            if len(found) != 1:
                supported = False
            matches[ref] = {"exact_en_matching_paths": found, "attempted_paths": list(paths[ref])}
        proofs[str(index)] = {"status": "exact_parent_unit_found" if supported else "pending_parent_mapping",
                              "candidate_en_sha256": hashlib.sha256(row["en"].encode("utf-8")).hexdigest(),
                              "references": matches}
    return {"source_id": source_id, "commit": commit, "archive_sha256": hashlib.sha256(archive_raw).hexdigest(),
            "units": units, "candidate_unit_proofs": proofs, "quality_reviewed": 0, "eligible_added": 0}


def page_url(reference):
    path = PurePosixPath(reference)
    if (path.is_absolute() or len(path.parts) != 2 or path.parts[0] != "C" or
            path.suffix != ".page" or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_." for c in path.name)):
        raise PipelineError("Ngoài phạm vi header trang GNOME đã chỉ định")
    return BASE + path.as_posix()


def extract_header(raw):
    """Chỉ trả credit/revision/license/include; không lưu nội dung trang/desc."""
    opening = re.search(br"<info(?:\s[^>]*)?>", raw)
    end = raw.find(b"</info>")
    if opening is None or end < opening.start():
        raise PipelineError("Chưa đọc đủ info header trong giới hạn; không suy quyền")
    start = opening.start()
    fragment = raw[start:end + len(b"</info>")]
    try:
        page = re.search(br"<page(?:\s[^>]*)?>", raw[:start])
        # Namespace declarations có thể ở page, không nằm trong info. Chỉ
        # giữ opening tag để parse metadata; không đọc/lưu body của trang.
        info = (ET.fromstring(page.group() + fragment + b"</page>")[0]
                if page is not None else ET.fromstring(fragment))
    except ET.ParseError as error:
        raise PipelineError("Header metadata XML không đọc an toàn được") from error
    allowed = {"credit", "license", "include", "revision"}
    return {"header_slice_sha256": hashlib.sha256(fragment).hexdigest(),
            "metadata_xml": [ET.tostring(node, encoding="unicode") for node in info
                             if node.tag.rsplit("}", 1)[-1] in allowed]}


def extract_title(raw):
    """Tên tác phẩm phục vụ attribution; không lưu đoạn nội dung theo sau."""
    end = raw.find(b"</info>")
    title = re.match(br"(?:\s|<!--.*?-->)*(<title(?:\s[^>]*)?>.*?</title>)", raw[end + len(b"</info>"):], re.S) if end >= 0 else None
    if title is None:
        raise PipelineError("Chưa có title metadata trong phạm vi header đã đọc")
    page = re.search(br"<page(?:\s[^>]*)?>", raw[:end])
    fragment = title[1]
    try:
        node = (ET.fromstring(page.group() + fragment + b"</page>")[0]
                if page is not None else ET.fromstring(fragment))
    except ET.ParseError as error:
        raise PipelineError("Title metadata chưa parse được") from error
    return {"work_title": "".join(node.itertext()), "title_xml": fragment.decode("utf-8")}


def fetch(url):
    if not (url == BASE + "C/legal.xml" or url.startswith(BASE + "C/") and
            page_url(url[len(BASE):]) == url):
        raise PipelineError("URL ngoài đúng commit/phạm vi quyền")
    request = urllib.request.Request(url, headers={"User-Agent": "core9-rights-metadata", "Range": "bytes=0-16383"})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            if response.geturl() != url:
                raise PipelineError("Redirect ngoài ref; không nhận bằng chứng")
            return response.read(16384)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def run(*, execute=False, titles=False):
    if execute is not True:
        raise PipelineError("Chưa được giao đọc metadata web; chưa I/O/network")
    config = load_scaffold(ROOT)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Không mở actions/dispatch khi đọc quyền")
    base = ROOT / "data/sources/review-20261130-v2"
    inputs = checked_document(json.loads((base / "inputs.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object))
    candidate = ROOT / "data/sources" / SOURCE / "candidates.jsonl"
    raw = candidate.read_bytes()
    if hashlib.sha256(raw).hexdigest() != inputs["candidate_sources"][SOURCE]["candidate_bytes_sha256"]:
        raise PipelineError("Candidate khác binding; không repin")
    rows = [json.loads(line, object_pairs_hook=unique_object) for line in raw.decode("utf-8").splitlines()]
    pages = sorted({ref.split(":", 1)[0] for row in rows for ref in row["references"]} - {"C/legal.xml"})
    for page in pages:
        page_url(page)
    area = base / "rights/gnome"
    if titles:
        for page in pages:
            header = checked_document(json.loads((area / (PurePosixPath(page).stem + ".json")).read_text(encoding="utf-8"), object_pairs_hook=unique_object))
            if header["status"] != "header_available":
                continue
            destination = base / "rights/gnome-titles" / (PurePosixPath(page).stem + ".json")
            if destination.exists():
                previous = checked_document(json.loads(destination.read_text(encoding="utf-8"), object_pairs_hook=unique_object))
                if (previous["source_id"] != SOURCE or previous["commit"] != COMMIT or previous["page"] != page or
                        previous["url"] != page_url(page) or previous["header_document_sha256"] != digest(header)):
                    raise PipelineError("Title metadata khác target/binding đã lưu")
                continue
            raw = fetch(page_url(page))
            if raw is None or extract_header(raw)["header_slice_sha256"] != header["header_slice_sha256"]:
                raise PipelineError("Title/header nguồn khác binding đã lưu; không repin")
            atomic_document(destination, {"source_id": SOURCE, "commit": COMMIT, "page": page,
                "url": page_url(page), "header_document_sha256": digest(header), **extract_title(raw)}, immutable=True)
        print("Saved work-title metadata separately; existing headers/originals unchanged.")
        return
    completed, pending = 0, 0
    for page in pages:
        destination = area / (PurePosixPath(page).stem + ".json")
        if destination.exists():
            value = checked_document(json.loads(destination.read_text(encoding="utf-8"), object_pairs_hook=unique_object))
            if value["url"] != page_url(page) or value["commit"] != COMMIT:
                raise PipelineError("Header local khác nguồn đã pin; không ghi đè")
        else:
            header = fetch(page_url(page))
            value = {"commit": COMMIT, "source_id": SOURCE, "page": page, "url": page_url(page),
                     "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                     "status": "header_available" if header is not None else "not_found_at_snapshot",
                     **(extract_header(header) if header is not None else {})}
            atomic_document(destination, value, immutable=True)
        completed += value["status"] == "header_available"
        pending += value["status"] != "header_available"
    legal_ref = area / "legal.json"
    if not legal_ref.exists():
        raw = fetch(BASE + "C/legal.xml")
        if raw is None or len(raw) >= 16384:
            raise PipelineError("Thiếu hoặc vượt giới hạn license fragment")
        ET.fromstring(raw)
        atomic_document(legal_ref, {"source_id": SOURCE, "commit": COMMIT, "url": BASE + "C/legal.xml",
                        "sha256": hashlib.sha256(raw).hexdigest(), "license_xml": raw.decode("utf-8")}, immutable=True)
    print(json.dumps({"header_available": completed, "metadata_pending": pending,
                      "directory": str(area), "eligible_added": 0}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--titles", action="store_true")
    args = parser.parse_args()
    run(execute=args.execute, titles=args.titles)
