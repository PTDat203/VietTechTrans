"""Archive/PO giả lập riêng; không dùng nguồn thật làm fixture."""
import io
import hashlib
import json
import sys
import tarfile
from unittest.mock import patch
from .test_pipeline import FixtureCase, ROOT
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
import collect_gnu_po as collector
import process_public_review as reader
from core9.phase01.storage import PipelineError, digest


PO = b'# SYNTHETIC translator\nmsgid ""\nmsgstr "Language: vi\\n"\n\n#: src/test.c:2\nmsgid "SYNTHETIC message."\nmsgstr "SYNTHETIC translation."\n'


def archive(po=PO, *, link=False, package="wget-1.25.0", unit="src/test.c", unit_raw=None, mode="w:gz", extra_members=None):
    buffer = io.BytesIO()
    members = {"po/vi.po": po, "COPYING": b"SYNTHETIC LICENSE", "README": b"SYNTHETIC README",
               "AUTHORS": b"SYNTHETIC AUTHOR", unit: unit_raw or b"/* SYNTHETIC copyright grant */\nvoid synthetic();"}
    members.update(extra_members or {})
    with tarfile.open(fileobj=buffer, mode=mode) as result:
        for name, raw in members.items():
            info = tarfile.TarInfo(package + "/" + name)
            if link and name == "src/test.c":
                info.type, info.linkname = tarfile.SYMTYPE, "../../outside.c"
                result.addfile(info)
            else:
                info.size = len(raw)
                result.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


