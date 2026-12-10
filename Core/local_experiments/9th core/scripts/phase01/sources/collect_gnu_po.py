"""Giữ PO GNU đã chỉ định và bằng chứng release; chỉ tạo ứng viên chưa duyệt."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import re
from pathlib import Path, PurePosixPath
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.configuration import load_scaffold
from core9.phase01.source_po import inspect_po, parse_po
from core9.phase01.storage import PipelineError, atomic_document, canonical, digest, exclusive_writer
from collect_gnome_po import immutable_bytes
from process_public_review import local_base, read
from core9.phase01.text_checks import pair_key

SOURCE = "gnu-wget-1-25-0-vi-s01"
COREUTILS = "gnu-coreutils-8-30-vi-s01"
TAR = "gnu-tar-1-35-vi-s01"
PARTED = "gnu-parted-3-6-vi-s01"
MAKE = "gnu-make-4-4-1-vi-s01"
BASH = "gnu-bash-5-2-vi-s01"
FINDUTILS = "gnu-findutils-4-9-0-vi-s01"
GREP = "gnu-grep-3-11-vi-s01"
DIFFUTILS = "gnu-diffutils-3-10-vi-s01"
GLIB = "glib-2-74-6-vi-s01"
GETTEXT = "gnu-gettext-tools-0-22-5-vi-s01"
PO = "wget-1.25.0.vi.po"
ARCHIVE = "wget-1.25.0.tar.gz"
PO_URL = "https://www.translationproject.org/PO-files/vi/" + PO
ARCHIVE_URL = "https://ftp.gnu.org/gnu/wget/" + ARCHIVE
# Pins của hai lần tải đầu đã lưu receipt, không xác nhận chữ ký phát hành.
PINS = {PO: "681e25152cc79f8348a42988263515cfffb06ae936dc5ee760ba9bac5d883a4e",
        ARCHIVE: "766e48423e79359ea31e41db9e5c289675947a7fcf2efdcedb726ac9d0da3784"}
CORE_ARCHIVE = "coreutils-8.30.tar.xz"
CORE_URL = "https://ftp.gnu.org/gnu/coreutils/" + CORE_ARCHIVE
CORE_SHA256 = "e831b3a86091496cdba720411f9748de81507798f6130adeaef872d206e1b057"
TAR_ARCHIVE = "tar-1.35.tar.xz"
TAR_URL = "https://ftp.gnu.org/gnu/tar/" + TAR_ARCHIVE
TAR_SHA256 = "4d62ff37342ec7aed748535323930c7cf94acf71c3591882b26a7ea50f3edc16"
PARTED_ARCHIVE = "parted-3.6.tar.xz"
PARTED_URL = "https://ftp.gnu.org/gnu/parted/" + PARTED_ARCHIVE
PARTED_SHA256 = "3b43dbe33cca0f9a18601ebab56b7852b128ec1a3df3a9b30ccde5e73359e612"
MAKE_ARCHIVE = "make-4.4.1.tar.gz"
MAKE_URL = "https://ftp.gnu.org/gnu/make/" + MAKE_ARCHIVE
MAKE_SHA256 = "dd16fb1d67bfab79a72f5e8390735c49e3e8e70b4945a15ab1f81ddb78658fb3"
BASH_ARCHIVE = "bash-5.2.tar.gz"
BASH_URL = "https://ftp.gnu.org/gnu/bash/" + BASH_ARCHIVE
BASH_SHA256 = "a139c166df7ff4471c5e0733051642ee5556c1cc8a4a78f145583c5c81ab32fb"
FIND_ARCHIVE = "findutils-4.9.0.tar.xz"
FIND_URL = "https://ftp.gnu.org/gnu/findutils/" + FIND_ARCHIVE
FIND_SHA256 = "a2bfb8c09d436770edc59f50fa483e785b161a3b7b9d547573cb08065fd462fe"
GREP_ARCHIVE = "grep-3.11.tar.xz"
GREP_URL = "https://ftp.gnu.org/gnu/grep/" + GREP_ARCHIVE
GREP_SHA256 = "1db2aedde89d0dea42b16d9528f894c8d15dae4e190b59aecc78f5a951276eab"
DIFF_ARCHIVE = "diffutils-3.10.tar.xz"
DIFF_URL = "https://ftp.gnu.org/gnu/diffutils/" + DIFF_ARCHIVE
DIFF_SHA256 = "90e5e93cc724e4ebe12ede80df1634063c7a855692685919bfe60b556c9bd09e"
GLIB_ARCHIVE = "glib-2.74.6.tar.xz"
GLIB_URL = "https://download.gnome.org/sources/glib/2.74/" + GLIB_ARCHIVE
GLIB_SHA256 = "069cf7e51cd261eb163aaf06c8d1754c6835f31252180aff5814e5afc7757fbc"
GETTEXT_ARCHIVE = "gettext-0.22.5.tar.xz"
GETTEXT_URL = "https://ftp.gnu.org/gnu/gettext/" + GETTEXT_ARCHIVE
GETTEXT_SHA256 = "fe10c37353213d78a5b83d48af231e005c4da84db5ce88037d88355938259640"


def fetch(url):
    if url not in (PO_URL, ARCHIVE_URL, CORE_URL, TAR_URL, PARTED_URL, MAKE_URL, BASH_URL, FIND_URL, GREP_URL, DIFF_URL, GLIB_URL, GETTEXT_URL):
        raise PipelineError("URL ngoài artifact GNU đã chỉ định")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "core9-source-collection"}), timeout=30) as response:
        if response.geturl() != url:
            raise PipelineError("Redirect ngoài snapshot")
        raw = response.read(12_000_001)
    if len(raw) > 12_000_000:
        raise PipelineError("Artifact vượt12MB")
    return raw


def package_evidence(po_raw, archive_raw, *, source=SOURCE):
    """Đối chiếu cặp với PO của release, chỉ trích notice/header cần dùng."""
    def active(rows):
        return {(r.get("msgctxt"), r["msgid"]): r.get("msgstr") for r in rows
                if r["msgid"] and not r["obsolete"] and "msgid_plural" not in r}

    rows = parse_po(po_raw)
    files = {}
    if source not in (SOURCE, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT):
        raise PipelineError("GNU source ngoài phạm vi")
    package = {SOURCE: "wget-1.25.0", COREUTILS: "coreutils-8.30", TAR: "tar-1.35", PARTED: "parted-3.6", MAKE: "make-4.4.1", BASH: "bash-5.2", FINDUTILS: "findutils-4.9.0", GREP: "grep-3.11", DIFFUTILS: "diffutils-3.10", GLIB: "glib-2.74.6", GETTEXT: "gettext-0.22.5"}[source]
    with tarfile.open(fileobj=io.BytesIO(archive_raw), mode="r:*") as archive:
        def member(name):
            info = archive.getmember(package + "/" + name)
            if not info.isfile() or info.size > 2_000_000:
                raise PipelineError("Member Wget không phải file nhỏ trong release")
            return archive.extractfile(info).read()

        files["package-vi.po"] = member("gettext-tools/po/vi.po" if source == GETTEXT else "po/vi.po")
        if active(rows) != active(parse_po(files["package-vi.po"])):
            raise PipelineError("Cặp TP khác PO đúng release; không tự sửa hoặc suy mapping")
        notice_files = ("LICENSES/LGPL-2.1-or-later.txt", "README.md", "glib.doap", "po/POTFILES.in") if source == GLIB else ("COPYING", "README", "AUTHORS")
        for name in notice_files:
            files[name] = member(name)
        headers = {}
        for ref in sorted({ref.split(":", 1)[0] for row in rows if not row["obsolete"] for ref in row["references"]}):
            member_ref = ref[3:] if source == GLIB and ref.startswith("../") else ref
            path = PurePosixPath(member_ref)
            allowed = {SOURCE: ("src",), COREUTILS: ("src", "lib"),
                       TAR: ("src", "gnu", "lib", "rmt", "tests"),
                       PARTED: ("lib", "libparted", "parted", "partprobe"), MAKE: ("src",), BASH: ("builtins", "lib"), FINDUTILS: ("find", "lib", "locate", "xargs"), GREP: ("src", "lib"), DIFFUTILS: ("src", "lib"), GLIB: ("gio", "glib"), GETTEXT: ("src", "gnulib-lib", "libgettextpo")}[source]
            depth_ok = 2 <= len(path.parts) <= 5 if source in (PARTED, MAKE, GLIB) else len(path.parts) == 2
            safe_unit = depth_ok and ".." not in path.parts and path.parts[0] in allowed and path.suffix in (".c", ".h")
            if source == GETTEXT:
                safe_unit = len(path.parts) == 2 and ".." not in path.parts and path.parts[0] in allowed and path.suffix in (".c", ".h", ".y")
            if source == BASH:
                safe_unit = ".." not in path.parts and (
                    (len(path.parts) == 1 and path.suffix in (".c", ".h", ".y")) or
                    (len(path.parts) == 2 and path.parts[0] == "builtins" and path.suffix in (".c", ".h", ".def")) or
                    (len(path.parts) == 3 and path.parts[:2] in (("lib", "malloc"), ("lib", "sh")) and path.suffix in (".c", ".h")))
            if not safe_unit:
                raise PipelineError("Locator ngoài unit source GNU được giao")
            archive_ref = "gettext-tools/" + member_ref if source == GETTEXT else member_ref
            try:
                raw = member(archive_ref)
            except KeyError:
                if source != BASH:
                    raise
                headers[ref] = {"status": "not_found_at_release", "archive_member_sha256": None, "copyright_header": ""}
                continue  # Không đoán generated version2.c hoặc dùng basename khác.
            if source not in (PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT) and (not raw.startswith(b"/*") or b"*/" not in raw):
                raise PipelineError("Thiếu header quyền của unit")
            # Các snapshot đã thu thập giữ thuật toán/bytes header cũ. Nguồn
            # Parted mới giữ đủ mọi comment đầu, không cắt mất grant sau title.
            header = (re.match(br"\s*(?:/\*.*?\*/\s*)*", raw, re.S).group()
                      if source in (PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT) else raw.split(b"*/", 1)[0] + b"*/\n")
            if source == BASH and path.suffix == ".def":
                header = raw.split(b"\n$", 1)[0] + b"\n" if b"\n$" in raw else b""
            headers[ref] = {"archive_member_sha256": hashlib.sha256(raw).hexdigest(),
                            "copyright_header": header.decode("utf-8"),
                            **({"archive_member": package + "/" + archive_ref} if source in (GLIB, GETTEXT) else {})}
        files["source-headers.json"] = canonical({"source_id": source, "units": headers})
    return files, {"active_singular_pairs_equal": len(active(rows)),
                   "package_po_sha256": hashlib.sha256(files["package-vi.po"]).hexdigest(),
                   "referenced_source_units": len(headers)}


def run(*, execute=False, source=SOURCE):
    if execute is not True:
        raise PipelineError("Chưa giao thu thập; chưa I/O/network")
    if source not in (SOURCE, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT):
        raise PipelineError("GNU source ngoài phạm vi")
    config = load_scaffold(ROOT)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Thu thập không mở actions/dispatch")
    directory = ROOT / "data/sources" / source
    if (directory / "deferred.json").exists():
        raise PipelineError("Nguồn đã gác sau một lần khắc phục; chuyển nguồn khác")
    previous = read(directory / "download-metadata.json") if (directory / "download-metadata.json").exists() else None
    downloaded = {}
    artifacts = {SOURCE: ((PO, PO_URL, PINS[PO]), (ARCHIVE, ARCHIVE_URL, PINS[ARCHIVE])),
                 COREUTILS: ((CORE_ARCHIVE, CORE_URL, CORE_SHA256),), TAR: ((TAR_ARCHIVE, TAR_URL, TAR_SHA256),),
                 PARTED: ((PARTED_ARCHIVE, PARTED_URL, PARTED_SHA256),), MAKE: ((MAKE_ARCHIVE, MAKE_URL, MAKE_SHA256),), BASH: ((BASH_ARCHIVE, BASH_URL, BASH_SHA256),), FINDUTILS: ((FIND_ARCHIVE, FIND_URL, FIND_SHA256),), GREP: ((GREP_ARCHIVE, GREP_URL, GREP_SHA256),), DIFFUTILS: ((DIFF_ARCHIVE, DIFF_URL, DIFF_SHA256),), GLIB: ((GLIB_ARCHIVE, GLIB_URL, GLIB_SHA256),), GETTEXT: ((GETTEXT_ARCHIVE, GETTEXT_URL, GETTEXT_SHA256),)}[source]
    for name, url, pin in artifacts:
        path = directory / "original" / name
        raw = path.read_bytes() if path.exists() else fetch(url)
        if hashlib.sha256(raw).hexdigest() != pin:
            raise PipelineError("Artifact khác pin; không repin/tải đè")
        immutable_bytes(path, raw)  # Lưu nguyên trước parsing.
        downloaded[name] = raw
    if source == SOURCE:
        po_raw, archive_raw, po_path = downloaded[PO], downloaded[ARCHIVE], PO
        package_name, version, po_url, archive_url = "GNU Wget", "1.25.0", PO_URL, ARCHIVE_URL
    else:
        archive_name, archive_url, _ = artifacts[0]
        archive_raw, po_path = downloaded[archive_name], "package-vi.po"
        member_prefix = {COREUTILS: "coreutils-8.30", TAR: "tar-1.35", PARTED: "parted-3.6", MAKE: "make-4.4.1", BASH: "bash-5.2", FINDUTILS: "findutils-4.9.0", GREP: "grep-3.11", DIFFUTILS: "diffutils-3.10", GLIB: "glib-2.74.6", GETTEXT: "gettext-0.22.5"}[source]
        with tarfile.open(fileobj=io.BytesIO(archive_raw), mode="r:*") as archive:
            po_member = member_prefix + ("/gettext-tools/po/vi.po" if source == GETTEXT else "/po/vi.po")
            info = archive.getmember(po_member)
            if not info.isfile() or info.size > 2_000_000:
                raise PipelineError("GNU PO không phải member nhỏ")
            po_raw = archive.extractfile(info).read()
        package_name, version = {COREUTILS: ("GNU Coreutils", "8.30"), TAR: ("GNU Tar", "1.35"), PARTED: ("GNU Parted", "3.6"), MAKE: ("GNU Make", "4.4.1"), BASH: ("GNU Bash", "5.2"), FINDUTILS: ("GNU Findutils", "4.9.0"), GREP: ("GNU Grep", "3.11"), DIFFUTILS: ("GNU Diffutils", "3.10"), GLIB: ("GLib", "2.74.6"), GETTEXT: ("GNU Gettext Tools", "0.22.5")}[source]
        po_url = archive_url + "#" + po_member
    files, comparison = package_evidence(po_raw, archive_raw, source=source)
    files.update(downloaded)
    references = {pair_key(r["pair"]) for r in local_base(config)["records"]}
    candidates, report, header = inspect_po(po_raw, source_id=source, references=references)
    metadata = {"source_id": source, "package": package_name, "version": version,
        "repository": "https://gitlab.gnome.org/GNOME/glib" if source == GLIB else "https://www.gnu.org/software/" + {SOURCE: "wget/", COREUTILS: "coreutils/", TAR: "tar/", PARTED: "parted/", MAKE: "make/", BASH: "bash/", FINDUTILS: "findutils/", GREP: "grep/", DIFFUTILS: "diffutils/", GETTEXT: "gettext/"}[source], "po_url": po_url,
        "archive_url": archive_url, "po_path": po_path,
        "retrieved_utc": previous["retrieved_utc"] if previous else datetime.now(timezone.utc).isoformat(),
        "authentication": "HTTPS and pinned SHA256; release signature not verified",
        "files": {name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)} for name, raw in files.items()},
        "package_po_comparison": comparison, "source_role": "public_source_collection_unreviewed"}
    credit = {"source_id": source, "po_header": header,
        "license": files["LICENSES/LGPL-2.1-or-later.txt" if source == GLIB else "COPYING"].decode("utf-8"),
        "package_readme": files["README.md" if source == GLIB else "README"].decode("utf-8"),
        "package_authors": files["glib.doap" if source == GLIB else "AUTHORS"].decode("utf-8"),
        **({"authors_member": "glib.doap", "license_member": "LICENSES/LGPL-2.1-or-later.txt", "locator_basis": "PO ../ references resolved once against po/; archive member retained, no filesystem extraction"} if source == GLIB else {}),
        "source_headers_ref": f"data/sources/{source}/original/source-headers.json",
        "notice": "Giữ nguyên PO/text/locator, translator và copyright; ứng viên chưa duyệt nghĩa/group/quyền."}
    report.update(source_id=source, reference_unique_pairs=len(references), metadata_sha256=digest(metadata),
                  holdout_selected=False, holdout_locked=False)
    with exclusive_writer(directory / ".writer"):
        for name, raw in files.items():
            immutable_bytes(directory / "original" / name, raw)
        immutable_bytes(directory / "candidates.jsonl", b"".join(canonical(row) + b"\n" for row in candidates))
        for name, value in (("download-metadata.json", metadata), ("credit.json", credit), ("collection-report.json", report)):
            atomic_document(directory / name, value, immutable=True)
    return {"directory": str(directory), **report}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--source", choices=(SOURCE, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT), default=SOURCE)
    args = parser.parse_args()
    print(json.dumps(run(execute=args.execute, source=args.source), ensure_ascii=False))
