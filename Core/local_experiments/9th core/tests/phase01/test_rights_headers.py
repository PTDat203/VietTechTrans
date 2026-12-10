"""Header giả lập; không network hoặc đọc dữ liệu thật."""
from pathlib import Path
import io
import sys
import tarfile
from unittest.mock import patch
from .test_pipeline import FixtureCase, ROOT
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
import collect_rights_headers as rights
from core9.phase01.storage import PipelineError


class RightsHeaderTests(FixtureCase):
    def application_archive(self, members):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:gz") as archive:
            for path, raw in members.items():
                info = tarfile.TarInfo("evolution-" + "a" * 40 + "/" + path)
                info.size = len(raw); archive.addfile(info, io.BytesIO(raw))
        return output.getvalue()

    def test_application_exact_parent_mapping_preserves_all_leading_notices_only(self):
        raw = b'/* SYNTHETIC title */\n/* SYNTHETIC GPL grant */\nconst char *x="SYNTHETIC message";'
        rows = [{"en": "SYNTHETIC message", "references": ["../mail/test.c:9"]}]
        proof = rights.application_unit_proofs(rows, self.application_archive({"src/mail/test.c": raw}), source_id="evolution-3-46-4-vi-s01", commit="a" * 40)
        self.assertEqual(proof["candidate_unit_proofs"]["0"]["status"], "exact_parent_unit_found")
        self.assertIn("SYNTHETIC GPL grant", proof["units"]["src/mail/test.c"]["copyright_header"])
        self.assertNotIn("const char", str(proof))
        self.assertEqual(proof["eligible_added"], 0)

    def test_application_ambiguous_or_changed_en_is_pending_not_quality_rejection(self):
        raw = b'/* SYNTHETIC grant */\n"SYNTHETIC message"'
        rows = [{"en": "SYNTHETIC message", "references": ["../test.c:9"]},
                {"en": "SYNTHETIC different", "references": ["../test.c:10"]}]
        proof = rights.application_unit_proofs(rows, self.application_archive({"test.c": raw, "src/test.c": raw}), source_id="evolution-3-46-4-vi-s01", commit="a" * 40)
        self.assertTrue(all(p["status"] == "pending_parent_mapping" for p in proof["candidate_unit_proofs"].values()))
        self.assertEqual(proof["quality_reviewed"], 0)

    def test_application_unsafe_locator_or_wrong_snapshot_stops(self):
        rows = [{"en": "SYNTHETIC message", "references": ["../../outside.c:9"]}]
        for commit in ("a" * 40, "wrong"):
            with self.assertRaises(PipelineError):
                rights.application_unit_proofs(rows, b"not opened", source_id="evolution-3-46-4-vi-s01", commit=commit)

    def test_metadata_only_keeps_credit_license_and_excludes_body_description(self):
        header = rights.extract_header(b'<page><info><credit type="author"><name>SYNTHETIC AUTHOR</name></credit><revision date="2000-01-01"/><include href="legal.xml"/><desc>SYNTHETIC description</desc></info><p>SYNTHETIC BODY</p></page>')
        self.assertEqual(len(header["metadata_xml"]), 3)
        self.assertIn("SYNTHETIC AUTHOR", str(header))
        self.assertNotIn("SYNTHETIC BODY", str(header))
        self.assertNotIn("SYNTHETIC description", str(header))

    def test_scope_rejects_other_host_commit_or_non_metadata_path_before_network(self):
        with patch.object(rights.urllib.request, "urlopen", side_effect=AssertionError("No network")):
            for path in ("../secret.page", "C/../secret.page", "C/po/vi.po", "C/file.c", "/C/file.page", "C/file.page?x"):
                with self.subTest(path=path), self.assertRaises(PipelineError): rights.page_url(path)
            for url in ("https://example.org/C/file.page", rights.BASE.replace(rights.COMMIT, "wrong") + "C/file.page"):
                with self.subTest(url=url), self.assertRaises(PipelineError): rights.fetch(url)

    def test_namespace_on_page_is_preserved_without_keeping_body(self):
        raw = b'<page xmlns="urn:synthetic" xmlns:its="urn:synthetic-its"><info><credit type="author"><name its:translate="no">SYNTHETIC NAME</name></credit><desc its:translate="no">SYNTHETIC DESC</desc></info><p>SYNTHETIC BODY</p></page>'
        header = rights.extract_header(raw)
        self.assertEqual(len(header["metadata_xml"]), 1)
        self.assertIn("SYNTHETIC NAME", str(header))
        self.assertNotIn("SYNTHETIC DESC", str(header))
        self.assertNotIn("SYNTHETIC BODY", str(header))

    def test_work_title_for_credit_excludes_following_text(self):
        value = rights.extract_title(b'<page xmlns="urn:synthetic"><info></info><title>SYNTHETIC <app>APP</app> title</title><p>SYNTHETIC BODY</p></page>')
        self.assertEqual(value["work_title"], "SYNTHETIC APP title")
        self.assertEqual(value["title_xml"], "<title>SYNTHETIC <app>APP</app> title</title>")
        self.assertNotIn("SYNTHETIC BODY", str(value))
        with self.assertRaises(PipelineError): rights.extract_title(b"<page><info></info><p>No title</p></page>")

    def test_metadata_comment_before_title_is_not_body_or_another_title(self):
        value = rights.extract_title(b'<page><info></info>\n<!-- SYNTHETIC metadata comment -->\n<title>SYNTHETIC WORK</title><section><title>SYNTHETIC SECTION</title></section></page>')
        self.assertEqual(value["work_title"], "SYNTHETIC WORK")
        self.assertNotIn("SYNTHETIC SECTION", str(value))

    def test_missing_or_malformed_metadata_does_not_claim_rights(self):
        for raw in (b"<page>BODY</page>", b"<info>truncated", b"<info><credit></info>"):
            with self.subTest(raw=raw), self.assertRaises(PipelineError): rights.extract_header(raw)

    def test_permission_guard_precedes_io(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError): rights.run()
