"""Nguồn/duyệt/quyền giả lập; không đọc cặp thật hoặc gọi model."""
from copy import deepcopy
import unicodedata
from pathlib import Path
import sys
import json
import hashlib
import io
import tarfile
from unittest.mock import patch
from .test_pipeline import FixtureCase, source_pair, ROOT
from core9.phase01.accepted_source import clean_accepted_records
from core9.phase01.public_source import project_reviewed_public
from core9.phase01.storage import PipelineError, digest, atomic_document
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
import process_public_review as reader


class PublicSourceTests(FixtureCase):
    def reference_scope_fixture(self):
        self.extra_scope_ref = "data/sources/review-20261130-v4/inputs.json"
        self.scope_pins = {"metadata_sha256": "a" * 64, "credit_sha256": "b" * 64, "candidate_bytes_sha256": "c" * 64}
        scope = {"candidate_sources": {"synthetic-later-source": self.scope_pins}}
        atomic_document(self.ws.root / self.extra_scope_ref, scope)
        atomic_document((self.ws.root / self.extra_scope_ref).with_name("batches.json"), {"inputs_sha256": digest(scope)})
        return scope

    def test_reference_later_scope_is_explicit_pinned_and_does_not_change_old_inputs(self):
        self.reference_scope_fixture(); inputs = {"candidate_sources": {}}
        before = deepcopy(inputs)
        with patch.object(reader, "ROOT", self.ws.root):
            expected, pins = reader.reference_metadata(inputs, [self.extra_scope_ref])
        self.assertEqual(expected["synthetic-later-source"], self.scope_pins)
        self.assertIn(self.extra_scope_ref, pins)
        self.assertEqual(inputs, before)

    def test_reference_scope_cannot_repin_known_source_or_use_a_changed_plan(self):
        scope = self.reference_scope_fixture()
        with patch.object(reader, "ROOT", self.ws.root):
            changed = {**self.scope_pins, "metadata_sha256": "f" * 64}
            with self.assertRaises(PipelineError):
                reader.reference_metadata({"candidate_sources": {"synthetic-later-source": changed}}, [self.extra_scope_ref])
            atomic_document((self.ws.root / self.extra_scope_ref).with_name("batches.json"), {"inputs_sha256": "f" * 64})
            with self.assertRaises(PipelineError): reader.reference_metadata({"candidate_sources": {}}, [self.extra_scope_ref])

    def test_reference_scope_outside_whitelist_stops_before_io(self):
        with patch.object(reader, "read", side_effect=AssertionError("No I/O")):
            for ref in ("../inputs.json", "data/sources/unknown/inputs.json", "data/holdout/lock.json"):
                with self.assertRaises(PipelineError): reader.reference_metadata({"candidate_sources": {}}, [ref])

    def application_fixture(self):
        from collect_rights_headers import application_unit_proofs
        original = self.ws.root / "data/sources" / reader.EDS
        original.mkdir(parents=True)
        base = self.ws.root / "data/sources/review-20261130-v3/rights"
        base.mkdir(parents=True)
        self.app_candidates = [{"source_id": reader.EDS, "en": "SYNTHETIC app " + str(i), "vi": "SYNTHETIC VI " + str(i),
            "group": None, "acceptance_status": "unreviewed", "context": "SYNTHETIC context", "entry_ordinal": i,
            "po_line": 10 + i, "references": ["../test.c:3"], "comments": []} for i in range(3)]
        candidate_raw = b"".join(json.dumps(r).encode() + b"\n" for r in self.app_candidates)
        (original / "candidates.jsonl").write_bytes(candidate_raw)
        (original / "original").mkdir()
        license_raw = b"SYNTHETIC original license"
        (original / "original/COPYING").write_bytes(license_raw)
        self.app_meta = {"source_id": reader.EDS, "commit": "a" * 40,
            "files": {"COPYING": {"bytes": len(license_raw), "sha256": hashlib.sha256(license_raw).hexdigest()}}}
        self.app_credit = {"license": license_raw.decode(), "po_header": {"comments": ["SYNTHETIC named translator"]}}
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            raw = b'/* SYNTHETIC GNU Lesser General Public License */\nconst char *a="SYNTHETIC app 0";\nconst char *b="SYNTHETIC app 1";'
            info = tarfile.TarInfo("evolution-data-server-" + "a" * 40 + "/src/test.c")
            info.size = len(raw); archive.addfile(info, io.BytesIO(raw))
        self.app_archive = buffer.getvalue()
        proof = application_unit_proofs(self.app_candidates, self.app_archive, source_id=reader.EDS, commit="a" * 40)
        proof.update(candidate_bytes_sha256=hashlib.sha256(candidate_raw).hexdigest(), snapshot_sha256=digest(self.app_meta))
        self.app_proof_ref = "data/sources/review-20261130-v3/rights/" + reader.EDS + "/unit-proofs.json"
        atomic_document(self.ws.root / self.app_proof_ref, proof)
        archive_dir = (self.ws.root / self.app_proof_ref).parent
        (archive_dir / "source-snapshot.tar.gz").write_bytes(self.app_archive)
        atomic_document(archive_dir / "download.json", {"source_id": reader.EDS, "commit": "a" * 40,
            "url": "https://codeload.github.com/GNOME/evolution-data-server/tar.gz/" + "a" * 40,
            "bytes": len(self.app_archive), "sha256": hashlib.sha256(self.app_archive).hexdigest()})
        policy_raw = b"SYNTHETIC translation license policy"
        (base / "synthetic-policy.page").write_bytes(policy_raw)
        policy = {"document_ref": "data/sources/review-20261130-v3/rights/synthetic-policy.page",
                  "bytes": len(policy_raw), "sha256": hashlib.sha256(policy_raw).hexdigest()}
        atomic_document(base / "policy.json", policy)
        self.app_request = {"source_id": reader.EDS, "snapshot_sha256": digest(self.app_meta), "credit_sha256": digest(self.app_credit),
            "purpose": "research", "unit_proofs_ref": self.app_proof_ref, "unit_proofs_sha256": digest(proof),
            "policy_ref": "data/sources/review-20261130-v3/rights/policy.json", "policy_sha256": digest(policy), "candidate_scope_indices": [0, 1]}
        atomic_document(base / "eds-additional-rights-request.json", self.app_request)
        self.app_decision = {k: self.app_request[k] for k in ("source_id", "snapshot_sha256", "credit_sha256", "purpose", "unit_proofs_sha256", "policy_sha256")}
        self.app_decision.update(unit_rights_status="supported_for_stated_scope_per_unit",
            evidence_refs=["SYNTHETIC advisory data/sources/" + reader.EDS + "/original/source-headers.json"])
        self.app_base = base

    def app_rights(self):
        return reader.application_rights(self.app_candidates, self.app_meta, self.app_credit, self.app_decision, self.app_base, "research")

    def test_application_rights_use_request_binding_not_advisory_response_paths(self):
        self.application_fixture()
        with patch.object(reader, "ROOT", self.ws.root):
            rights, basis = self.app_rights()
        self.assertEqual(set(rights), {0, 1})
        self.assertNotIn(2, rights)  # Ngoài exact-parent scope vẫn pending.
        self.assertIn("SYNTHETIC named translator", rights[0]["credit"])
        self.assertIn("src/test.c", rights[0]["credit"])
        self.assertFalse(basis["evidence_resolution"]["unused_advisory_reference_mismatch"]["used_for_binding"])
        self.assertIn("SYNTHETIC translation license policy", rights[0]["rights_evidence"])

    def test_application_changed_archive_or_missing_policy_is_local_error(self):
        self.application_fixture()
        archive_path = (self.ws.root / self.app_proof_ref).with_name("source-snapshot.tar.gz")
        with patch.object(reader, "ROOT", self.ws.root):
            archive_path.write_bytes(b"SYNTHETIC altered bytes")
            with self.assertRaises(PipelineError): self.app_rights()
            archive_path.write_bytes(self.app_archive)
            (self.app_base / "synthetic-policy.page").unlink()
            with self.assertRaises(FileNotFoundError): self.app_rights()

    def test_application_scope_cannot_expand_and_wrong_policy_pin_stops(self):
        self.application_fixture()
        with patch.object(reader, "ROOT", self.ws.root):
            self.app_request["candidate_scope_indices"].append(2)
            atomic_document(self.app_base / "eds-additional-rights-request.json", self.app_request)
            with self.assertRaises(PipelineError): self.app_rights()
            self.app_request["candidate_scope_indices"].pop()
            atomic_document(self.app_base / "eds-additional-rights-request.json", self.app_request)
            self.app_decision["policy_sha256"] = "f" * 64
            with self.assertRaises(PipelineError): self.app_rights()

    def boot(self):
        self.binding = {"source_id": "synthetic-public", "project_ref": "synthetic-core9",
            "snapshot_sha256": "a" * 64, "review_sha256": "b" * 64, "rights_sha256": "c" * 64}
        self.candidates = [{"source_id": "synthetic-public", "en": f"SYNTHETIC EN {i}",
            "vi": f"GIẢ LẬP VI {i}", "group": None, "acceptance_status": "unreviewed",
            "context": "SYNTHETIC context", "entry_ordinal": i + 1, "po_line": 10 + i,
            "references": [f"C/synthetic.page:{10+i}"], "comments": ["SYNTHETIC source notice"]} for i in range(3)]
        self.decisions = [{"index": i, "decision": "accept", "group": "it_technical",
            "reason": "SYNTHETIC independently read pair"} for i in range(3)]
        self.rights = {i: {"permitted_uses": ["research", "validation", "test"],
            "development_use": False, "rights_evidence": "SYNTHETIC explicit unit grant/snapshot",
            "credit": "SYNTHETIC named author and translator/locator"} for i in range(3)}

    def batch(self):
        request = {"source_id": "synthetic-public", "start_index": 0, "end_index": 3,
                   "candidates": [{"index": i, **r} for i, r in enumerate(self.candidates)]}
        response = {"source_id": "synthetic-public", "start_index": 0, "end_index": 3,
                    "decisions": deepcopy(self.decisions)}
        return {**request, "content_sha256": digest(request)}, response

    def project(self, *, batches=None, references=()):
        return project_reviewed_public(self.candidates, [self.batch()] if batches is None else batches,
            self.rights, self.binding, purpose="research", references=list(references))

    def test_real_type_local_provenance_context_credit_and_no_source_mutation(self):
        self.boot(); before = deepcopy((self.candidates, self.rights, self.decisions))
        projection, report = self.project()
        self.assertEqual(report["reviewed"], 3)
        self.assertEqual(report["accepted"], 3)
        self.assertEqual(report["eligible"], 3)
        row = projection["records"][0]["pair"]
        self.assertEqual((row["data_type"], row["source"]["project_ref"], row["context"]),
                         ("real", "synthetic-core9", "SYNTHETIC context"))
        self.assertEqual(projection["evidence"][row["source"]["attribution_ref"]], self.rights[0]["credit"])
        self.assertEqual(len(projection["evidence"]), 4)  # Một grant chung, ba credit riêng.
        self.assertEqual((self.candidates, self.rights, self.decisions), before)

    def test_quality_pending_missing_review_and_rights_pending_are_not_rejected(self):
        self.boot(); self.rights.pop(0)
        self.decisions[1].update(decision="pending", group=None)
        self.decisions[2].update(decision="reject", group=None)
        projection, report = self.project()
        self.assertEqual(report["reviewed"], 2)
        self.assertEqual(report["quality_accepted"], 1)
        self.assertEqual(report["quality_rejected"], 1)
        self.assertEqual(report["unprocessed"], 1)
        self.assertEqual(report["rights_pending"], 1)
        self.assertEqual((report["accepted"], report["eligible"]), (0, 0))
        self.assertEqual(projection["records"], [])
        _, missing = self.project(batches=[])
        self.assertEqual((missing["reviewed"], missing["unprocessed"]), (0, 3))

    def test_nfc_preserves_code_and_source_and_exact_uses_both_sides(self):
        self.boot()
        self.candidates[0].update(en="SYNTHETIC use `e\u0301`.", vi="GIẢ LẬP Du\u0300ng `e\u0301`.")
        self.candidates[1].update(en="SYNTHETIC existing", vi="GIẢ LẬP existing")
        self.candidates[2].update(en="SYNTHETIC existing", vi="GIẢ LẬP different")
        reference = source_pair("prior", group="it_technical")
        reference["pair"].update(en=self.candidates[1]["en"], vi=self.candidates[1]["vi"])
        original = deepcopy(self.candidates)
        projection, report = self.project(references=[reference])
        self.assertEqual(self.candidates, original)
        self.assertEqual(report["normalized_pairs"], 1)
        self.assertEqual(report["mechanical_exact"]["after"]["removed"]["duplicate_reference"], 1)
        self.assertEqual(report["accepted"], 2)
        self.assertEqual(projection["records"][0]["pair"]["vi"], "GIẢ LẬP Dùng `e\u0301`.")
        # Accepted8th/default vẫn bất biến, không được sửa text bằng mode mới.
        unstable = source_pair("unstable", group="it_technical")
        unstable["pair"]["vi"] = unicodedata.normalize("NFD", "GIẢ LẬP Việt")
        with self.assertRaises(PipelineError): clean_accepted_records([unstable], [], groups=("it_technical",))

    def test_mechanical_and_duplicate_between_new_sources_are_counted_once(self):
        self.boot(); self.candidates[0]["vi"] = "GIẢ LẬP \ufffd"
        self.candidates[2].update(en=self.candidates[1]["en"], vi=self.candidates[1]["vi"])
        first, report = self.project()
        self.assertEqual(report["mechanical_exact"]["after"]["removed"],
                         dict(mechanical=1, duplicate_reference=0, duplicate_import=1, bare_url_email=0))
        self.assertEqual(report["accepted"], 1)
        second, repeated = self.project(references=first["records"])
        self.assertEqual(second["records"], [])
        self.assertEqual(repeated["mechanical_exact"]["after"]["removed"]["duplicate_reference"], 2)

    def test_changed_locator_source_or_overlapping_batches_stop(self):
        self.boot(); batch = self.batch(); self.candidates[0]["po_line"] += 1
        with self.assertRaises(PipelineError): self.project(batches=[batch])
        self.boot(); batch = self.batch()
        with self.assertRaises(PipelineError): self.project(batches=[batch, batch])
        self.boot(); self.binding["source_id"] = "other-source"
        with self.assertRaises(PipelineError): self.project()

    def test_rights_errors_are_local_errors_and_development_is_not_test_eligible(self):
        for change in ({"credit": ""}, {"rights_evidence": ""}, {"development_use": None},
                       {"permitted_uses": ["research", "train"]}, {"permitted_uses": [{}]}):
            self.boot(); self.rights[0].update(change)
            with self.subTest(change=change), self.assertRaises(PipelineError): self.project()
        self.boot()
        for rights in self.rights.values():
            rights.update(permitted_uses=["research", "test"], development_use=True)
        _, report = self.project()
        self.assertEqual((report["accepted"], report["eligible"]), (3, 0))
        self.rights[0]["permitted_uses"] = ["research", "validation"]
        _, report = self.project()
        self.assertEqual(report["eligible"], 1)  # Development vẫn có thể dùng validation.

    def test_reader_permission_source_and_output_scope_guards_precede_data_io(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("No data I/O")):
            with self.assertRaises(PipelineError): reader.run(reader.GNOME, reader.AREA + "/processed/fixture")
            with self.assertRaises(PipelineError): reader.run("other", reader.AREA + "/processed/fixture", execute=True)
            with self.assertRaises(ValueError): reader.run(reader.GNOME, "../8th core/output", execute=True)

    def synthetic_rights_files(self):
        self.boot()
        self.rights_base = self.ws.root / "rights-fixture"
        self.rights_base.mkdir()
        self.header = {"source_id": reader.GNOME, "commit": "synthetic-commit", "page": "C/synthetic.page",
            "url": "https://raw.githubusercontent.com/GNOME/gnome-user-docs/synthetic-commit/gnome-help/C/synthetic.page",
            "status": "header_available", "metadata_xml": ['<credit type="author"><name>SYNTHETIC AUTHOR</name></credit>', '<include href="legal.xml"/>']}
        self.title = {"source_id": reader.GNOME, "commit": "synthetic-commit", "page": "C/synthetic.page",
            "url": self.header["url"], "header_document_sha256": digest(self.header), "work_title": "SYNTHETIC WORK"}
        self.write("rights-fixture/rights-final-response.json", {"sources": [{"source_id": reader.GNOME}]})
        self.write("rights-fixture/gnome-use-scope-response.json", {"source_id": reader.GNOME, "unit_rights_status": "supported_for_stated_scope_per_unit"})
        for kind in ("by", "by-sa"):
            atomic_document(self.rights_base / f"rights/gnome/cc-{kind}-3.0.json", {"license_text": "SYNTHETIC GRANT"})
        atomic_document(self.rights_base / "rights/gnome/synthetic.json", self.header)
        atomic_document(self.rights_base / "rights/gnome-titles/synthetic.json", self.title)

    def mapped_rights(self):
        return reader.source_rights(reader.GNOME, self.candidates, {"commit": "synthetic-commit"},
            {"po_header": {"comments": ["SYNTHETIC TRANSLATOR"]}}, self.rights_base, "research")

    def test_unit_rights_requires_exact_header_credit_and_license(self):
        self.synthetic_rights_files()
        rights, _ = self.mapped_rights()
        self.assertEqual(len(rights), 3)
        self.assertIn("SYNTHETIC AUTHOR", rights[0]["credit"])
        self.assertIn("SYNTHETIC WORK", rights[0]["credit"])
        self.header["metadata_xml"] = ['<include href="legal.xml"/>']
        atomic_document(self.rights_base / "rights/gnome/synthetic.json", self.header)
        rights, _ = self.mapped_rights()
        self.assertEqual(rights, {})  # Thiếu credit là pending, không cấp quyền từ package.

    def test_missing_title_io_and_changed_binding_stop_instead_of_rejecting_pairs(self):
        self.synthetic_rights_files()
        with patch.object(reader, "read", wraps=reader.read) as wrapped:
            # Fixture riêng có title hỏng binding, không thay text hoặc cứu cặp.
            self.title["header_document_sha256"] = "f" * 64
            atomic_document(self.rights_base / "rights/gnome-titles/synthetic.json", self.title)
            with self.assertRaises(PipelineError): self.mapped_rights()
            self.assertGreater(wrapped.call_count, 0)
        with patch.object(reader, "read", side_effect=FileNotFoundError("SYNTHETIC local metadata missing")):
            with self.assertRaises(FileNotFoundError): self.mapped_rights()

    def test_existing_source_retains_full_parent_credit_without_counting_twice(self):
        header = "SYNTHETIC original translator header"
        expanded = {"COPYING": "SYNTHETIC license", "README.upstream.md": "SYNTHETIC attribution",
                    "copyright_header": header, "download_metadata": {"synthetic": True}, "supplement_bindings": {"synthetic": True}}
        base = {"source_project": "synthetic-source", "source_checkpoint_sha256": "a" * 64,
                "records": [source_pair("existing")], "evidence": {"credit": json.dumps(expanded)}}
        extra = {**deepcopy(base), "evidence": {"credit": header}}
        before = deepcopy((base, extra))
        merged = reader.merge_local_accepted(base, extra)
        self.assertEqual(len(merged["records"]), 1)
        self.assertEqual(merged["evidence"], base["evidence"])
        self.assertEqual((base, extra), before)
        extra["evidence"]["credit"] = "SYNTHETIC different header"
        with self.assertRaises(PipelineError): reader.merge_local_accepted(base, extra)

    def test_duplicate_source_cannot_change_pair_or_use_parent_credit_for_new_rows(self):
        header = "SYNTHETIC original header"
        expanded = {"COPYING": "SYNTHETIC", "README.upstream.md": "SYNTHETIC", "copyright_header": header,
                    "download_metadata": {}, "supplement_bindings": {}}
        base = {"source_project": "synthetic-source", "source_checkpoint_sha256": "a" * 64,
                "records": [source_pair("existing")], "evidence": {"credit": json.dumps(expanded)}}
        extra = {**deepcopy(base), "evidence": {"credit": header}}
        extra["records"][0]["pair"]["context"] = "SYNTHETIC changed context"
        with self.assertRaises(PipelineError): reader.merge_local_accepted(base, extra)
        extra["records"] = [source_pair("new")]
        with self.assertRaises(PipelineError): reader.merge_local_accepted(base, extra)

    def reference_fixture(self):
        row = source_pair("SYNTHETIC public prior", group="it_communication")
        row["pair"]["source"].update(project_ref=str(self.ws.root), source_ref=reader.GNOME)
        self.reference_doc = {"schema_version": 1, "source_project": str(self.ws.root),
            "source_checkpoint_sha256": "a" * 64, "records": [row], "evidence": {"rights": "SYNTHETIC grant", "credit": "SYNTHETIC credit"}}
        self.reference_binding = {"source_id": reader.GNOME, "project_ref": str(self.ws.root), "snapshot_sha256": "a" * 64,
            "review_sha256": "b" * 64, "rights_sha256": "c" * 64}
        self.reference_ref = reader.AREA + "/processed/synthetic-prior/clean.json"
        atomic_document(self.ws.root / self.reference_ref, self.reference_doc)
        atomic_document((self.ws.root / self.reference_ref).with_name("audit.json"),
            {"binding": self.reference_binding, "clean_sha256": digest(self.reference_doc)})

    def test_new_source_reference_is_explicit_bound_and_cannot_be_self_or_unknown(self):
        self.reference_fixture()
        allowed = {reader.GNOME: {"metadata_sha256": "a" * 64}}
        with patch.object(reader, "ROOT", self.ws.root):
            rows, pins = reader.public_reference(self.reference_ref, source=reader.DEBIAN, expected_metadata=allowed)
            self.assertEqual(rows, self.reference_doc["records"])
            self.assertEqual(pins["clean_sha256"], digest(self.reference_doc))
            with self.assertRaises(PipelineError): reader.public_reference(self.reference_ref, source=reader.GNOME, expected_metadata=allowed)
            with self.assertRaises(PipelineError): reader.public_reference(self.reference_ref, source=reader.DEBIAN, expected_metadata={})

    def test_reference_checksum_project_or_pair_provenance_error_is_not_a_rejection(self):
        self.reference_fixture()
        allowed = {reader.GNOME: {"metadata_sha256": "a" * 64}}
        with patch.object(reader, "ROOT", self.ws.root):
            bad = deepcopy(self.reference_doc); bad["records"][0]["pair"]["vi"] = "SYNTHETIC changed"
            atomic_document(self.ws.root / self.reference_ref, bad)
            with self.assertRaises(PipelineError): reader.public_reference(self.reference_ref, source=reader.DEBIAN, expected_metadata=allowed)
            self.reference_doc["records"][0]["pair"]["source"]["project_ref"] = "other-project"
            atomic_document(self.ws.root / self.reference_ref, self.reference_doc)
            atomic_document((self.ws.root / self.reference_ref).with_name("audit.json"),
                {"binding": self.reference_binding, "clean_sha256": digest(self.reference_doc)})
            with self.assertRaises(PipelineError): reader.public_reference(self.reference_ref, source=reader.DEBIAN, expected_metadata=allowed)

    def test_inherit_valid_reviews_without_reassigning_or_repinning(self):
        self.boot(); request, response = self.batch()
        req_ref, resp_ref = reader.AREA + "/requests/synthetic.json", reader.AREA + "/decisions/synthetic.json"
        self.write(req_ref, request); self.write(resp_ref, response)
        target = {"source_id": "synthetic-public", "start_index": 0, "end_index": 3,
            "request_ref": req_ref, "response_ref": resp_ref, "request_sha256": request["content_sha256"],
            "response_bytes_sha256": hashlib.sha256((self.ws.root / resp_ref).read_bytes()).hexdigest()}
        inputs = {"inherited_reviews": [target], "excluded_targets": []}
        with patch.object(reader, "ROOT", self.ws.root):
            batches, pins = reader.inherited_reviews(inputs, "synthetic-public", 3)
            self.assertEqual(batches, [(request, response)])
            self.assertIn(resp_ref, pins)
            self.write(resp_ref, {**response, "start_index": 1})
            with self.assertRaises(PipelineError): reader.inherited_reviews(inputs, "synthetic-public", 3)

    def test_excluded_range_cannot_be_inherited_retried_or_rebatched(self):
        from check_source_review import check_review_range
        inputs = {"excluded_targets": [{"source_id": "synthetic", "start_index": 900, "end_index": 1000}]}
        for start, end in ((900, 1000), (900, 925), (925, 1000), (899, 901), (999, 1001)):
            with self.subTest(start=start, end=end), self.assertRaises(PipelineError):
                check_review_range(inputs, "synthetic", start, end)
        check_review_range(inputs, "synthetic", 800, 900)
        check_review_range(inputs, "synthetic", 1000, 1025)
