"""PO giả lập; không tải hoặc dùng nguồn thật làm fixture."""
import json
import hashlib
import io
from pathlib import Path
import sys
import tarfile
from unittest.mock import patch
from .test_pipeline import FixtureCase, ROOT, source_pair
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
import collect_gnome_po as collector
import collect_debian_guide as debian
from core9.phase01.source_po import parse_po, inspect_po
from core9.phase01.storage import PipelineError, atomic_document, checked_document, canonical

HEADER = '# Copyright SYNTHETIC\nmsgid ""\nmsgstr "Language: vi\\n"\n\n'


def source_package(extra=None):
    buffer = io.BytesIO()
    members = {"fixture/debian/copyright": b"SYNTHETIC authors; GPL-2+",
               "fixture/po/vi/using-d-i.po": (HEADER+'msgid "SYNTHETIC guide"\nmsgstr "GIẢ LẬP sổ tay"\n').encode(),
               "fixture/po/fr/other.po": b"Not selected"}
    members.update(extra or {})
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        for name, raw in members.items():
            info = tarfile.TarInfo(name); info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    raw = buffer.getvalue()
    dsc = f"Format: 3.0 (native)\nChecksums-Sha256:\n {hashlib.sha256(raw).hexdigest()} {len(raw)} {debian.ARCHIVE}\nFiles:\n ignored-size ignored {debian.ARCHIVE}\n\n-----BEGIN PGP SIGNATURE-----\nSYNTHETIC\n".encode()
    return dsc, raw