class GnuSourceTests(FixtureCase):
    def test_package_pairs_and_unit_headers_are_bound_without_extracting_code(self):
        files, report = collector.package_evidence(PO, archive())
        self.assertEqual(report["active_singular_pairs_equal"], 1)
        self.assertEqual(report["referenced_source_units"], 1)
        self.assertEqual(files["package-vi.po"], PO)
        self.assertIn(b"SYNTHETIC copyright grant", files["source-headers.json"])
        self.assertNotIn(b"void synthetic", files["source-headers.json"])
        self.assertNotIn("src/test.c", files)

    def test_different_pairs_unsafe_ref_and_symlink_stop_without_rescue(self):
        with self.assertRaises(PipelineError):
            collector.package_evidence(PO, archive(PO.replace(b"translation.", b"changed.")))
        with self.assertRaises(PipelineError):
            collector.package_evidence(PO, archive(link=True))
        unsafe = PO.replace(b"src/test.c", b"../../outside.c")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe))

    def test_coreutils_uses_own_release_po_and_explicit_lib_unit(self):
        po = PO.replace(b"src/test.c", b"lib/test.h")
        files, counts = collector.package_evidence(po, archive(po, package="coreutils-8.30", unit="lib/test.h"), source=collector.COREUTILS)
        self.assertEqual(files["package-vi.po"], po)
        self.assertEqual(counts["active_singular_pairs_equal"], 1)
        self.assertIn(collector.COREUTILS.encode(), files["source-headers.json"])
        with self.assertRaises(PipelineError): collector.package_evidence(po, archive(po), source="unknown")

    def test_tar_own_release_limits_headers_to_explicit_source_directories(self):
        for directory in ("src", "gnu", "lib", "rmt", "tests"):
            unit = directory + "/test.c"
            po = PO.replace(b"src/test.c", unit.encode())
            files, counts = collector.package_evidence(po, archive(po, package="tar-1.35", unit=unit), source=collector.TAR)
            self.assertEqual(files["package-vi.po"], po)
            self.assertEqual(counts["referenced_source_units"], 1)
            self.assertIn(collector.TAR.encode(), files["source-headers.json"])
        po = PO.replace(b"src/test.c", b"gnu/test.c")
        with self.assertRaises(PipelineError):
            collector.package_evidence(po, archive(po, unit="gnu/test.c"))

    def test_parted_deep_locator_keeps_complete_notice_without_code(self):
        unit = "libparted/fs/synthetic/test.c"
        po = PO.replace(b"src/test.c", unit.encode())
        raw = b"/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nvoid synthetic();"
        # Whitespace được giữ; unit không có notice chỉ có metadata rỗng,
        # không tự cấp GPL từ package.
        for body in (b" \n" + raw, b"#include <synthetic.h>\nvoid synthetic();"):
            extra, _ = collector.package_evidence(po, archive(po, package="parted-3.6", unit=unit, unit_raw=body), source=collector.PARTED)
            notice = json.loads(extra["source-headers.json"])["units"][unit]["copyright_header"]
            self.assertEqual(bool(notice), body.lstrip().startswith(b"/*"))
        files, counts = collector.package_evidence(po, archive(po, package="parted-3.6", unit=unit, unit_raw=raw), source=collector.PARTED)
        self.assertEqual(counts["referenced_source_units"], 1)
        self.assertIn(b"SYNTHETIC GPL grant", files["source-headers.json"])
        self.assertNotIn(b"void synthetic", files["source-headers.json"])
        unsafe = po.replace(unit.encode(), b"libparted/../../outside.c")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe, package="parted-3.6", unit="libparted/../../outside.c"), source=collector.PARTED)

    def test_make_own_release_nested_unit_and_full_notice(self):
        unit = "src/w32/synthetic.c"
        po = PO.replace(b"src/test.c", unit.encode())
        raw = b"/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nvoid synthetic();"
        files, report = collector.package_evidence(po, archive(po, package="make-4.4.1", unit=unit, unit_raw=raw), source=collector.MAKE)
        self.assertEqual(report["active_singular_pairs_equal"], 1)
        self.assertIn(b"SYNTHETIC GPL grant", files["source-headers.json"])
        self.assertNotIn(b"void synthetic", files["source-headers.json"])
        unsafe = po.replace(unit.encode(), b"src/../../outside.c")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe, package="make-4.4.1", unit="src/../../outside.c"), source=collector.MAKE)

    def test_bash_plain_def_notice_and_missing_generated_unit_stay_explicit(self):
        unit = "builtins/synthetic.def"
        po = PO.replace(b"src/test.c", unit.encode())
        raw = b"SYNTHETIC title\nSYNTHETIC GPL grant\n$BUILTIN synthetic\nSYNTHETIC body"
        files, counts = collector.package_evidence(po, archive(po, package="bash-5.2", unit=unit, unit_raw=raw), source=collector.BASH)
        notice = json.loads(files["source-headers.json"])["units"][unit]["copyright_header"]
        self.assertIn("SYNTHETIC GPL grant", notice)
        self.assertNotIn("$BUILTIN", notice)
        missing = po.replace(unit.encode(), b"missing.c")
        files, _ = collector.package_evidence(missing, archive(missing, package="bash-5.2", unit=unit, unit_raw=raw), source=collector.BASH)
        item = json.loads(files["source-headers.json"])["units"]["missing.c"]
        self.assertEqual(item["status"], "not_found_at_release")
        self.assertEqual(item["copyright_header"], "")
        self.assertIsNone(item["archive_member_sha256"])
        unsafe = po.replace(unit.encode(), b"builtins/../../outside.def")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe, package="bash-5.2", unit="builtins/../../outside.def"), source=collector.BASH)

    def test_findutils_release_parent_directories_are_explicit(self):
        for directory in ("find", "lib", "locate", "xargs"):
            unit = directory + "/synthetic.c"
            po = PO.replace(b"src/test.c", unit.encode())
            raw = b"/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nvoid synthetic();"
            files, counts = collector.package_evidence(po, archive(po, package="findutils-4.9.0", unit=unit, unit_raw=raw), source=collector.FINDUTILS)
            self.assertIn(b"SYNTHETIC GPL grant", files["source-headers.json"])
            self.assertNotIn(b"void synthetic", files["source-headers.json"])
        unsafe = PO.replace(b"src/test.c", b"../outside.c")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe, package="findutils-4.9.0", unit="../outside.c"), source=collector.FINDUTILS)

    def test_grep_diffutils_release_po_and_complete_unit_notice(self):
        for source, package in ((collector.GREP, "grep-3.11"), (collector.DIFFUTILS, "diffutils-3.10")):
            raw = b"/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nvoid synthetic();"
            files, report = collector.package_evidence(PO, archive(PO, package=package, unit_raw=raw), source=source)
            self.assertEqual(report["active_singular_pairs_equal"], 1)
            self.assertIn(b"SYNTHETIC GPL grant", files["source-headers.json"])
            self.assertNotIn(b"void synthetic", files["source-headers.json"])
            with self.assertRaises(KeyError):
                collector.package_evidence(PO, archive(PO, unit_raw=raw), source=source)

    def test_glib_po_relative_locator_reads_exact_member_and_original_notices(self):
        unit = "gio/synthetic.c"
        po = PO.replace(b"src/test.c", b"../gio/synthetic.c")
        extra = {"LICENSES/LGPL-2.1-or-later.txt": b"SYNTHETIC license", "README.md": b"SYNTHETIC readme", "glib.doap": b"SYNTHETIC authors", "po/POTFILES.in": unit.encode()}
        raw = b"/* SYNTHETIC title */\n/* SYNTHETIC SPDX-License-Identifier: LGPL-2.1-or-later */\nvoid synthetic();"
        files, report = collector.package_evidence(po, archive(po, package="glib-2.74.6", unit=unit, unit_raw=raw, extra_members=extra), source=collector.GLIB)
        header = json.loads(files["source-headers.json"])["units"]["../gio/synthetic.c"]
        self.assertEqual(header["archive_member"], "glib-2.74.6/gio/synthetic.c")
        self.assertIn("LGPL-2.1-or-later", header["copyright_header"])
        self.assertNotIn("void synthetic", header["copyright_header"])
        self.assertIn("glib.doap", files)
        self.assertNotIn("AUTHORS", files)
        unsafe = po.replace(b"../gio/", b"../../gio/")
        with self.assertRaises(PipelineError):
            collector.package_evidence(unsafe, archive(unsafe, package="glib-2.74.6", unit=unit, extra_members=extra), source=collector.GLIB)

    def test_gettext_tools_po_and_units_are_bound_to_exact_subtree(self):
        raw = b"/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nvoid synthetic();"
        extra = {"gettext-tools/po/vi.po": PO}
        files, counts = collector.package_evidence(PO, archive(PO, package="gettext-0.22.5", unit="gettext-tools/src/test.c", unit_raw=raw, extra_members=extra), source=collector.GETTEXT)
        notice = json.loads(files["source-headers.json"])["units"]["src/test.c"]
        self.assertEqual(notice["archive_member"], "gettext-0.22.5/gettext-tools/src/test.c")
        self.assertIn("SYNTHETIC GPL grant", notice["copyright_header"])
        self.assertNotIn("void synthetic", notice["copyright_header"])
        extra["gettext-tools/po/vi.po"] = PO.replace(b"translation.", b"changed.")
        with self.assertRaises(PipelineError):
            collector.package_evidence(PO, archive(PO, package="gettext-0.22.5", unit="gettext-tools/src/test.c", unit_raw=raw, extra_members=extra), source=collector.GETTEXT)

    def test_no_execute_stops_before_config_network_or_files(self):
        with patch.object(collector, "load_scaffold", side_effect=AssertionError("I/O")), patch.object(collector, "fetch", side_effect=AssertionError("network")):
            with self.assertRaises(PipelineError):
                collector.run()

    def rights_fixture(self):
        directory = self.ws.root / "data/sources" / reader.WGET / "original"
        directory.mkdir(parents=True)
        self.unit = {"archive_member_sha256": "a" * 64,
                     "copyright_header": "SYNTHETIC GNU General Public License either version 3 any later version"}
        self.headers = {"source_id": reader.WGET, "units": {"src/test.c": self.unit}}
        raw = json.dumps(self.headers).encode()
        (directory / "source-headers.json").write_bytes(raw)
        self.metadata = {"package": "SYNTHETIC GNU Wget", "version": "SYNTHETIC", "files": {"source-headers.json": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}},
                         "package_po_comparison": {"active_singular_pairs_equal": 1}}
        self.credit = {"po_header": {"comments": ["SYNTHETIC same license as the wget package"]},
                       "license": "SYNTHETIC full grant", "package_readme": "SYNTHETIC README", "package_authors": "SYNTHETIC AUTHORS"}
        self.decision = {"unit_rights_status": "supported_for_stated_scope_per_unit", "purpose": "research",
                         "snapshot_sha256": digest(self.metadata), "credit_sha256": digest(self.credit)}
        self.candidates = [{"entry_ordinal": 1, "po_line": 10, "references": ["src/test.c:3"],
                            "comments": [], "context": "SYNTHETIC context"}]
        return directory

    def mapped(self):
        return reader.gnu_rights(reader.WGET, self.candidates, self.metadata, self.credit, self.decision, "research")

    def test_rights_needs_pinned_unit_grant_and_preserves_credit(self):
        self.rights_fixture()
        with patch.object(reader, "ROOT", self.ws.root):
            rights = self.mapped()
            self.assertEqual(rights[0]["permitted_uses"], ["research", "validation", "test"])
            self.assertFalse(rights[0]["development_use"])
            self.assertIn("SYNTHETIC context", rights[0]["credit"])
            self.assertIn("SYNTHETIC AUTHORS", rights[0]["rights_evidence"])
            self.candidates[0]["references"] = ["src/unknown.c:5"]
            self.assertEqual(self.mapped(), {})  # Chưa đủ bằng chứng, không tự cấp quyền.

    def test_glib_rights_only_explicit_unit_lgpl21_and_bound_po_grant(self):
        directory = self.rights_fixture()
        target = directory.parent.parent / reader.GLIB
        directory.parent.rename(target)
        directory = target / "original"
        self.headers["source_id"] = reader.GLIB
        self.unit["copyright_header"] = "SYNTHETIC SPDX-License-Identifier: LGPL-2.1-or-later"
        self.credit["po_header"]["comments"] = ["SYNTHETIC same license as the glib package"]
        def pin():
            raw = json.dumps(self.headers).encode(); (directory / "source-headers.json").write_bytes(raw)
            self.metadata["files"]["source-headers.json"] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            self.decision.update(snapshot_sha256=digest(self.metadata), credit_sha256=digest(self.credit))
        with patch.object(reader, "ROOT", self.ws.root):
            pin()
            rights = reader.gnu_rights(reader.GLIB, self.candidates, self.metadata, self.credit, self.decision, "research")
            self.assertIn(0, rights)
            self.unit["copyright_header"] = "SYNTHETIC GNU General Public License either version 3 any later version"
            pin()
            self.assertEqual(reader.gnu_rights(reader.GLIB, self.candidates, self.metadata, self.credit, self.decision, "research"), {})

    def test_bad_rights_binding_or_original_io_stops_instead_of_pair_reject(self):
        directory = self.rights_fixture()
        with patch.object(reader, "ROOT", self.ws.root):
            self.decision["snapshot_sha256"] = "f" * 64
            with self.assertRaises(PipelineError): self.mapped()
            self.decision["snapshot_sha256"] = digest(self.metadata)
            (directory / "source-headers.json").write_bytes(b"SYNTHETIC changed")
            with self.assertRaises(PipelineError): self.mapped()
            (directory / "source-headers.json").unlink()
            with self.assertRaises(FileNotFoundError): self.mapped()

    def test_additional_notice_binds_same_coreutils_member_without_rewriting_old_header(self):
        directory = self.rights_fixture()
        directory.parent.rename(directory.parent.with_name(reader.COREUTILS))
        directory = self.ws.root / "data/sources" / reader.COREUTILS / "original"
        notice = "/* SYNTHETIC title */\n/* SYNTHETIC GNU General Public License either version 3 any later version */\n"
        unit_raw = notice.encode() + b"void synthetic();"
        old_unit = {"archive_member_sha256": hashlib.sha256(unit_raw).hexdigest(), "copyright_header": "/* SYNTHETIC title */"}
        header_raw = json.dumps({"source_id": reader.COREUTILS, "units": {"src/test.c": old_unit}}).encode()
        (directory / "source-headers.json").write_bytes(header_raw)
        archive_raw = archive(package="coreutils-8.30", unit_raw=unit_raw, mode="w:xz")
        (directory / "coreutils-8.30.tar.xz").write_bytes(archive_raw)
        self.metadata["files"] = {"source-headers.json": {"bytes": len(header_raw), "sha256": hashlib.sha256(header_raw).hexdigest()},
            "coreutils-8.30.tar.xz": {"bytes": len(archive_raw), "sha256": hashlib.sha256(archive_raw).hexdigest()}}
        self.credit["po_header"]["comments"] = ["SYNTHETIC same license as the coreutils package"]
        self.decision.update(snapshot_sha256=digest(self.metadata), credit_sha256=digest(self.credit))
        additional = {"source_id": reader.COREUTILS, "snapshot_sha256": digest(self.metadata), "unit_path": "src/test.c",
            "archive_sha256": hashlib.sha256(archive_raw).hexdigest(), "previous_header_document_sha256": hashlib.sha256(header_raw).hexdigest(),
            **old_unit, "copyright_header": notice}
        with patch.object(reader, "ROOT", self.ws.root):
            args = (reader.COREUTILS, self.candidates, self.metadata, self.credit, self.decision, "research")
            self.assertEqual(reader.gnu_rights(*args), {})
            self.assertIn(0, reader.gnu_rights(*args, additional_header=additional))
            self.assertEqual((directory / "source-headers.json").read_bytes(), header_raw)
            changed = {**additional, "copyright_header": notice + "SYNTHETIC invented grant"}
            with self.assertRaises(PipelineError): reader.gnu_rights(*args, additional_header=changed)
            additional["archive_member_sha256"] = "b" * 64
            with self.assertRaises(PipelineError): reader.gnu_rights(*args, additional_header=additional)

    def test_rights_document_cannot_select_other_file_or_source_before_read(self):
        with patch.object(reader, "read", side_effect=AssertionError("No I/O")):
            for name in ("../other.json", "rights-supplement-response.json"):
                with self.assertRaises(PipelineError):
                    reader.source_rights(reader.WGET, [], {}, {}, self.ws.root, "research", response_name=name)
