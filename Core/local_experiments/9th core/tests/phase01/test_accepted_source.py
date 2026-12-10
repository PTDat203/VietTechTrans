"""Fixture độc lập mô phỏng schema Core8; không import/đọc state hoặc corpus Core8."""

from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from core9.phase01.accepted_source import adapt_accepted_source
from core9.phase01.generation import create_run, prepare_batch, request_payload
from core9.phase01.holdout import lock_holdout, read_holdout, select_holdout
from core9.phase01.processing import export_dataset, finalize_train, process_batch
from core9.phase01.storage import PipelineError, canonical, digest
from .test_pipeline import FixtureCase, ai_pair, groups


def accepted_row(name, ordinal, *, group="general", development=False, kind="real", context=None):
    en, vi = f"SYNTHETIC accepted EN {name}", f"GIẢ LẬP accepted VI {name}"
    identity = digest(["exact-pair-v2", en, vi])
    value = {"pair_id": identity, "en": en, "vi": vi, "source_ref": "fixture-source",
             "ordinal": ordinal, "data_type": kind, "permitted_uses": ["train", "validation", "test", "glossary"],
             "development_use": development, "coverage_stratum": group}
    if context is not None:
        value["context"] = context
    return identity, value


class AcceptedSourceTests(FixtureCase):
    def test_group_scope_keeps_labels_and_original_checkpoint_binding(self):
        from core9.phase01.accepted_source import project_accepted
        identity, value = accepted_row("approved-communication", 3, group="it_communication")
        self.payload["accepted"][identity] = value
        other_id, other = accepted_row("out-of-group", 4, group="it_technical")
        other["en"] = "Out of scope, malformed binding"
        self.payload["accepted"][other_id] = other
        self.persist()
        checkpoint = json.loads(self.checkpoint_ref.read_text(encoding="utf-8"))
        args = dict(source_project=self.project, checkpoint_sha256=self.pin, purpose="research",
                    source_ids=["fixture-source"])
        result = project_accepted(checkpoint, self.scope, self.documents, groups=["it_communication"], **args)
        self.assertEqual([r["pair"]["pair_id"] for r in result["records"]], [identity])
        self.assertEqual(result["records"][0]["pair"]["group"], "it_communication")
        self.assertEqual(result["source_checkpoint_sha256"], self.pin)
        self.assertEqual(digest(checkpoint["payload"]), self.pin)
        for groups in ([], ["unknown"], ["general", "general"], "general"):
            with self.subTest(groups=groups), self.assertRaises(PipelineError):
                project_accepted(checkpoint, self.scope, self.documents, groups=groups, **args)

    def setUp(self):
        super().setUp()
        self.project = "C:\\SYNTHETIC\\core8"
        self.body = "Quyền và credit GIẢ LẬP; chỉ là nội dung fixture."
        self.documents = {"data/README.md": "Ngoài scope GIẢ LẬP\n<!-- core8-source:fixture-source -->\n" +
                          self.body + "\n<!-- /core8-source:fixture-source -->\n"}
        source = {"source_id": "fixture-source", "path": "data/raw/fixture.jsonl", "snapshot_sha256": "a" * 64,
                  "format": "jsonl", "mapping": {"en": "sentence_en", "vi": "sentence_vi"},
                  "rights": {"evidence_ref": "data/README.md", "permitted_uses": ["train", "validation", "test", "glossary"]},
                  "development_use": False, "normalization": {"outer_trim": False}, "context_field": "context"}
        self.inventory = {"source_id": "fixture-source", "raw_units": 20, "bytes": 1000,
                          "snapshot_sha256": source["snapshot_sha256"], "source_sha256": digest(source),
                          "rights_sha256": digest({"source_id": "fixture-source", "evidence": self.body})}
        self.validation_id, validation = accepted_row("validation", 0, development=True, context="Ngữ cảnh GIẢ LẬP cần giữ.")
        self.test_id, test = accepted_row("test", 1)
        self.payload = {"schema_version": 4, "revision": 7,
            "sources": {"fixture-source": {"source": source, "inventory": deepcopy(self.inventory)}},
            "pools": {}, "accepted": {self.validation_id: validation, self.test_id: test}, "exact": {},
            "batches": {}, "splits": {}, "glossaries": {}, "decision": None, "decision_evidence_sha256": None,
            "bundle_candidate": None, "releases": {}, "supplement_stop": None}
        self.scope = {"source_project": self.project, "checkpoint_sha256": "",
            "sources": {"fixture-source": {"purposes": ["research"], "splits": ["validation", "test"],
            "rights_sha256": self.inventory["rights_sha256"], "credit": {"source_block": True}}}}
        self.checkpoint_ref = self.ws.root / "upstream-fixture.json"
        self.scope_ref = self.ws.root / "use-scope.json"
        self.documents_ref = self.ws.root / "documents.json"
        self.output_ref = self.ws.root / "holdout-source.json"

    def persist(self):
        self.pin = digest(self.payload)
        self.scope["checkpoint_sha256"] = self.pin
        self.write("upstream-fixture.json", {"project": self.project, "sha256": self.pin, "payload": self.payload})
        self.write("use-scope.json", self.scope)
        self.write("documents.json", self.documents)

    def adapt(self, *, persist=True, **overrides):
        if persist:
            self.persist()
        args = dict(source_project=self.project, checkpoint_sha256=self.pin, purpose="research", workspace=self.ws)
        args.update(overrides)
        return adapt_accepted_source(self.checkpoint_ref, self.scope_ref, self.documents_ref, self.output_ref, **args)

    def select_adapted(self, *, quotas=None):
        return select_holdout(self.output_ref, quotas or self.quotas, seed=17, purpose="research", workspace=self.ws)

    def test_maps_group_context_locator_evidence_and_original_checkpoint_pin(self):
        for i, group in enumerate(("it_communication", "it_technical"), 2):
            for j in range(2):
                identity, value = accepted_row(f"{group}-{j}", i * 2 + j, group=group, development=j == 0)
                self.payload["accepted"][identity] = value
        self.adapt()
        source = self.ws.read(self.output_ref, checked=True)
        self.assertEqual(source["source_checkpoint_sha256"], self.pin)
        self.assertEqual(len(source["records"]), 6)
        for row in source["records"]:
            pair = row["pair"]
            original = self.payload["accepted"][pair["pair_id"]]
            self.assertEqual((pair["en"], pair["vi"], pair["group"]),
                             (original["en"], original["vi"], original["coverage_stratum"]))
            self.assertEqual(pair["source"]["project_ref"], self.project)
            self.assertEqual(pair["source"]["source_ref"], original["source_ref"])
            self.assertEqual(pair["source"]["ordinal"], original["ordinal"])
            self.assertEqual(pair["context"], original.get("context"))
            self.assertEqual(set(pair["permitted_uses"]), {"research", "validation", "test"})
        candidate = self.select_adapted(quotas={"validation": groups(1, 1, 1), "test": groups(1, 1, 1)})
        self.assertEqual(candidate.source_checkpoint_sha256, self.pin)
        self.assertEqual(len(candidate.validation), 3)
        self.assertEqual(len(candidate.test), 3)
        self.assertTrue(all(not pair.development_use for pair in candidate.test))
        binding = lock_holdout(candidate, self.ws.root / "lock.json", workspace=self.ws)
        locked = read_holdout(binding, workspace=self.ws)
        self.assertEqual(locked["validation"][0]["context"], self.payload["accepted"][locked["validation"][0]["pair_id"]].get("context"))
        provenance = json.loads(locked["evidence"]["core8-rights:fixture-source"])
        self.assertEqual(provenance["inventory"], self.inventory)
        self.assertEqual(provenance["rights_block"], self.body)
        self.assertEqual(provenance["checkpoint_sha256"], self.pin)
        self.assertIsNone(source["records"][0]["pair"]["source"]["attribution_ref"])

    def test_only_accepted_real_not_pending_candidates_or_ai(self):
        identity, ai = accepted_row("ai", 2, kind="ai")
        ai["source_ref"] = "ai-source-without-real-inventory"
        self.payload["accepted"][identity] = ai
        self.payload["pools"] = {"pending-pool": {"pending": "selection", "candidates": {"not-accepted": {"broken": True}}}}
        self.payload["batches"] = {"not-committed": {"committed": None, "discarded": None}}
        self.adapt()
        output = self.ws.read(self.output_ref, checked=True)
        self.assertEqual({r["pair"]["pair_id"] for r in output["records"]}, {self.validation_id, self.test_id})
        self.assertNotIn("pending-pool", json.dumps(output))
        self.assertNotIn(identity, json.dumps(output))

    def test_missing_purpose_mapping_stops_instead_of_inventing_permission(self):
        self.scope["sources"] = {}
        with self.assertRaises(PipelineError):
            self.adapt()
        self.assertFalse(self.output_ref.exists())

    def test_denied_purpose_or_split_remains_ineligible(self):
        original = deepcopy(self.scope)
        for index, change in enumerate(({"purposes": []}, {"splits": ["validation"]}, {"splits": []})):
            self.scope = deepcopy(original)
            self.scope["sources"]["fixture-source"].update(change)
            self.output_ref = self.ws.root / f"denied-{index}.json"
            self.adapt()
            with self.assertRaises(PipelineError):
                self.select_adapted()

    def test_source_split_rights_are_never_broadened_by_scope(self):
        entry = self.payload["sources"]["fixture-source"]
        entry["source"]["rights"]["permitted_uses"] = ["validation"]
        entry["inventory"]["source_sha256"] = digest(entry["source"])
        for record in self.payload["accepted"].values():
            record["permitted_uses"] = ["validation"]
        self.adapt()
        records = self.ws.read(self.output_ref, checked=True)["records"]
        self.assertTrue(all("test" not in row["pair"]["permitted_uses"] for row in records))
        with self.assertRaises(PipelineError):
            self.select_adapted()

    def test_development_is_not_final_test_and_cannot_be_cleared_by_source_alias(self):
        self.payload["accepted"][self.test_id]["development_use"] = True
        self.adapt()
        with self.assertRaises(PipelineError):
            self.select_adapted()
        self.output_ref = self.ws.root / "conflict.json"
        self.payload["accepted"][self.test_id]["development_use"] = False
        row = self.payload["accepted"][self.test_id]
        self.payload["exact"][self.test_id] = {"en": row["en"], "vi": row["vi"], "development_use": True}
        with self.assertRaises(PipelineError):
            self.adapt()
        self.assertFalse(self.output_ref.exists())

    def test_accepted_contract_missing_wrong_types_and_identity_fail(self):
        original = deepcopy(self.payload)
        mutations = [lambda r: r.pop("development_use"), lambda r: r.pop("coverage_stratum"),
            lambda r: r.update(ordinal=True), lambda r: r.update(ordinal=-1), lambda r: r.update(ordinal=20),
            lambda r: r.update(development_use="false"), lambda r: r.update(en="changed without pair binding"),
            lambda r: r.update(pair_id="b" * 64), lambda r: r.update(coverage_stratum="other"),
            lambda r: r.update(permitted_uses=["validation", "validation"]),
            lambda r: r.update(permitted_uses=["validation"]), lambda r: r.update(context=None),
            lambda r: r.update(status="pending"), lambda r: r.update(source_ref="../alias")]
        for mutation in mutations:
            self.payload = deepcopy(original)
            mutation(self.payload["accepted"][self.test_id])
            with self.subTest(mutation=mutation), self.assertRaises(PipelineError):
                self.adapt()
            self.assertFalse(self.output_ref.exists())

    def test_missing_wrong_source_inventory_and_binding_fail(self):
        original = deepcopy(self.payload)
        mutations = [lambda p: p["sources"].clear(),
            lambda p: p["sources"]["fixture-source"]["source"].pop("path"),
            lambda p: p["sources"]["fixture-source"]["source"].update(path="../raw.jsonl"),
            lambda p: p["sources"]["fixture-source"]["inventory"].update(source_sha256="b" * 64),
            lambda p: p["sources"]["fixture-source"]["inventory"].update(snapshot_sha256="b" * 64),
            lambda p: p["sources"]["fixture-source"]["inventory"].update(raw_units=True),
            lambda p: p["sources"]["fixture-source"]["inventory"].update(rights_sha256="b" * 64)]
        for mutation in mutations:
            self.payload = deepcopy(original)
            mutation(self.payload)
            with self.subTest(mutation=mutation), self.assertRaises(PipelineError):
                self.adapt()
            self.assertFalse(self.output_ref.exists())

    def test_rights_blocks_missing_changed_nested_or_ambiguous_fail(self):
        original = deepcopy(self.documents)
        for replacement in ({}, {"data/README.md": "no markers"},
            {"data/README.md": original["data/README.md"] * 2},
            {"data/README.md": original["data/README.md"].replace(self.body, "CHANGED")},
            {"data/README.md": original["data/README.md"].replace(self.body, "<!-- core8-source:nested -->")},
            {"data/README.md": "<!-- /core8-source:fixture-source -->\n" + self.body + "\n<!-- core8-source:fixture-source -->"}):
            self.documents = replacement
            with self.subTest(documents=replacement), self.assertRaises(PipelineError):
                self.adapt()
            self.assertFalse(self.output_ref.exists())

    def test_credit_must_be_explicit_and_complete(self):
        original = deepcopy(self.scope)
        for credit in ({}, {"source_block": False}, {"by_pair": {}},
                       {"by_pair": {self.validation_id: "credit only one pair"}},
                       {"by_pair": {"f" * 64: "wrong identity"}}):
            self.scope = deepcopy(original)
            self.scope["sources"]["fixture-source"]["credit"] = credit
            with self.subTest(credit=credit), self.assertRaises(PipelineError):
                self.adapt()
            self.assertFalse(self.output_ref.exists())

    def test_per_pair_credit_lock_copies_only_selected_evidence(self):
        third_id, third = accepted_row("unselected", 2)
        self.payload["accepted"][third_id] = third
        self.scope["sources"]["fixture-source"]["credit"] = {"by_pair": {
            identity: f"Credit GIẢ LẬP {identity}" for identity in self.payload["accepted"]}}
        self.adapt()
        candidate = self.select_adapted()
        selected_ids = {p.pair_id for p in candidate.validation + candidate.test}
        binding = lock_holdout(candidate, self.ws.root / "lock.json", workspace=self.ws)
        locked = read_holdout(binding, workspace=self.ws)
        self.assertEqual(set(locked["evidence"]), {"core8-rights:fixture-source"} |
                         {f"core8-credit:{identity}" for identity in selected_ids})
        for identity in self.payload["accepted"].keys() - selected_ids:
            self.assertNotIn(identity, json.dumps(locked))
        self.assertTrue(all(p.source.attribution_ref is not None for p in candidate.validation + candidate.test))

    def test_checkpoint_pin_project_version_and_scope_binding_fail(self):
        self.persist()
        for kwargs in ({"checkpoint_sha256": "b" * 64}, {"source_project": "C:\\SYNTHETIC\\other"}, {"purpose": "test"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(PipelineError):
                self.adapt(persist=False, **kwargs)
        checkpoint = self.ws.read(self.checkpoint_ref)
        checkpoint["payload"]["revision"] += 1
        self.write("upstream-fixture.json", checkpoint)
        with self.assertRaises(PipelineError):
            self.adapt(persist=False)
        self.persist()
        scope = self.ws.read(self.scope_ref)
        scope["checkpoint_sha256"] = "b" * 64
        self.write("use-scope.json", scope)
        with self.assertRaises(PipelineError):
            self.adapt(persist=False)
        self.scope["sources"]["fixture-source"]["rights_sha256"] = "b" * 64
        with self.assertRaises(PipelineError):
            self.adapt()
        self.scope["sources"]["fixture-source"]["rights_sha256"] = self.inventory["rights_sha256"]
        for version in (True, 3, 5):
            self.payload["schema_version"] = version
            with self.subTest(version=version), self.assertRaises(PipelineError):
                self.adapt()
        self.assertFalse(self.output_ref.exists())

    def test_malformed_json_and_non_mapping_payload_stop(self):
        self.persist()
        for raw in (b'{bad', b'\xff', b'{"project":1,"project":2}', b'[]'):
            self.checkpoint_ref.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises((PipelineError, ValueError, UnicodeError)):
                self.adapt(persist=False)
            self.assertFalse(self.output_ref.exists())

    def test_preserves_literal_bytes_or_stops_when_metadata_is_insufficient(self):
        nfd = unicodedata.normalize("NFD", "café")
        original = deepcopy(self.payload)
        for index, en in enumerate((f"SYNTHETIC `{nfd}`", f"SYNTHETIC {nfd}", "SYNTHETIC \ufffd")):
            self.payload = deepcopy(original)
            row = self.payload["accepted"].pop(self.test_id)
            row["en"] = en
            identity = digest(["exact-pair-v2", row["en"], row["vi"]])
            row["pair_id"] = identity
            self.payload["accepted"][identity] = row
            self.output_ref = self.ws.root / f"literal-{index}.json"
            if index == 0:
                self.adapt()
                mapped = next(r["pair"] for r in self.ws.read(self.output_ref, checked=True)["records"] if r["pair"]["pair_id"] == identity)
                self.assertEqual(mapped["en"], en)
            else:
                with self.assertRaises(PipelineError):
                    self.adapt()
                self.assertFalse(self.output_ref.exists())

    def test_adapter_reads_only_supplied_fixture_files_and_guards_real_paths(self):
        self.persist()
        original_read = self.ws.read
        seen = []
        def tracked(ref, **kwargs):
            seen.append(self.ws.path(ref))
            return original_read(ref, **kwargs)
        with patch.object(self.ws, "read", side_effect=tracked):
            self.adapt(persist=False)
        self.assertEqual(set(seen), {self.checkpoint_ref, self.scope_ref, self.documents_ref})
        self.assertFalse((self.ws.root / "data/raw/fixture.jsonl").exists())
        with patch.object(Path, "read_text", side_effect=AssertionError("I/O before guard")):
            with self.assertRaises(NotImplementedError):
                adapt_accepted_source(Path("unknown"), Path("unknown"), Path("unknown"), Path("unknown"),
                    source_project=self.project, checkpoint_sha256=self.pin, purpose="research")
        with self.assertRaises(PipelineError):
            adapt_accepted_source(ROOT / "data/forbidden.json", self.scope_ref, self.documents_ref, self.output_ref,
                source_project=self.project, checkpoint_sha256=self.pin, purpose="research", workspace=self.ws)

    def test_projection_immutable_and_unrelated_rights_document_change_is_irrelevant(self):
        self.adapt()
        before = self.output_ref.read_bytes()
        self.documents["data/README.md"] += "\nGhi chú ngoài block không liên quan.\n"
        self.adapt()
        self.assertEqual(self.output_ref.read_bytes(), before)
        self.documents["data/README.md"] = self.documents["data/README.md"].replace("\n", "\r\n")
        self.adapt()
        self.assertEqual(self.output_ref.read_bytes(), before)
        self.payload["revision"] += 1
        with self.assertRaises(PipelineError):
            self.adapt()
        self.assertEqual(self.output_ref.read_bytes(), before)
        self.output_ref.write_bytes(before.replace(b'"schema_version":1', b'"schema_version":2'))
        with self.assertRaises(PipelineError):
            self.select_adapted()

    def test_projection_is_reproducible_when_checkpoint_object_order_changes(self):
        self.adapt()
        before = self.output_ref.read_bytes()
        checkpoint = self.ws.read(self.checkpoint_ref)
        checkpoint["payload"]["accepted"] = dict(reversed(list(checkpoint["payload"]["accepted"].items())))
        self.checkpoint_ref.write_text(json.dumps(checkpoint, ensure_ascii=False), encoding="utf-8")
        self.adapt(persist=False)
        self.assertEqual(self.output_ref.read_bytes(), before)

    def test_projection_cannot_drop_checksum_to_bypass_binding(self):
        self.adapt()
        projection = self.ws.read(self.output_ref, checked=True)
        projection["records"][0]["pair"]["vi"] = "CHANGED without local checksum"
        self.output_ref.write_bytes(canonical(projection))
        with self.assertRaises(PipelineError):
            self.select_adapted()

    def test_adapter_lock_then_train_export_does_not_reopen_upstream(self):
        self.adapt()
        candidate = self.select_adapted()
        holdout = lock_holdout(candidate, self.ws.root / "lock.json", workspace=self.ws)
        state_ref = create_run(holdout, groups(2), max_batches=2, batch_pair_limit=2, request_byte_limit=10000, workspace=self.ws)
        locked_before = holdout.membership_ref.read_bytes()
        self.checkpoint_ref.write_bytes(b'{changed or unavailable upstream after lock')
        self.scope_ref.unlink()
        self.documents_ref.unlink()
        request = prepare_batch("adapter-flow", "general", 2, holdout=holdout, runtime_ready=True, workspace=self.ws)
        payload = request_payload(request, workspace=self.ws)
        self.assertEqual(set(payload), {"batch_id", "group", "requested_pairs", "rubric"})
        held = candidate.test[0]
        self.assertNotIn(held.pair_id, json.dumps(payload))
        response = self.write("responses/adapter-flow.json", {"batch_id": request.batch_id,
            "pairs": [ai_pair(held.en, held.vi), ai_pair()]})
        result = process_batch(request, response, holdout=holdout, accepted_train_ref=state_ref, workspace=self.ws)
        self.assertEqual(result.counts.holdout_overlap, 1)
        self.assertEqual(result.counts.accepted, 1)
        supplement = prepare_batch("adapter-supplement", "general", 1, holdout=holdout, runtime_ready=True, workspace=self.ws)
        response = self.write("responses/adapter-supplement.json", {"batch_id": supplement.batch_id,
            "pairs": [ai_pair("SYNTHETIC unique", "GIẢ LẬP riêng")]})
        process_batch(supplement, response, holdout=holdout, accepted_train_ref=state_ref, workspace=self.ws)
        finalize_train(state_ref, groups(2), workspace=self.ws)
        output = export_dataset(state_ref, self.ws.root / "dataset.json", workspace=self.ws)
        exported = self.ws.read(output, checked=True)
        self.assertEqual(holdout.membership_ref.read_bytes(), locked_before)
        self.assertEqual(exported["holdout"]["source_checkpoint_sha256"], self.pin)
        self.assertEqual(exported["holdout"]["validation"][0]["context"], self.payload["accepted"][self.validation_id]["context"])
        self.assertEqual(exported["train_counts"], groups(2))

    def test_failed_write_creates_no_projection_and_does_not_modify_inputs(self):
        self.persist()
        paths = (self.checkpoint_ref, self.scope_ref, self.documents_ref)
        before = {path: path.read_bytes() for path in paths}
        with patch("core9.phase01.storage.os.replace", side_effect=PermissionError("fixture denial")):
            with self.assertRaises(PermissionError):
                self.adapt(persist=False)
        self.assertEqual(before, {path: path.read_bytes() for path in paths})
        self.assertFalse(self.output_ref.exists())
        self.assertFalse((self.ws.root / ".writer").exists())
        self.assertEqual(list(self.ws.root.glob('*.tmp')), [])


if __name__ == "__main__":
    unittest.main()
