"""Chỉ fixture viết tay cho nhập accepted nhiều group và credit; không corpus thật."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
from . import test_accepted_source as source_fixture
from .test_pipeline import FixtureCase, ROOT, groups, source_pair
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
from import_remaining_accepted import selected_attribution, po_credit_header, run
from core9.phase01.accepted_source import project_accepted, clean_accepted_records
from core9.phase01.holdout import choose_holdout, holdout_payload
from core9.phase01.holdout_reader import _merge_supplement
from core9.phase01.storage import PipelineError, canonical, digest


class RemainingAcceptedTests(FixtureCase):
    def fixture(self, by_pair=False):
        f = source_fixture.AcceptedSourceTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        f.payload["accepted"][f.validation_id]["coverage_stratum"] = "it_communication"
        f.payload["accepted"][f.test_id]["coverage_stratum"] = "it_technical"
        if by_pair:
            f.scope["sources"]["fixture-source"]["credit"] = {"by_pair": {
                f.validation_id: "SYNTHETIC owner EN+VI, sentence IDs, CC-BY",
                f.test_id: "SYNTHETIC second owner EN+VI, IDs, CC-BY"}}
        f.persist()
        checkpoint = json.loads(f.checkpoint_ref.read_bytes())
        projected = project_accepted(checkpoint, f.scope, f.documents, source_project=f.project,
            checkpoint_sha256=f.pin, purpose="research", source_ids=["fixture-source"],
            groups=["it_communication", "it_technical"])
        license_text = "SYNTHETIC LICENSE retained in full"
        sha = hashlib.sha256(license_text.encode()).hexdigest()
        credit = {"source_id": "fixture-source", "documents": {"LICENSE": {"sha256": sha, "text": license_text}},
            "copyright_header": "Copyright SYNTHETIC contributors", "notice": "SYNTHETIC format change notice",
            "upstream_metadata": {"files": {"LICENSE": {"sha256": sha}}}}
        ref = "core9-source-credit:fixture-source"
        clean = deepcopy(projected)
        clean["evidence"][ref] = canonical(credit).decode()
        for row in clean["records"]:
            if row["pair"]["source"]["attribution_ref"] is None:
                row["pair"]["source"]["attribution_ref"] = ref
        base = {**projected, "records": [], "evidence": {}}
        entry = {"source_id": "fixture-source", "groups": ["it_communication", "it_technical"]}
        return f, checkpoint, base, clean, credit, entry

    def test_merge_and_lock_preserve_two_groups_context_development_full_credit(self):
        f, checkpoint, base, clean, credit, entry = self.fixture()
        merged = _merge_supplement(base, clean, f.scope, credit, checkpoint=checkpoint,
                                   documents=f.documents, purpose="research", entry=entry)
        lock = holdout_payload(choose_holdout({**merged, "content_sha256": digest(merged)},
            {"validation": groups(0, 1, 0), "test": groups(0, 0, 1)}, seed=17, purpose="research"))
        self.assertEqual(lock["validation"][0]["group"], "it_communication")
        self.assertEqual(lock["test"][0]["group"], "it_technical")
        self.assertTrue(lock["validation"][0]["development_use"])
        self.assertEqual(lock["validation"][0]["context"], "Ngữ cảnh GIẢ LẬP cần giữ.")
        evidence = json.loads(lock["evidence"][lock["test"][0]["source"]["attribution_ref"]])
        self.assertEqual(evidence["documents"], credit["documents"])
        self.assertEqual(evidence["supplement_bindings"], entry)

    def test_pair_credit_retains_owners_ids_and_full_source_notice(self):
        f, checkpoint, base, clean, credit, entry = self.fixture(by_pair=True)
        merged = _merge_supplement(base, clean, f.scope, credit, checkpoint=checkpoint,
                                   documents=f.documents, purpose="research", entry=entry)
        for row in merged["records"]:
            evidence = json.loads(merged["evidence"][row["pair"]["source"]["attribution_ref"]])
            self.assertIn("owner", evidence["attribution"])
            self.assertEqual(evidence["source_credit"]["documents"], credit["documents"])

    def test_wrong_credit_hash_rights_group_and_duplicate_stop(self):
        f, checkpoint, base, clean, credit, entry = self.fixture()
        for kind in ("hash", "metadata", "group", "rights", "duplicate"):
            c, document, scope = deepcopy(clean), deepcopy(credit), deepcopy(f.scope)
            if kind == "hash": document["documents"]["LICENSE"]["text"] += "tamper"
            elif kind == "metadata": document["upstream_metadata"]["files"]["LICENSE"]["sha256"] = "0" * 64
            elif kind == "group": c["records"][0]["pair"]["group"] = "general"
            elif kind == "rights": scope["sources"]["fixture-source"]["rights_sha256"] = "0" * 64
            else: c["records"].append(deepcopy(c["records"][0]))
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                _merge_supplement(base, c, scope, document, checkpoint=checkpoint,
                                  documents=f.documents, purpose="research", entry=entry)

    def test_cleaning_reuses_rules_and_counts_across_groups_without_relabel(self):
        first = source_pair("first", group="it_communication")
        second = source_pair("second", group="it_technical")
        duplicate = deepcopy(first); duplicate["pair"]["group"] = "it_technical"
        bare = source_pair("bare", group="it_technical")
        bare["pair"].update(en="https://example.org", vi="https://example.org")
        kept, audit = clean_accepted_records([first, second, duplicate, bare], [], groups=["it_communication", "it_technical"])
        self.assertEqual([r["pair"]["group"] for r in kept], ["it_communication", "it_technical"])
        self.assertEqual(audit["after"]["kept"], 2)
        self.assertEqual(audit["after"]["removed"]["duplicate_import"], 1)
        self.assertEqual(audit["after"]["removed"]["bare_url_email"], 1)

    def test_attribution_parses_only_selected_ordinals_and_binds_actual_pair_and_hash(self):
        row = {"en": "SYNTHETIC EN", "vi": "GIẢ LẬP VI", "attribution": "CC-BY 2.0 (France), https://tatoeba.org/SYNTHETIC IDs+owners", "upstream_line": 20}
        path = self.ws.root / "source-for-credit.jsonl"
        raw = b"not parsed JSON\n" + canonical(row) + b"\nnot parsed either\n"
        path.write_bytes(raw)
        selected = {"pair": {"ordinal": 1, "en": row["en"], "vi": row["vi"]}}
        result = selected_attribution(path, selected, hashlib.sha256(raw).hexdigest())
        self.assertEqual(json.loads(result["pair"])["upstream_line"], 20)
        for bad in ("0" * 64,):
            with self.assertRaises(PipelineError): selected_attribution(path, selected, bad)
        selected["pair"]["en"] = "Different SYNTHETIC EN"
        with self.assertRaises(PipelineError): selected_attribution(path, selected, hashlib.sha256(raw).hexdigest())

    def test_header_hash_and_execute_guard(self):
        path = self.ws.root / "fixture.po"
        raw = b'# Copyright Mozilla SYNTHETIC\nmsgid ""\nmsgstr ""\n\n#: file:1\nmsgid "SYNTHETIC body"\n'
        path.write_bytes(raw)
        self.assertNotIn("SYNTHETIC body", po_credit_header(path, hashlib.sha256(raw).hexdigest()))
        with self.assertRaises(PipelineError): po_credit_header(path, "0" * 64)
        with patch.object(Path, "read_text", side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError): run()
