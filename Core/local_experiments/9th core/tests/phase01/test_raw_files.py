"""Fixture độc lập cho tiếp nhận raw và xử lý folder; không dùng câu thật."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from . import test_train_runtime as runtime_fixture
from .test_pipeline import FixtureCase, ai_pair, groups
from core9.phase01.contracts import GenerationRequest
from core9.phase01.raw_files import process_trial, save_raw_response
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document


class RawFilesTests(FixtureCase):
    fake_project = runtime_fixture.TrainRuntimeTests.fake_project

    def setup_project(self):
        self.project, self.pin = self.fake_project()
        self.input = self.project / "data/train/raw/trial"
        self.output = self.project / "data/train/processed/trial"
        self.official_path = self.project / "jobs/phase01/train-run/state.json"
        config = json.loads((self.project / "configs/phase01/generation.json").read_bytes())
        atomic_document(self.official_path, {
            "schema_version": 2,
            "holdout": {"membership_ref": "data/holdout/active-lock.json", "membership_sha256": self.pin,
                        "normalization_version": "core9-literal-nfc-v1"},
            "targets": groups(3000, 3000, 3000),
            "limits": {k: config[k] for k in ("max_batches", "batch_pair_limit", "request_byte_limit", "active_seconds_limit", "pilot_batches")},
            "jobs": {}, "accepted": [], "stop_reason": None, "finalized": None,
            "clock": {"used_seconds": 0, "active_since": None},
            "pilot_review": {"approved": False, "note": None}})

    def save(self, batch_id="fixture-general", pairs=None, group="general", scope="trial"):
        pairs = [ai_pair()] if pairs is None else pairs
        raw = canonical({"batch_id": batch_id, "pairs": pairs})
        path = save_raw_response(self.project, scope, GenerationRequest(batch_id, group, 50), raw,
                                 received_from="SYNTHETIC manual response", execute=True)
        return path, raw

    def process(self):
        with patch("core9.phase01.raw_files.LOCK_SHA", self.pin), patch("core9.phase01.train_runtime.LOCK_SHA", self.pin):
            return process_trial(self.project, self.input, self.output, execute=True)

    def test_raw_save_exact_replay_conflict_and_official_separate(self):
        self.setup_project()
        official_before = self.official_path.read_bytes()
        path, raw = self.save()
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(self.save()[0].read_bytes(), raw)
        before = path.read_bytes()
        with self.assertRaises(PipelineError):
            self.save(pairs=[ai_pair("OTHER SYNTHETIC", "KHÁC GIẢ LẬP")])
        self.assertEqual(path.read_bytes(), before)
        official, _ = self.save(scope="official", pairs=[ai_pair("OFFICIAL FIXTURE", "GIẢ LẬP RIÊNG")])
        self.assertTrue(official.exists())
        report = self.process()
        self.assertEqual(report["clean_by_group"], groups(1))
        self.assertEqual(self.official_path.read_bytes(), official_before)

    def test_three_groups_cleaning_counts_audit_normalization_and_replay(self):
        self.setup_project()
        path, raw = self.save(pairs=[
            ai_pair("SYNTHETIC e\u0301", "GIẢ LẬP e\u0301"),
            ai_pair("SYNTHETIC é", "GIẢ LẬP é"),
            ai_pair("SYNTHETIC EN holdout-v", "SYNTHETIC VI holdout-v"),
            ai_pair("", "GIẢ LẬP"), ai_pair("\ufffd", "GIẢ LẬP"),
            ai_pair("https://example.org", "https://example.org"),
            ai_pair("Keep `e\u0301` literal", "Giữ `e\u0301` literal"),
            ai_pair("Open https://example.org for details", "Mở https://example.org để xem")])
        self.save("fixture-communication", [ai_pair("SYNTHETIC é", "GIẢ LẬP é", "it_communication"),
            ai_pair("SYNTHETIC help", "GIẢ LẬP hỗ trợ", "it_communication")], "it_communication")
        self.save("fixture-technical", [ai_pair("SYNTHETIC explain", "GIẢ LẬP giải thích", "it_technical")], "it_technical")
        holdout = (self.project / "data/holdout/lock.json").read_bytes()
        report = self.process()
        self.assertEqual(report["clean_by_group"], groups(3, 1, 1))
        batch = report["batches"]["general/fixture-general.json"]
        self.assertEqual(batch["counts"], dict(generated=8, accepted=3, mechanical=2,
            holdout_overlap=1, duplicate_train=1, screened_out=1, ai_unprocessed=0))
        self.assertTrue(batch["audit"]["after"]["balance_matches"])
        self.assertEqual(batch["audit"]["before"]["received_pairs"], 8)
        self.assertEqual(report["remaining_by_group"], groups(2997, 2999, 2999))
        self.assertFalse(report["official_counts_updated"])
        result = (self.output / "result.json").read_bytes()
        self.assertEqual(self.process(), report)
        self.assertEqual(result, (self.output / "result.json").read_bytes())
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual((self.project / "data/holdout/lock.json").read_bytes(), holdout)
        self.assertIn("Keep `e\u0301` literal", (self.output / "clean.json").read_text(encoding="utf-8"))

    def test_zero_progress_stops_before_next_group(self):
        self.setup_project()
        self.save(pairs=[])
        self.save("fixture-tech", [ai_pair(group="it_technical")], "it_technical")
        report = self.process()
        self.assertEqual(report["stop_reason"], "zero_progress")
        self.assertEqual(len(report["batches"]), 1)
        self.assertEqual(report["clean_by_group"], groups())

    def test_existing_train_exact_is_readonly_and_not_added_to_trial_counts(self):
        self.setup_project()
        from core9.phase01.train_runtime import prepare_chat_batch, pause_chat
        with patch("core9.phase01.train_runtime.LOCK_SHA", self.pin):
            prepared = prepare_chat_batch(self.project, runtime_fixture.OBSERVATION, execute=True)
            runtime_fixture.TrainRuntimeTests.receive_fixture(self, self.project, prepared)
            pause_chat(self.project)
            state_path = self.project / "jobs/phase01/train-run/state.json"
            before = state_path.read_bytes()
            self.save(pairs=[ai_pair("SYNTHETIC " + prepared["batch_id"], "GIẢ LẬP " + prepared["batch_id"]),
                             ai_pair("SYNTHETIC separate trial", "GIẢ LẬP thử riêng")])
            report = self.process()
            self.assertEqual(report["clean_by_group"], groups(1))
            self.assertEqual(next(iter(report["batches"].values()))["counts"]["duplicate_train"], 1)
            self.assertEqual(state_path.read_bytes(), before)

    def test_binding_error_keeps_pending_and_raw(self):
        self.setup_project()
        path, raw = self.save()
        path.write_bytes(raw + b" ")
        with self.assertRaisesRegex(PipelineError, "binding"):
            self.process()
        state = checked_document(json.loads((self.output / "result.json").read_bytes()))
        self.assertEqual(state["batches"]["general/fixture-general.json"]["status"], "pending")
        self.assertEqual(state["accepted"], [])
        self.assertFalse((self.output / "clean.json").exists())

    def test_contract_discards_whole_batch_no_pair_salvage(self):
        self.setup_project()
        path, _ = self.save()
        bad = canonical({"batch_id": "fixture-general", "pairs": [ai_pair(), ai_pair(group="it_technical")]})
        path.write_bytes(bad)
        manifest_path = self.input / "intake.json"
        manifest = checked_document(json.loads(manifest_path.read_bytes()))
        entry = manifest["batches"]["general/fixture-general.json"]
        entry["raw_sha256"] = hashlib.sha256(bad).hexdigest()
        entry["received_pairs"] = 2
        atomic_document(manifest_path, manifest)
        report = self.process()
        self.assertEqual(report["stop_reason"], "ai_batch_error")
        batch = report["batches"]["general/fixture-general.json"]
        self.assertEqual(batch["counts"]["generated"], 2)
        self.assertEqual(batch["counts"]["ai_unprocessed"], 2)
        self.assertEqual(batch["counts"]["accepted"], 0)
        self.assertEqual(batch["audit"]["before"]["status"], "not_run_contract")

    def test_write_failure_keeps_pending_no_false_counts_then_resume(self):
        self.setup_project()
        self.save()
        def fail_commit(path, value, **kwargs):
            if path.name == "result.json" and value["accepted"]:
                raise PermissionError("SYNTHETIC denied")
            return atomic_document(path, value, **kwargs)
        with patch("core9.phase01.raw_files.atomic_document", side_effect=fail_commit):
            with self.assertRaises(PermissionError):
                self.process()
        state = checked_document(json.loads((self.output / "result.json").read_bytes()))
        self.assertEqual(state["accepted"], [])
        self.assertIsNone(next(iter(state["batches"].values()))["counts"])
        self.assertEqual(self.process()["clean_by_group"], groups(1))

    def test_wrong_scope_extra_file_and_unassigned_target_stop(self):
        self.setup_project()
        path, raw = self.save()
        with self.assertRaises(PipelineError):
            process_trial(self.project, self.input.parent, self.output, execute=True)
        with self.assertRaises(PipelineError):
            save_raw_response(self.project, "trial", GenerationRequest("other", "general", 50), raw,
                              received_from="SYNTHETIC", execute=True)
        (path.parent / "extra.json").write_bytes(raw)
        with self.assertRaises(PipelineError):
            self.process()
        self.assertFalse(self.output.exists())

    def test_execute_guard_before_io_and_holdout_wrong_hash(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError):
                process_trial("unused", "unused", "unused")
            with self.assertRaises(PipelineError):
                save_raw_response("unused", "trial", None, b"", received_from="fixture")
        self.setup_project()
        self.save()
        self.pin = "0" * 64
        path = self.project / "configs/phase01/active_holdout.json"
        active = json.loads(path.read_bytes()); active["membership_sha256"] = self.pin
        path.write_bytes(canonical(active))
        with self.assertRaises(PipelineError):
            self.process()
        self.assertFalse(self.output.exists())

    def test_missing_official_checkpoint_is_local_error_not_empty_train(self):
        self.setup_project()
        self.save()
        self.official_path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.process()
        self.assertFalse(self.output.exists())

    def test_trial_replay_keeps_its_pinned_quota_after_project_target_changes(self):
        self.setup_project()
        self.save()
        report = self.process()
        before = {p: p.read_bytes() for p in self.output.glob("*.json")}
        config = self.project / "configs/phase01/policy.json"
        policy = json.loads(config.read_bytes())
        policy["targets"]["train"] = groups(24000, 24000, 24000)
        config.write_bytes(canonical(policy))
        self.assertEqual(self.process(), report)
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.glob("*.json")})
        self.assertEqual(report["scope"]["targets"], groups(3000, 3000, 3000))


