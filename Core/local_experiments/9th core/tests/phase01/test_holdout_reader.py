"""Chạy đúng đường reader trên cây 8th/9th GIẢ LẬP, không có dữ liệu thật."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import unicodedata

from .test_pipeline import FixtureCase, ROOT, groups
from .test_accepted_source import accepted_row
from core9.phase01.configuration import holdout_readiness, load_scaffold
from core9.phase01.holdout_reader import _merge_supplement, inspect_holdout_plan, prepare_holdout
from core9.phase01.accepted_source import project_accepted
from core9.phase01.holdout import read_holdout
from core9.phase01.storage import PipelineError, canonical, checked_document, digest


class HoldoutReaderTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.project = self.ws.root / "layout" / "9th core"
        self.upstream = self.project.parent / "8th core"
        self.config_dir = self.project / "configs/phase01"
        self.config_dir.mkdir(parents=True)
        for name in ("project.toml", "holdout.json", "policy.json", "generation.json"):
            (self.config_dir / name).write_bytes((ROOT / "configs/phase01" / name).read_bytes())
        project_text = (self.config_dir / "project.toml").read_text(encoding="utf-8")
        (self.config_dir / "project.toml").write_text(project_text.replace("holdout = false", "holdout = true"), encoding="utf-8")
        self.plan = json.loads((self.config_dir / "holdout.json").read_text(encoding="utf-8"))
        self.plan.pop("expansion", None)
        self.plan.update(accepted_registry_ref="artifacts/phase01/registry/chosen.json", source_ids=["fixture-source"],
            evidence_refs=["data/README.md"], purpose="research", use_scope_ref="data/holdout/use-scope.json",
            seed=17, projection_ref="data/holdout/projection.json", locked_membership_ref="data/holdout/lock.json", supplements=[])
        policy = json.loads((self.config_dir / "policy.json").read_text(encoding="utf-8"))
        policy["targets"].update(validation=groups(1), test=groups(1))
        self.put(self.config_dir / "policy.json", policy)
        self.body = "Rights/credit GIẢ LẬP cho reader test; không phải quyền nguồn thật."
        self.document = f"<!-- core8-source:fixture-source -->\n{self.body}\n<!-- /core8-source:fixture-source -->\n"
        source = {"source_id": "fixture-source", "path": "data/raw/DO-NOT-OPEN.jsonl", "snapshot_sha256": "a" * 64,
            "format": "jsonl", "mapping": {"en": "en", "vi": "vi"},
            "rights": {"evidence_ref": "data/README.md", "permitted_uses": ["train", "validation", "test", "glossary"]},
            "development_use": False}
        self.inventory = {"source_id": "fixture-source", "raw_units": 10, "bytes": 1000,
            "snapshot_sha256": "a" * 64, "source_sha256": digest(source),
            "rights_sha256": digest({"source_id": "fixture-source", "evidence": self.body})}
        self.validation_id, validation = accepted_row("reader-val", 0, development=True, context="Context GIẢ LẬP phải giữ")
        self.test_id, test = accepted_row("reader-test", 1)
        foreign_id, foreign = accepted_row("out-of-scope", 2)
        foreign["source_ref"] = "foreign-source-with-no-metadata"
        self.payload = {"schema_version": 4, "revision": 1,
            "sources": {"fixture-source": {"source": source, "inventory": self.inventory}},
            "accepted": {self.validation_id: validation, self.test_id: test, foreign_id: foreign},
            "exact": {}, "pools": {"pending": {"candidates": {"unknown": "must not import"}}}, "batches": {}}
        self.scope = {"source_project": str(self.upstream.resolve()), "checkpoint_sha256": "",
            "sources": {"fixture-source": {"purposes": ["research"], "splits": ["validation", "test"],
                "rights_sha256": self.inventory["rights_sha256"], "credit": {"source_block": True}}}}
        self.checkpoint = self.upstream / self.plan["accepted_registry_ref"]
        self.evidence = self.upstream / "data/README.md"
        self.scope_path = self.project / self.plan["use_scope_ref"]
        self.projection = self.project / self.plan["projection_ref"]
        self.lock = self.project / self.plan["locked_membership_ref"]
        self.persist()

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(value))

    def persist(self):
        pin = digest(self.payload)
        self.plan["checkpoint_sha256"] = pin
        self.scope["checkpoint_sha256"] = pin
        self.put(self.checkpoint, {"project": str(self.upstream.resolve()), "sha256": pin, "payload": self.payload})
        self.put(self.scope_path, self.scope)
        self.evidence.parent.mkdir(parents=True, exist_ok=True)
        self.evidence.write_text(self.document, encoding="utf-8")
        self.put(self.config_dir / "holdout.json", self.plan)

    def no_outputs(self):
        self.assertFalse(self.projection.exists())
        self.assertFalse(self.lock.exists())

    def read_bound(self, path):
        return checked_document(json.loads(path.read_text(encoding="utf-8")))

    def supplement_fixture(self):
        sid = "git-fixture"
        body = "Quyền/credit bổ sung GIẢ LẬP"
        entry = deepcopy(self.payload["sources"]["fixture-source"])
        entry["source"]["source_id"] = sid
        entry["inventory"].update(source_id=sid, source_sha256=digest(entry["source"]),
            rights_sha256=digest({"source_id": sid, "evidence": body}))
        self.payload["sources"][sid] = entry
        for i in range(2):
            identity, row = accepted_row(f"supplement-{i}", i, group="it_communication", development=i == 0,
                                         context="Ngữ cảnh bổ sung GIẢ LẬP")
            row["source_ref"] = sid
            self.payload["accepted"][identity] = row
        self.document += f"\n<!-- core8-source:{sid} -->\n{body}\n<!-- /core8-source:{sid} -->\n"
        self.persist()
        scope = {"source_project": str(self.upstream.resolve()), "checkpoint_sha256": self.plan["checkpoint_sha256"],
            "sources": {sid: {"purposes": ["research"], "splits": ["validation", "test"],
                "rights_sha256": entry["inventory"]["rights_sha256"], "credit": {"source_block": True}}}}
        credit = {"download_metadata": {"files": []}, "COPYING": "LICENSE GIẢ LẬP",
                  "README.upstream.md": "README GIẢ LẬP", "copyright_header": "Credit GIẢ LẬP"}
        for field, name in (("COPYING", "COPYING"), ("README.upstream.md", "po/README.md")):
            credit["download_metadata"]["files"].append({"path": name,
                "sha256": hashlib.sha256(credit[field].encode("utf-8")).hexdigest()})
        checkpoint = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        clean = project_accepted(checkpoint, scope, {"data/README.md": self.document},
            source_project=str(self.upstream.resolve()), checkpoint_sha256=self.plan["checkpoint_sha256"],
            purpose="research", source_ids=[sid], groups=["it_communication"])
        for row in clean["records"]:
            row["pair"]["source"]["attribution_ref"] = "git-translation-credit"
        clean["evidence"]["git-translation-credit"] = credit["copyright_header"]
        supplement = {"source_id": sid, "group": "it_communication"}
        artifacts = dict(clean=clean, scope=scope, credit=credit)
        for name, value in artifacts.items():
            supplement[name + "_ref"] = f"data/sources/{sid}/{name}.json"
            supplement[name + "_sha256"] = digest(value)
            self.put(self.project / supplement[name + "_ref"], {**value, "content_sha256": digest(value)})
        self.plan["supplements"] = [supplement]
        self.put(self.config_dir / "holdout.json", self.plan)
        policy = json.loads((self.config_dir / "policy.json").read_text(encoding="utf-8"))
        policy["targets"].update(validation=groups(1, 1), test=groups(1, 1))
        self.put(self.config_dir / "policy.json", policy)
        return supplement, artifacts

    def test_supplement_merge_lock_retains_binding_credit_and_development(self):
        entry, artifacts = self.supplement_fixture()
        before = self.scope_path.read_bytes()
        binding = prepare_holdout(self.project, execute=True)
        self.assertEqual(prepare_holdout(self.project, execute=True), binding)
        self.assertEqual(self.scope_path.read_bytes(), before)
        lock = self.read_bound(self.lock)
        self.assertEqual(len(lock["validation"]), 2)
        self.assertEqual(len(lock["test"]), 2)
        self.assertFalse({p["pair_id"] for p in lock["validation"]} & {p["pair_id"] for p in lock["test"]})
        self.assertTrue(all(not p["development_use"] for p in lock["test"]))
        git = [p for p in lock["validation"] if p["group"] == "it_communication"][0]
        self.assertTrue(git["development_use"])
        self.assertEqual(git["context"], "Ngữ cảnh bổ sung GIẢ LẬP")
        retained = json.loads(lock["evidence"][git["source"]["attribution_ref"]])
        self.assertEqual(retained["COPYING"], artifacts["credit"]["COPYING"])
        self.assertEqual(retained["supplement_bindings"], entry)
        self.checkpoint.unlink()
        for name in ("clean", "scope", "credit"):
            (self.project / entry[name + "_ref"]).unlink()
        self.assertEqual(read_holdout(binding, workspace=self.ws), lock)

    def test_supplement_wrong_checksum_rights_binding_credit_or_duplicates_stop(self):
        entry, originals = self.supplement_fixture()
        for kind in ("checksum", "rights", "checkpoint", "credit", "pair_rights", "duplicate"):
            artifacts, plan = deepcopy(originals), deepcopy(self.plan)
            if kind == "rights":
                artifacts["scope"]["sources"][entry["source_id"]]["rights_sha256"] = "0" * 64
            elif kind == "checkpoint":
                artifacts["scope"]["checkpoint_sha256"] = "0" * 64
            elif kind == "credit":
                artifacts["credit"]["COPYING"] += "tampered"
            elif kind == "pair_rights":
                pair = artifacts["clean"]["records"][0]["pair"]
                pair["permitted_uses"] = list(pair["permitted_uses"]) + ["train"]
            elif kind == "duplicate":
                artifacts["clean"]["records"].append(deepcopy(artifacts["clean"]["records"][0]))
            for name, value in artifacts.items():
                pin = digest(value)
                plan["supplements"][0][name + "_sha256"] = pin
                self.put(self.project / entry[name + "_ref"], {**value, "content_sha256": pin})
            if kind == "checksum":
                plan["supplements"][0]["clean_sha256"] = "0" * 64
            self.put(self.config_dir / "holdout.json", plan)
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_supplement_cross_source_exact_duplicate_rejected(self):
        entry, artifacts = self.supplement_fixture()
        checkpoint = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        baseline = project_accepted(checkpoint, self.scope, {"data/README.md": self.document},
            source_project=str(self.upstream.resolve()), checkpoint_sha256=self.plan["checkpoint_sha256"],
            purpose="research", source_ids=["fixture-source"])
        duplicate = deepcopy(artifacts["clean"]["records"][0])
        duplicate["pair"]["source"]["source_ref"] = "fixture-source"
        baseline["records"].append(duplicate)
        with self.assertRaisesRegex(PipelineError, "Trùng pair/ID"):
            _merge_supplement(baseline, **artifacts, checkpoint=checkpoint,
                documents={"data/README.md": self.document}, purpose="research", entry=entry)
        self.no_outputs()

    def test_supplement_quota_shortage_stops_before_writer(self):
        self.supplement_fixture()
        policy_path = self.config_dir / "policy.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        policy["targets"]["validation"]["it_communication"] = 2
        policy["targets"]["test"]["it_communication"] = 2
        self.put(policy_path, policy)
        with patch("core9.phase01.holdout_reader.exclusive_writer", side_effect=AssertionError("No writer")):
            with self.assertRaises(PipelineError) as error:
                prepare_holdout(self.project, execute=True)
        self.assertEqual(str(error.exception), "Không đủ holdout rời nhau cho group=it_communication; "
            "validation(quota=2, eligible=2, thiếu riêng=0); test(quota=2, eligible=1, thiếu riêng=1); "
            "shared=1, cần từ shared=3, thiếu chung/disjoint=2 (không gán cho một split).")
        self.no_outputs()

    def test_supplement_invalid_ref_or_hash_stops_before_data_io(self):
        entry, _ = self.supplement_fixture()
        for key, value in (("clean_ref", "data/sources/other/clean.json"), ("scope_sha256", None),
                           ("credit_ref", "data/sources/git-fixture/../credit.json")):
            plan = deepcopy(self.plan)
            plan["supplements"][0][key] = value
            self.put(self.config_dir / "holdout.json", plan)
            with self.subTest(key=key), patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Data I/O")):
                with self.assertRaises(ValueError):
                    prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_reads_only_designated_refs_source_read_only_and_scoped_projection(self):
        before = {p: p.read_bytes() for p in self.upstream.rglob('*') if p.is_file()}
        self.plan["evidence_refs"].append("data/not-needed.md")
        self.put(self.config_dir / "holdout.json", self.plan)
        seen = []
        original = Path.read_text
        def tracked(path, *args, **kwargs):
            if path.is_relative_to(self.upstream):
                seen.append(path)
            return original(path, *args, **kwargs)
        with patch.object(Path, "read_text", tracked), patch.object(Path, "glob", side_effect=AssertionError("No scan")), patch.object(Path, "rglob", side_effect=AssertionError("No scan")):
            binding = prepare_holdout(self.project, execute=True)
        self.assertEqual(set(seen), {self.checkpoint, self.evidence})
        self.assertEqual(before, {p: p.read_bytes() for p in self.upstream.rglob('*') if p.is_file()})
        projection = self.read_bound(self.projection)
        self.assertEqual({r["pair"]["pair_id"] for r in projection["records"]}, {self.validation_id, self.test_id})
        self.assertNotIn("foreign-source", json.dumps(projection))
        lock = self.read_bound(self.lock)
        self.assertEqual(binding.membership_sha256, digest(lock))
        self.assertEqual(lock["validation"][0]["context"], self.payload["accepted"][self.validation_id]["context"])
        self.assertEqual(lock["test"][0]["pair_id"], self.test_id)
        self.assertFalse((self.upstream / "data/raw/DO-NOT-OPEN.jsonl").exists())

    def test_holdout_does_not_require_train_quota_or_ai_runtime(self):
        policy_path = self.config_dir / "policy.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        policy["targets"]["train"] = groups(None, None, None)
        self.put(policy_path, policy)
        generation_path = self.config_dir / "generation.json"
        generation = json.loads(generation_path.read_text(encoding="utf-8"))
        generation.update(batch_pair_limit=None, request_byte_limit=None,
                          max_batches=None, active_seconds_limit=None, pilot_batches=None)
        self.put(generation_path, generation)
        config = load_scaffold(self.project, allow_holdout_action=True)
        self.assertTrue(all(v is None for v in config.policy["targets"]["train"].values()))
        self.assertIsNone(config.generation["batch_pair_limit"])
        self.assertIs(config.generation["dispatch_enabled"], False)
        self.assertEqual(inspect_holdout_plan(self.project)["missing"], [])
        prepare_holdout(self.project, execute=True)
        self.assertTrue(self.lock.exists())

    def test_inspect_reads_only_local_configuration(self):
        with patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Source I/O")), patch("core9.phase01.holdout_reader._no_reparse", side_effect=AssertionError("Source stat")):
            result = inspect_holdout_plan(self.project)
        self.assertTrue(result["parameters_ready"])
        self.assertFalse(result["source_inspected"])
        self.no_outputs()

    def test_explicit_execute_and_action_required_before_data_io(self):
        with patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Data read")), patch("core9.phase01.holdout_reader._no_reparse", side_effect=AssertionError("Source stat")):
            with self.assertRaises(PipelineError):
                prepare_holdout(self.project)
            project = self.config_dir / "project.toml"
            project.write_text(project.read_text(encoding="utf-8").replace("holdout = true", "holdout = false"), encoding="utf-8")
            with self.assertRaises(PipelineError):
                prepare_holdout(self.project, execute=True)
        self.no_outputs()

    def test_actual_project_guards_reject_before_source_io(self):
        with patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("No real source read")), patch("core9.phase01.holdout_reader._no_reparse", side_effect=AssertionError("No real source stat")):
            with self.assertRaises(PipelineError):
                prepare_holdout(ROOT, execute=True)
            readiness = inspect_holdout_plan(ROOT)
        self.assertFalse(readiness["action_enabled"])
        self.assertTrue(readiness["parameters_ready"])
        self.assertEqual(readiness["missing"], [])
        self.assertTrue(all(v is False for v in load_scaffold(ROOT).project["actions"].values()))

    def test_missing_parameters_stop_before_data_io(self):
        original = deepcopy(self.plan)
        for key in ("accepted_registry_ref", "checkpoint_sha256", "source_ids", "evidence_refs", "purpose", "use_scope_ref", "seed", "projection_ref", "locked_membership_ref"):
            plan = deepcopy(original)
            plan[key] = None
            self.put(self.config_dir / "holdout.json", plan)
            with self.subTest(key=key), patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Data read")), patch("core9.phase01.holdout_reader._no_reparse", side_effect=AssertionError("Source stat")):
                with self.assertRaises(PipelineError):
                    prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_missing_holdout_quota_stops_but_zero_is_known(self):
        policy_path = self.config_dir / "policy.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        policy["targets"]["test"]["general"] = None
        self.put(policy_path, policy)
        with patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Data read")):
            with self.assertRaises(PipelineError):
                prepare_holdout(self.project, execute=True)
        policy["targets"]["test"]["general"] = 0
        self.put(policy_path, policy)
        self.assertTrue(inspect_holdout_plan(self.project)["parameters_ready"])
        prepare_holdout(self.project, execute=True)
        self.assertEqual(self.read_bound(self.lock)["test"], [])

    def test_path_escape_raw_and_output_collisions_reject_before_read(self):
        original = deepcopy(self.plan)
        variants = [("accepted_registry_ref", "../elsewhere/state.json"),
            ("accepted_registry_ref", "data/raw/corpus.json"), ("accepted_registry_ref", "C:/outside/state.json"),
            ("accepted_registry_ref", "artifacts/phase01/registry/file.json:secret"),
            ("evidence_refs", ["data/raw/corpus.txt"]), ("evidence_refs", ["data/RAW/corpus.txt"]),
            ("evidence_refs", ["data/RaW/corpus.txt"]), ("evidence_refs", ["data/raw./corpus.txt"]),
            ("evidence_refs", ["data/raw /corpus.txt"]), ("evidence_refs", ["data/README.md", "data/readme.md"]),
            ("evidence_refs", ["jobs/cache.txt"]),
            ("evidence_refs", ["data/../outside.txt"]), ("use_scope_ref", "data/train/scope.json"),
            ("projection_ref", "data/holdout/use-scope.json"), ("locked_membership_ref", "data/holdout/./projection.json"),
            ("locked_membership_ref", "data/holdout/PROJECTION.json"),
            ("locked_membership_ref", "data/holdout/../../train.json"), ("source_project", "../foreign")]
        for key, value in variants:
            plan = deepcopy(original)
            plan[key] = value
            self.put(self.config_dir / "holdout.json", plan)
            with self.subTest(key=key, value=value), patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("Data read")):
                with self.assertRaises(ValueError):
                    prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_wrong_checkpoint_pin_project_and_scope_stop_before_evidence(self):
        original = Path.read_text
        def block_evidence(path, *args, **kwargs):
            if path == self.evidence:
                raise AssertionError("Evidence must not be opened")
            return original(path, *args, **kwargs)
        self.plan["checkpoint_sha256"] = "b" * 64
        self.put(self.config_dir / "holdout.json", self.plan)
        with patch.object(Path, "read_text", block_evidence), self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.persist()
        checkpoint = json.loads(self.checkpoint.read_text(encoding="utf-8"))
        checkpoint["project"] = "wrong-project"
        self.put(self.checkpoint, checkpoint)
        with patch.object(Path, "read_text", block_evidence), self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.persist()
        self.scope["checkpoint_sha256"] = "b" * 64
        self.put(self.scope_path, self.scope)
        with patch.object(Path, "read_text", block_evidence), self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.no_outputs()

    def test_unknown_source_and_non_whitelisted_evidence_are_not_followed(self):
        self.plan["source_ids"] = ["not-present"]
        self.put(self.config_dir / "holdout.json", self.plan)
        with self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.plan["source_ids"] = ["fixture-source"]
        self.plan["evidence_refs"] = ["data/other.md"]
        self.put(self.config_dir / "holdout.json", self.plan)
        original = Path.read_text
        def block_evidence(path, *args, **kwargs):
            if path == self.evidence:
                raise AssertionError("Evidence not whitelisted")
            return original(path, *args, **kwargs)
        with patch.object(Path, "read_text", block_evidence), self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.no_outputs()

    def test_reparse_and_symlink_are_rejected_before_following(self):
        original = Path.lstat
        for attributes, mode in ((stat.FILE_ATTRIBUTE_REPARSE_POINT, stat.S_IFREG), (0, stat.S_IFLNK)):
            def flagged(path, *args, **kwargs):
                if path == self.evidence:
                    return SimpleNamespace(st_file_attributes=attributes, st_mode=mode)
                return original(path, *args, **kwargs)
            with self.subTest(attributes=attributes, mode=mode), patch.object(Path, "lstat", flagged):
                with self.assertRaises(PipelineError):
                    prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_missing_denied_and_malformed_source_io_create_no_output(self):
        original = Path.read_text
        for target in (self.checkpoint, self.evidence, self.scope_path):
            def denied(path, *args, **kwargs):
                if path == target:
                    raise PermissionError("fixture source denied")
                return original(path, *args, **kwargs)
            with self.subTest(target=target), patch.object(Path, "read_text", denied), self.assertRaises(PermissionError):
                prepare_holdout(self.project, execute=True)
            self.no_outputs()
        self.checkpoint.write_bytes(b'{bad')
        with self.assertRaises(ValueError):
            prepare_holdout(self.project, execute=True)
        self.persist()
        self.evidence.unlink()
        with self.assertRaises(FileNotFoundError):
            prepare_holdout(self.project, execute=True)
        self.no_outputs()

    def test_rights_credit_development_and_literal_fail_without_fake_results(self):
        original_payload, original_scope, original_document = deepcopy(self.payload), deepcopy(self.scope), self.document
        for kind in ("rights", "credit", "development", "literal", "purpose", "schema"):
            self.payload, self.scope, self.document = deepcopy(original_payload), deepcopy(original_scope), original_document
            if kind == "rights":
                self.document = self.document.replace(self.body, "CHANGED")
            elif kind == "credit":
                self.scope["sources"]["fixture-source"]["credit"] = {}
            elif kind == "development":
                self.payload["accepted"][self.test_id]["development_use"] = True
            elif kind == "purpose":
                self.scope["sources"]["fixture-source"]["purposes"] = []
            elif kind == "schema":
                self.payload["schema_version"] = 3
            else:
                record = self.payload["accepted"].pop(self.test_id)
                record["en"] = unicodedata.normalize("NFD", "SYNTHETIC café")
                identity = digest(["exact-pair-v2", record["en"], record["vi"]])
                record["pair_id"] = identity
                self.payload["accepted"][identity] = record
            self.persist()
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                prepare_holdout(self.project, execute=True)
            self.no_outputs()

    def test_quota_shortage_creates_no_projection(self):
        policy_path = self.config_dir / "policy.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        # Fixture có một validation-only (development) và một shared.
        for v, t, v_missing, t_missing, needed, disjoint_missing in (
                (3, 1, 1, 0, 3, 2), (1, 2, 0, 1, 2, 1), (2, 1, 0, 0, 2, 1)):
            policy["targets"]["validation"]["general"] = v
            policy["targets"]["test"]["general"] = t
            self.put(policy_path, policy)
            with self.subTest(validation=v, test=t):
                with patch("core9.phase01.holdout_reader.atomic_document", side_effect=AssertionError("No output write")), patch("core9.phase01.holdout_reader.exclusive_writer", side_effect=AssertionError("No writer before quota passes")):
                    with self.assertRaises(PipelineError) as error:
                        prepare_holdout(self.project, execute=True)
                self.assertEqual(str(error.exception),
                    f"Không đủ holdout rời nhau cho group=general; "
                    f"validation(quota={v}, eligible=2, thiếu riêng={v_missing}); "
                    f"test(quota={t}, eligible=1, thiếu riêng={t_missing}); "
                    f"shared=1, cần từ shared={needed}, thiếu chung/disjoint={disjoint_missing} "
                    "(không gán cho một split).")
                self.no_outputs()

    def test_output_conflict_and_writer_conflict_do_not_overwrite(self):
        self.put(self.lock, {"unrelated": True, "content_sha256": digest({"unrelated": True})})
        before = self.lock.read_bytes()
        with self.assertRaises(PipelineError):
            prepare_holdout(self.project, execute=True)
        self.assertEqual(self.lock.read_bytes(), before)
        self.assertFalse(self.projection.exists())
        self.lock.unlink()
        marker = self.lock.parent / ".holdout-writer"
        marker.write_text("another owner", encoding="ascii")
        with self.assertRaises(FileExistsError):
            prepare_holdout(self.project, execute=True)
        self.assertEqual(marker.read_text(encoding="ascii"), "another owner")
        self.no_outputs()

    def test_partial_write_is_not_success_and_explicit_resume_is_idempotent(self):
        import core9.phase01.storage as storage
        original = storage.os.replace
        def fail_lock(src, dst):
            if Path(dst) == self.lock:
                raise PermissionError("fixture lock replace denied")
            return original(src, dst)
        with patch("core9.phase01.storage.os.replace", side_effect=fail_lock), self.assertRaises(PermissionError):
            prepare_holdout(self.project, execute=True)
        self.assertTrue(self.projection.exists())
        self.assertFalse(self.lock.exists())
        before = self.projection.read_bytes()
        binding = prepare_holdout(self.project, execute=True)
        self.assertEqual(before, self.projection.read_bytes())
        lock_before = self.lock.read_bytes()
        self.assertEqual(prepare_holdout(self.project, execute=True), binding)
        self.assertEqual(lock_before, self.lock.read_bytes())
        self.assertFalse((self.lock.parent / ".holdout-writer").exists())


if __name__ == "__main__":
    unittest.main()
