"""Train/runtime/thời gian bằng fixture độc lập; không gọi model thật."""

from copy import deepcopy
import json
import hashlib
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT, ai_pair, groups
from core9.phase01.contracts import GROUPS
from core9.phase01.generation import (approve_pilot, clock_active, create_run, elapsed_seconds,
    load_run, prepare_batch, progress, request_payload)
from core9.phase01.holdout import lock_holdout
from core9.phase01.processing import process_batch
from core9.phase01.storage import PipelineError, SyntheticWorkspace, canonical, checked_document
from core9.phase01.train_runtime import (MODEL, RuntimeUnavailable, TrainWorkspace, accept_chat_response,
    mark_chat_sent, pause_chat, prepare_chat_batch, process_received_response, train_report)


class TimedTests(FixtureCase):
    def boot_timed(self, *, max_batches=4, pilot_batches=None):
        self.holdout = lock_holdout(self.select(), self.ws.root / "holdout.json", workspace=self.ws)
        self.targets = groups(10, 10, 10)
        self.ref = create_run(self.holdout, self.targets, max_batches=max_batches,
            batch_pair_limit=3, request_byte_limit=16384, active_seconds_limit=10,
            pilot_batches=pilot_batches, workspace=self.ws)

    def test_active_time_survives_resume_and_excludes_review_pause(self):
        self.boot_timed()
        with patch("core9.phase01.generation.time.time", return_value=100):
            clock_active(True, workspace=self.ws)
            first = self.request()
        with patch("core9.phase01.generation.time.time", return_value=101):
            self.process(first, [ai_pair()])
        clock_active(False, now=103, workspace=self.ws)
        self.ws = SyntheticWorkspace(self.ws.root)
        self.assertEqual(elapsed_seconds(load_run(self.ws), now=10000), 3)
        with patch("core9.phase01.generation.time.time", return_value=10000):
            clock_active(True, workspace=self.ws)
            pending = self.request("batch2")
        raw = self.response(pending, [ai_pair("SYNTHETIC next", "GIẢ LẬP kế tiếp")])
        with patch("core9.phase01.generation.time.time", return_value=10007):
            with self.assertRaises(PipelineError):
                request_payload(pending, workspace=self.ws)
            with self.assertRaises(PipelineError):
                process_batch(pending, raw, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
            self.assertEqual(progress(workspace=self.ws)["stop_reason"], "time_budget")
            clock_active(False, workspace=self.ws)
        state = load_run(self.ws)
        self.assertEqual(state["clock"], {"used_seconds": 10, "active_since": None})
        self.assertEqual(len(state["accepted"]), 1)
        self.assertEqual(state["jobs"]["batch2"]["status"], "pending")
        self.assertIsNone(state["jobs"]["batch2"]["counts"])
        self.assertTrue(raw.exists())
        with self.assertRaises(PipelineError):
            clock_active(True, now=10008, workspace=self.ws)

    def test_clock_backwards_stops_without_reset(self):
        self.boot_timed()
        clock_active(True, now=100, workspace=self.ws)
        before = self.ref.read_bytes()
        with self.assertRaises(PipelineError):
            clock_active(False, now=99, workspace=self.ws)
        self.assertEqual(before, self.ref.read_bytes())

    def test_pilot_review_gate_does_not_reset_batch_or_time_budget(self):
        self.boot_timed(pilot_batches=2)
        with patch("core9.phase01.generation.time.time", return_value=100):
            clock_active(True, workspace=self.ws)
            for i in range(2):
                request = self.request(f"pilot-{i}")
                self.process(request, [ai_pair(f"SYNTHETIC pilot {i}", f"GIẢ LẬP lượt {i}")])
            self.assertEqual(progress(workspace=self.ws)["stop_reason"], "pilot_review")
            with self.assertRaises(PipelineError):
                self.request("too-early")
            clock_active(False, workspace=self.ws)
        approve_pilot("Side chat GIẢ LẬP đã kiểm đạt", workspace=self.ws)
        with patch("core9.phase01.generation.time.time", return_value=1000):
            clock_active(True, workspace=self.ws)
            self.request("after-review")
        state = load_run(self.ws)
        self.assertEqual(len(state["jobs"]), 3)
        self.assertEqual(state["limits"]["max_batches"], 4)
        self.assertEqual(state["limits"]["active_seconds_limit"], 10)
        self.assertEqual(state["clock"]["used_seconds"], 0)



OBSERVATION = {**MODEL, "source": "codex_app_ui", "session": "FIXTURE SIDE CHAT ONLY",
               "model_label": "GPT-6 Luna Light", "effort_position": 1}


class TrainRuntimeTests(FixtureCase):
    def test_pending_active_lock_blocks_before_opening_actions(self):
        project, pin = self.fake_project()
        path = project / "configs/phase01/active_holdout.json"
        path.write_bytes(canonical({"schema_version": 1, "status": "pending", "membership_ref": None, "membership_sha256": None}))
        before = path.read_bytes()
        with patch("core9.phase01.train_runtime._set_actions", side_effect=AssertionError("Must not open actions")):
            with self.assertRaises(RuntimeUnavailable): prepare_chat_batch(project, OBSERVATION, execute=True)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((project / "jobs/phase01/train-run").exists())

    def test_active_binding_with_insufficient_actual_quota_cannot_start_train(self):
        project, pin = self.fake_project()
        path = project / "configs/phase01/policy.json"
        policy = json.loads(path.read_bytes()); policy["targets"]["validation"]["general"] = 2
        path.write_bytes(canonical(policy))
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            with self.assertRaises(PipelineError): prepare_chat_batch(project, OBSERVATION, execute=True)
        self.assertFalse((project / "jobs/phase01/train-run").exists())

    def fake_project(self, *, max_batches=300):
        project = self.ws.root / "layout/9th core"
        directory = project / "configs/phase01"
        directory.mkdir(parents=True)
        for name in ("project.toml", "generation.json", "holdout.json", "policy.json"):
            (directory / name).write_bytes((ROOT / "configs/phase01" / name).read_bytes())
        generation = json.loads((directory / "generation.json").read_text(encoding="utf-8"))
        generation["max_batches"] = max_batches
        (directory / "generation.json").write_bytes(canonical(generation))
        policy = json.loads((directory / "policy.json").read_bytes())
        policy["targets"]["train"] = groups(3000, 3000, 3000)
        (directory / "policy.json").write_bytes(canonical(policy))
        binding = lock_holdout(self.select(), project / "data/holdout/lock.json", workspace=self.ws)
        active_path = project / "data/holdout/active-lock.json"
        active_path.write_bytes((project / "data/holdout/lock.json").read_bytes())
        (directory / "active_holdout.json").write_bytes(canonical({"schema_version": 1, "status": "ready",
            "membership_ref": "data/holdout/active-lock.json", "membership_sha256": binding.membership_sha256}))
        policy["targets"].update(validation=groups(1), test=groups(1))
        (directory / "policy.json").write_bytes(canonical(policy))
        return project, binding.membership_sha256

    def receive_fixture(self, project, prepared, *, kind="valid"):
        mark_chat_sent(project, prepared["batch_id"], OBSERVATION, execute=True)
        payload = prepared["payload"]
        raw = b"bad JSON" if kind == "contract" else canonical({"batch_id": payload["batch_id"], "pairs": [] if kind == "empty" else [
            ai_pair("SYNTHETIC " + payload["batch_id"], "GIẢ LẬP " + payload["batch_id"], payload["group"])]})
        path = Path(prepared["response_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        captured = accept_chat_response(project, prepared["batch_id"], OBSERVATION,
            response_sha256=hashlib.sha256(raw).hexdigest(), execute=True)
        self.assertEqual(captured["jobs"][prepared["batch_id"]]["status"], "pending")
        self.assertIsNone(captured["jobs"][prepared["batch_id"]]["counts"])
        self.assertFalse(captured["clock_active"])
        return process_received_response(project, prepared["batch_id"], OBSERVATION, execute=True)

    def test_three_groups_ui_pilot_gate_and_readonly_report(self):
        project, pin = self.fake_project()
        before = (project / "data/holdout/lock.json").read_bytes()
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            selected = []
            for _ in range(3):
                prepared = prepare_chat_batch(project, OBSERVATION, execute=True)
                self.assertEqual(set(prepared["payload"]), {"batch_id", "group", "requested_pairs", "rubric"})
                self.assertEqual(prepared["payload"]["requested_pairs"], 50)
                selected.append(prepared["payload"]["group"])
                report = self.receive_fixture(project, prepared)
            self.assertEqual(selected, list(GROUPS))
            self.assertEqual(report["clean_by_group"], groups(1, 1, 1))
            self.assertEqual(report["stop_reason"], "pilot_review")
            self.assertFalse(report["clock_active"])
            checkpoint = project / "jobs/phase01/train-run/state.json"
            bytes_before = checkpoint.read_bytes()
            raw = Path(prepared["response_path"]).read_bytes()
            replay = accept_chat_response(project, prepared["batch_id"], OBSERVATION,
                response_sha256=hashlib.sha256(raw).hexdigest(), execute=True)
            self.assertEqual(replay, report)
            self.assertEqual(checkpoint.read_bytes(), bytes_before)
            from core9.phase01.configuration import load_scaffold
            config = load_scaffold(project)
            self.assertFalse(any(config.project["actions"].values()))
            self.assertFalse(config.generation["dispatch_enabled"])
            again = prepare_chat_batch(project, OBSERVATION, execute=True)
            self.assertFalse(again["ready"])
            self.assertEqual(again["report"]["batches_used"], 3)
            self.assertEqual(train_report(project)["batches_remaining"], 297)
            ws = TrainWorkspace(project, read_only=True)
            with self.assertRaises(ValueError):
                ws.path("../../outside")
            with self.assertRaises(PipelineError):
                with ws.writer():
                    pass
        self.assertEqual((project / "data/holdout/lock.json").read_bytes(), before)

    def test_local_commit_error_keeps_pending_raw_and_resumes_without_resend(self):
        project, pin = self.fake_project(max_batches=1)
        original = TrainWorkspace.write
        def failed(ws, path, value, **kwargs):
            if any(j["status"] == "committed" for j in value.get("jobs", {}).values()):
                raise PermissionError("FIXTURE commit denied")
            return original(ws, path, value, **kwargs)
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            prepared = prepare_chat_batch(project, OBSERVATION, execute=True)
            with patch.object(TrainWorkspace, "write", failed), self.assertRaises(PermissionError):
                self.receive_fixture(project, prepared)
            report = train_report(project)
            self.assertEqual(report["clean_by_group"], groups())
            self.assertEqual(report["jobs"][prepared["batch_id"]]["status"], "pending")
            with self.assertRaises(RuntimeUnavailable):
                prepare_chat_batch(project, OBSERVATION, execute=True)
            raw = Path(prepared["response_path"]).read_bytes()
            report = accept_chat_response(project, prepared["batch_id"], OBSERVATION,
                response_sha256=hashlib.sha256(raw).hexdigest(), execute=True)
            report = process_received_response(project, prepared["batch_id"], OBSERVATION, execute=True)
            self.assertEqual(report["batches_used"], 1)
            self.assertEqual(report["clean_by_group"], groups(1))
            self.assertEqual(report["stop_reason"], "batch_budget")

    def test_bad_observation_stops_before_io(self):
        for key, value in (("model", "gpt-6.1-sol"), ("session", ""), ("source", "config"), ("effort", "high")):
            observation = dict(OBSERVATION)
            observation[key] = value
            with self.subTest(key=key), patch.object(Path, "read_text", side_effect=AssertionError("No I/O")), patch.object(Path, "mkdir", side_effect=AssertionError("No job")):
                with self.assertRaises(RuntimeUnavailable):
                    prepare_chat_batch(ROOT, observation, execute=True)

    def test_target_and_raw_binding_do_not_follow_response(self):
        project, pin = self.fake_project()
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            prepared = prepare_chat_batch(project, OBSERVATION, execute=True)
            path = Path(prepared["response_path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(canonical({"batch_id": "other-target", "pairs": []}))
            with self.assertRaises(PipelineError):
                accept_chat_response(project, prepared["batch_id"], OBSERVATION, response_sha256="0" * 64, execute=True)
            report = train_report(project)
            self.assertEqual(report["batches_used"], 1)
            self.assertEqual(report["jobs"][prepared["batch_id"]]["status"], "pending")
            raw = path.read_bytes()
            report = accept_chat_response(project, prepared["batch_id"], OBSERVATION,
                response_sha256=hashlib.sha256(raw).hexdigest(), execute=True)
            report = process_received_response(project, prepared["batch_id"], OBSERVATION, execute=True)
            self.assertEqual(report["stop_reason"], "ai_batch_error")
            self.assertEqual(report["jobs"][prepared["batch_id"]]["status"], "discarded")

    def test_zero_progress_stops_before_second_batch(self):
        project, pin = self.fake_project()
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            prepared = prepare_chat_batch(project, OBSERVATION, execute=True)
            report = self.receive_fixture(project, prepared, kind="empty")
            self.assertEqual(report["stop_reason"], "zero_progress")
            self.assertEqual(report["batches_used"], 1)
            self.assertEqual(report["jobs"][prepared["batch_id"]]["counts"]["generated"], 0)
            self.assertFalse(prepare_chat_batch(project, OBSERVATION, execute=True)["ready"])

    def test_old_stopped_run_remains_readable_but_cannot_be_repurposed_for_new_quota(self):
        project, pin = self.fake_project()
        with patch("core9.phase01.train_runtime.LOCK_SHA", pin):
            prepared = prepare_chat_batch(project, OBSERVATION, execute=True)
            report = self.receive_fixture(project, prepared, kind="empty")
            checkpoint = project / "jobs/phase01/train-run/state.json"
            before = checkpoint.read_bytes()
            config = project / "configs/phase01/policy.json"
            policy = json.loads(config.read_bytes())
            policy["targets"]["train"] = groups(24000, 24000, 24000)
            config.write_bytes(canonical(policy))
            self.assertEqual(train_report(project), report)
            with self.assertRaises(PipelineError):
                prepare_chat_batch(project, OBSERVATION, execute=True)
            self.assertEqual(checkpoint.read_bytes(), before)
            from core9.phase01.configuration import load_scaffold
            current = load_scaffold(project)
            self.assertFalse(any(current.project["actions"].values()))
            self.assertFalse(current.generation["dispatch_enabled"])


if __name__ == "__main__":
    unittest.main()