class SourcePoTests(FixtureCase):
    def test_exclusions_context_and_original_literals_no_group_assignment(self):
        po = HEADER + '''#: C/fixture.page:10
msgctxt "SYNTHETIC context"
msgid "Use <code>%s</code> safely."
msgstr "Dùng <code>%s</code> an toàn."

#, fuzzy
msgid "SYNTHETIC fuzzy"
msgstr "GIẢ LẬP fuzzy"

msgid "SYNTHETIC untranslated"
msgstr ""

msgid "SYNTHETIC one"
msgid_plural "SYNTHETIC many"
msgstr[0] "GIẢ LẬP nhiều"

#~| msgid "SYNTHETIC previous obsolete"
#~| " continuation"
#~ msgid "SYNTHETIC obsolete"
#~ msgstr "GIẢ LẬP cũ"
'''
        candidates, report, header = inspect_po(po.encode(), source_id="fixture")
        self.assertEqual(report["po_entries"], 6)
        self.assertEqual(report["excluded_source_entries"], dict(header=1, obsolete=1, fuzzy=1, plural=1, untranslated=1))
        self.assertEqual(len(candidates), 1)
        self.assertIsNone(candidates[0]["group"])
        self.assertEqual(candidates[0]["acceptance_status"], "unreviewed")
        self.assertEqual(candidates[0]["references"], ["C/fixture.page:10"])
        self.assertEqual(candidates[0]["context"], "SYNTHETIC context")
        self.assertEqual(report["official_eligible_added"], 0)
        self.assertIn("Copyright SYNTHETIC", header["comments"][0])

    def test_multiline_mechanical_exact_and_url_counts(self):
        po = HEADER + '''msgid "SYNTHETIC "
"EN"
msgstr "GIẢ LẬP VI"

msgid "SYNTHETIC EN"
msgstr "GIẢ LẬP VI"

msgid "https://example.org"
msgstr "https://example.org"

msgid "Bad \\000"
msgstr "GIẢ LẬP"

msgid "SYNTHETIC exists"
msgstr "GIẢ LẬP exists"
'''
        candidates, report, _ = inspect_po(po.encode(), source_id="fixture", references=[("SYNTHETIC exists", "GIẢ LẬP exists")])
        self.assertEqual(len(candidates), 1)
        self.assertEqual(report["removed_mechanical_exact"], dict(mechanical=1, duplicate_reference=1, duplicate_source=1, bare_url_email=1))

    def test_bad_po_and_missing_or_duplicate_header_stop(self):
        for raw in (b'\xff', b'msgid bad\n', b'"dangling"\n', b'msgid "one"\nmsgid "two"\n', (HEADER+HEADER).encode(), b'msgid "x"\nmsgstr "y"\n'):
            with self.subTest(raw=raw), self.assertRaises(PipelineError):
                inspect_po(raw, source_id="fixture")

    def test_guard_url_and_immutable_raw(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError): collector.run()
        with self.assertRaises(PipelineError): collector.fetch("https://example.org/other-source")
        path = self.ws.root / "immutable.po"
        collector.immutable_bytes(path, b"first")
        collector.immutable_bytes(path, b"first")
        with self.assertRaises(PipelineError): collector.immutable_bytes(path, b"changed")
        self.assertEqual(path.read_bytes(), b"first")

    def test_collection_with_fake_network_keeps_raw_and_pin_without_opening_actions(self):
        project = self.ws.root / "layout/9th core"
        config = project / "configs/phase01"
        config.mkdir(parents=True)
        for name in ("project.toml", "policy.json", "holdout.json", "generation.json"):
            (config/name).write_bytes((ROOT/"configs/phase01"/name).read_bytes())
        plan = json.loads((config/"holdout.json").read_bytes()); plan["supplements"] = []
        (config/"holdout.json").write_bytes(canonical(plan))
        atomic_document(project/"data/holdout/projection.json", {"records": [source_pair("exists")]})
        raw = (HEADER+'msgid "SYNTHETIC new"\nmsgstr "GIẢ LẬP mới"\n').encode()
        def fake_fetch(url):
            if "git/ref/tags" in url: return canonical({"object": {"type":"tag","sha":"b"*40}})
            if "git/tags" in url: return canonical({"object": {"type":"commit","sha":"a"*40}})
            if "contents/?ref=" in url: return canonical([{"name":"README"},{"name":"COPYING"}])
            if url.endswith("COPYING"):
                return b"Creative Commons Attribution 3.0 SYNTHETIC" if "gnome-user-docs" in url else b"LGPL SYNTHETIC"
            if url.endswith("README"): return b"SYNTHETIC source metadata"
            if url.endswith("vi.po"): return raw
            raise AssertionError(url)
        flags = (config/"project.toml").read_bytes()
        with patch.object(collector,"ROOT",project), patch.object(collector,"fetch",side_effect=fake_fetch):
            report = collector.run(execute=True)
            self.assertEqual(collector.run(execute=True), report)
            for source in ("evolution", "evolution-data-server"):
                extra = collector.run(execute=True, source=source)
                self.assertEqual(extra["target_group"], "it_communication")
                self.assertEqual(extra["official_eligible_added"], 0)
            raw = (HEADER + 'unknown "SYNTHETIC parser failure"\n').encode()
            with patch.object(collector, "SOURCE_ID", "fixture-failed-source"):
                with self.assertRaises(PipelineError): collector.run(execute=True)
                failed = project/"data/sources/fixture-failed-source"
                self.assertTrue((failed/"download-metadata.json").exists())
                self.assertEqual((failed/"original/gnome-help/vi/vi.po").read_bytes(), raw)
                self.assertFalse((failed/"collection-report.json").exists())
                with patch.object(collector,"fetch",side_effect=AssertionError("No repeat download")):
                    with self.assertRaises(PipelineError): collector.run(execute=True)
        area = project/"data/sources"/collector.SOURCE_ID
        self.assertEqual((area/"original/gnome-help/vi/vi.po").read_bytes(), (HEADER+'msgid "SYNTHETIC new"\nmsgstr "GIẢ LẬP mới"\n').encode())
        self.assertEqual(report["unreviewed_candidates"], 1)
        self.assertFalse(report["holdout_selected"])
        self.assertEqual((config/"project.toml").read_bytes(), flags)
        self.assertFalse((project/"data/holdout/lock.json").exists())
        dsc, archive = source_package()
        with patch.object(debian,"ROOT",project), patch.object(debian,"fetch",side_effect=lambda u:dsc if u.endswith('.dsc') else archive):
            result = debian.run(execute=True)
        self.assertEqual(result["unreviewed_candidates"], 1)
        self.assertEqual(result["official_eligible_added"], 0)
        self.assertEqual((config/"project.toml").read_bytes(), flags)

    def test_debian_archive_checksum_and_scope(self):
        dsc, archive = source_package()
        selected = debian.unpack_selected(dsc, archive)
        self.assertEqual(set(selected), {"debian/copyright", "po/vi/using-d-i.po"})
        with self.assertRaises(PipelineError): debian.unpack_selected(dsc, archive+b'changed')
        dsc, archive = source_package({"../po/vi/escape.po": b"SYNTHETIC"})
        with self.assertRaises(PipelineError): debian.unpack_selected(dsc, archive)

    def test_debian_guard_before_io(self):
        with patch.object(Path,"read_text",side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError): debian.run()
        with self.assertRaises(PipelineError): debian.fetch("https://example.org/not-approved")
