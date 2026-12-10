"""Real CPU updates and on-disk checkpoints, with synthetic data only."""

from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import torch

from core9.phase01.storage import PipelineError, SyntheticWorkspace, canonical
from core9.phase02 import checkpoint
from core9.phase02.cli import main
from core9.phase02.runner import request_pause
from core9.phase02.synthetic import make_fixture_runner
from core9.phase02.torch_engine import load_tensors


class FakeClock:
    def __init__(self):
        self.now = 1000.0
    def time(self):
        return self.now
    def monotonic(self):
        return self.now


class Phase02RunnerTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((ROOT / "configs/phase02/synthetic-runner.json").read_text(encoding="utf-8"))
        base = ROOT / "tests/.synthetic_runs"
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="runner-", dir=base)
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)

    def root(self, name):
        root = self.project / name
        root.mkdir(exist_ok=True)
        return root

    def runner(self, name, **options):
        options.setdefault("console", io.StringIO())
        return make_fixture_runner(self.root(name), self.settings, **options)

    def events(self, name):
        return [json.loads(line) for path in (self.project / name / "events").glob('*.jsonl')
                for line in path.read_text(encoding="utf-8").splitlines()]

    def ids(self, name):
        rows = sorted((e for e in self.events(name) if e["event"] == "micro_batch"),
                      key=lambda e: e["state"]["micro_batches"])
        return [e["sample_id"] for e in rows]

    def assert_tree_equal(self, first, second):
        if isinstance(first, torch.Tensor):
            self.assertTrue(torch.equal(first, second))
        elif isinstance(first, dict):
            self.assertEqual(first.keys(), second.keys())
            for key in first:
                self.assert_tree_equal(first[key], second[key])
        elif isinstance(first, (tuple, list)):
            self.assertEqual(len(first), len(second))
            for a, b in zip(first, second):
                self.assert_tree_equal(a, b)
        else:
            self.assertEqual(first, second)

    def compare_engines(self, a, b):
        for key in ("adapter_weights", "optimizer", "scheduler", "scaler", "rng"):
            self.assert_tree_equal(load_tensors(a.engine.capture()[key]), load_tensors(b.engine.capture()[key]))

    def test_continuous_equals_pause_new_instance_resume_and_exact_coverage(self):
        continuous = self.runner("continuous")
        before = deepcopy(continuous.engine.model.state_dict())
        full = continuous.run()
        def pause(runner, state):
            if state["micro_batches"] == 1:
                runner.pause()
        first = self.runner("resumed", observer=pause)
        paused = first.run()
        self.assertEqual(paused["status"], "paused")
        self.assertEqual(paused["micro_batches"], 2)
        self.assertEqual(paused["accumulation_step"], 0)
        self.assertTrue(all(p.grad is None for p in first.engine.model.parameters()))
        continued = self.runner("resumed")
        final = continued.run(resume=True)
        self.assertEqual(final["micro_batches"], full["micro_batches"])
        self.assertEqual(final["optimizer_step"], full["optimizer_step"])
        self.assertEqual(final["lr"], full["lr"])
        self.assertEqual(self.ids("continuous"), self.ids("resumed"))
        self.assertEqual(len(self.ids("resumed")), 16)
        self.compare_engines(continuous, continued)
        self.assertTrue(torch.equal(before["base"], continuous.engine.model.base))
        self.assertFalse(torch.equal(before["b"], continuous.engine.model.b))

    def test_external_pause_request_and_paused_only_after_checkpoint_commit(self):
        observed = []
        def observer(runner, state):
            on_disk = json.loads((runner.workspace.root / "status.json").read_text())
            self.assertEqual(on_disk["micro_batches"], state["micro_batches"])
            if state["micro_batches"] == 1:
                result = request_pause(runner.workspace.root)
                self.assertFalse(result["paused"])
            observed.append(state["micro_batches"])
        runner = self.runner("external", observer=observer)
        result = runner.run()
        pointer, manifest, _ = runner.store.load_latest()
        self.assertEqual(observed, [1, 2])
        self.assertEqual(manifest["cursor"]["optimizer_step"], 1)
        self.assertEqual(pointer, result["last_checkpoint"])
        self.assertEqual(self.events("external")[-1]["event"], "paused")
        self.runner("external").run(resume=True)  # Handled request is not replayed.

    def test_ctrl_c_first_request_pauses_at_update_boundary(self):
        def observer(runner, state):
            if state["micro_batches"] == 1:
                signal.raise_signal(signal.SIGINT)
        result = self.runner("interrupt", observer=observer).run()
        self.assertEqual((result["status"], result["micro_batches"]), ("paused", 2))

    def test_progress_metrics_real_status_live_and_pause_time_excluded(self):
        clock = FakeClock()
        def first_observer(runner, state):
            clock.now += 2
            if state["micro_batches"] == 1:
                runner.pause()
        result = self.runner("timed", observer=first_observer, clock=clock).run()
        clock.now += 1000
        def second_observer(runner, state):
            clock.now += 2
        resumed = self.runner("timed", observer=second_observer, clock=clock).run(resume=True)
        self.assertEqual(result["active_seconds"], 4)
        self.assertEqual(resumed["active_seconds"], 32)
        self.assertEqual(resumed["paused_seconds"], 1000)
        self.assertEqual(resumed["examples_per_second"], 0.5)
        self.assertEqual(resumed["eta_seconds_estimate"], 0)
        self.assertTrue(all(value is None for value in resumed["memory"].values()))
        events = self.events("timed")
        self.assertEqual(sum(e["event"] == "micro_batch" for e in events), 16)
        self.assertTrue(any(e["event"] == "update_summary" for e in events))

    def test_nonfinite_loss_stops_without_saving_suspect_state(self):
        runner = self.runner("nan")
        normal = runner.engine.loss_fn
        runner.engine.loss_fn = lambda model, sample: normal(model, sample) * float('nan')
        with self.assertRaisesRegex(PipelineError, "Non-finite loss"):
            runner.run()
        _, manifest, _ = runner.store.load_latest()
        self.assertEqual(manifest["cursor"]["optimizer_step"], 0)
        self.assertEqual(self.events("nan")[-1]["state"]["status"], "failed")
        with self.assertRaisesRegex(PipelineError, "new runner"):
            runner.run(resume=True)

    def test_nonfinite_gradient_stops_before_optimizer_update(self):
        runner = self.runner("gradient")
        runner.engine.model.b.register_hook(lambda grad: grad * float('inf'))
        with self.assertRaisesRegex(PipelineError, "Non-finite gradient"):
            runner.run()
        _, manifest, _ = runner.store.load_latest()
        self.assertEqual(manifest["cursor"]["optimizer_step"], 0)

    def test_nonfinite_weight_after_update_never_becomes_checkpoint(self):
        runner = self.runner("weights")
        step = runner.engine.optimizer.step
        def corrupt(*args, **kwargs):
            result = step(*args, **kwargs)
            with torch.no_grad():
                runner.engine.model.b.fill_(float('inf'))
            return result
        runner.engine.optimizer.step = corrupt
        with self.assertRaisesRegex(PipelineError, "Non-finite weights"):
            runner.run()
        self.assertEqual(runner.store.load_latest()[1]["cursor"]["optimizer_step"], 0)

    def test_simulated_oom_and_input_io_errors_stop(self):
        for name, error in (("oom", RuntimeError("SIMULATED OOM")), ("read", OSError("fixture read failed"))):
            runner = self.runner(name)
            def fail(model, sample):
                raise error
            runner.engine.loss_fn = fail
            with self.subTest(name=name), self.assertRaises(type(error)):
                runner.run()
            self.assertEqual(runner.state["status"], "failed")
            self.assertEqual(runner.store.load_latest()[1]["cursor"]["optimizer_step"], 0)

    def test_data_mutation_binding_stops_before_next_update(self):
        def mutate(runner, state):
            if state["micro_batches"] == 1:
                runner.examples[runner.order[runner.cursor]]["y"] = [999]
        runner = self.runner("mutation", observer=mutate)
        with self.assertRaisesRegex(PipelineError, "Example binding"):
            runner.run()
        self.assertEqual(runner.state["optimizer_step"], 0)
        before_start = self.runner("config-before-start")
        before_start.settings["epochs"] = 3
        with self.assertRaisesRegex(PipelineError, "binding changed"):
            before_start.run()
        self.assertFalse(before_start.workspace.path("latest.json").exists())
        def config_mutation(runner, state):
            if state["micro_batches"] == 2:
                runner.settings["seed"] += 1
                runner.pause()
        during = self.runner("config-before-save", observer=config_mutation)
        with self.assertRaisesRegex(PipelineError, "binding changed"):
            during.run()
        self.assertEqual(during.store.load_latest()[1]["cursor"]["optimizer_step"], 0)

    def test_checkpoint_faults_preserve_previous_latest_and_do_not_report_paused(self):
        for phase in ("after_file:optimizer", "before_publish", "before_latest"):
            saved = {}
            def fault(stage):
                if runner.state["optimizer_step"] == 1 and stage == phase:
                    saved["latest"] = runner.workspace.path("latest.json").read_bytes()
                    raise OSError("injected checkpoint fault")
            def pause(runner, state):
                if state["micro_batches"] == 1:
                    runner.pause()
            runner = self.runner("fault-" + phase.replace(':', '-'), observer=pause, save_fault=fault)
            with self.subTest(phase=phase), self.assertRaises(OSError):
                runner.run()
            self.assertEqual(runner.workspace.path("latest.json").read_bytes(), saved["latest"])
            self.assertEqual(runner.store.load_latest()[1]["cursor"]["optimizer_step"], 0)
            self.assertNotIn("paused", [e["event"] for e in self.events(runner.workspace.root.name)])

    def test_partial_file_write_and_status_io_failures_are_terminal(self):
        original = checkpoint.write_checked
        runner = self.runner("partial")
        def short_write(path, raw):
            if path.name == "optimizer.state" and runner.state["optimizer_step"] == 1:
                path.write_bytes(raw[:10])
                raise OSError("partial write")
            return original(path, raw)
        runner.observer = lambda r, state: r.pause() if state["micro_batches"] == 1 else None
        with patch.object(checkpoint, "write_checked", short_write), self.assertRaises(OSError):
            runner.run()
        self.assertEqual(runner.store.load_latest()[1]["cursor"]["optimizer_step"], 0)
        other = self.runner("status-error")
        from core9.phase02 import runner as runner_module
        atomic = runner_module.atomic_bytes
        def status_error(path, raw):
            if path.name == "status.json" and other.state["micro_batches"] >= 1:
                raise OSError("status disk error")
            return atomic(path, raw)
        with patch('core9.phase02.runner.atomic_bytes', status_error), self.assertRaises(OSError):
            other.run()
        self.assertEqual(other.state["status"], "failed")
        self.assertEqual(other.store.load_latest()[1]["cursor"]["optimizer_step"], 0)

    def test_cpu_scaler_state_is_restored_with_optimizer_and_weights(self):
        def scaler():
            return torch.amp.GradScaler("cpu", init_scale=128, growth_interval=2)
        full = self.runner("scaled-full", scaler=scaler())
        full.run()
        first = self.runner("scaled-resume", scaler=scaler(),
                            observer=lambda r, s: r.pause() if s["micro_batches"] == 3 else None)
        first.run()
        final = self.runner("scaled-resume", scaler=scaler())
        final.run(resume=True)
        self.compare_engines(full, final)
        self.assertGreater(final.engine.scaler.get_scale(), 128)

    def test_last_short_accumulation_group_and_epoch_boundary_resume(self):
        examples = [{"sample_id": f"synthetic-{i}", "x": [i/5, 0.2], "y": [i/5]} for i in range(5)]
        full = self.runner("odd-full", examples=examples)
        full.run()
        for cutoff in (3, 5):
            name = "odd-" + str(cutoff)
            first = self.runner(name, examples=examples,
                                observer=lambda r, s: r.pause() if s["micro_batches"] >= cutoff else None)
            paused = first.run()
            self.assertEqual(paused["micro_batches"], 4 if cutoff == 3 else 5)
            final = self.runner(name, examples=examples)
            final.run(resume=True)
            self.compare_engines(full, final)
            self.assertEqual(self.ids("odd-full"), self.ids(name))

    def test_cursor_missing_even_with_recomputed_fixture_hash_is_rejected(self):
        first = self.runner("missing-cursor", observer=lambda r, s: r.pause() if s["micro_batches"] == 1 else None)
        first.run()
        pointer, manifest, _ = first.store.load_latest()
        del manifest["cursor"]["next_sample_index"]
        raw = canonical(manifest)
        first.workspace.path(pointer["ref"] + '/manifest.json').write_bytes(raw)
        pointer["sha256"] = checkpoint.byte_hash(raw)
        first.workspace.path('latest.json').write_bytes(canonical(pointer))
        with self.assertRaisesRegex(PipelineError, "cursor"):
            self.runner("missing-cursor").run(resume=True)

    def test_orphan_checkpoint_and_torn_log_do_not_replace_committed_latest(self):
        first = self.runner("torn", observer=lambda r, s: r.pause() if s["micro_batches"] == 1 else None)
        first.run()
        parent = first.workspace.path("checkpoints/.pending-orphan")
        parent.mkdir()
        (parent/'optimizer.state').write_bytes(b'incomplete')
        log = next(first.workspace.path('events').glob('*.jsonl'))
        with log.open('ab') as handle:
            handle.write(b'{"torn":')
        old_bytes = log.read_bytes()
        resumed = self.runner("torn")
        result = resumed.run(resume=True)
        self.assertEqual(result["status"], "training_completed")
        self.assertEqual(log.read_bytes(), old_bytes)
        self.assertTrue((parent/'optimizer.state').exists())
        self.assertEqual(len(list(first.workspace.path('events').glob('*.jsonl'))), 2)
        pointer = json.loads(first.workspace.path('latest.json').read_bytes())
        pointer['ref'] += '/../.pending-orphan'
        first.workspace.path('latest.json').write_bytes(canonical(pointer))
        with self.assertRaisesRegex(PipelineError, 'published checkpoint'):
            self.runner('torn').run(resume=True)

    def test_atomic_latest_replace_failure_preserves_good_pointer(self):
        runner = self.runner("replace", observer=lambda r, s: r.pause() if s["micro_batches"] == 1 else None)
        import os
        replace = os.replace
        saved = {}
        def fail(source, target):
            if Path(target).name == 'latest.json' and runner.state['optimizer_step'] == 1:
                saved['latest'] = Path(target).read_bytes()
                raise OSError('injected latest commit failure')
            return replace(source, target)
        with patch.object(checkpoint.os, 'replace', fail), self.assertRaises(OSError):
            runner.run()
        self.assertEqual(runner.workspace.path('latest.json').read_bytes(), saved['latest'])
        self.assertEqual(runner.store.load_latest()[1]['cursor']['optimizer_step'], 0)

    def test_resume_wrong_config_data_or_model_refuses_without_overwriting_status(self):
        pause = lambda r, state: r.pause() if state["micro_batches"] == 1 else None
        original = self.runner("binding", observer=pause)
        original.run()
        before = original.workspace.path("status.json").read_bytes()
        examples = deepcopy(original.examples)
        examples[0]["x"][0] += 1
        data_runner = self.runner("binding", examples=examples)
        model_runner = self.runner("binding")
        model_runner.engine.identity["loss"] = "different-function"
        # Construct after changing the model recipe, so the binding must differ.
        from core9.phase02.runner import TrainingRunner
        model_runner = TrainingRunner(model_runner.workspace.root, model_runner.engine, original.examples,
                                      self.settings, console=io.StringIO())
        self.settings["seed"] += 1
        config_runner = self.runner("binding")
        for runner in (data_runner, model_runner, config_runner):
            with self.assertRaisesRegex(PipelineError, "binding mismatch"):
                runner.run(resume=True)
            self.assertEqual(original.workspace.path("status.json").read_bytes(), before)

    def test_resume_missing_optimizer_rng_or_corrupt_hash_refuses(self):
        for role in ("optimizer", "rng", "sampler"):
            name = "missing-" + role
            first = self.runner(name, observer=lambda r, s: r.pause() if s["micro_batches"] == 1 else None)
            first.run()
            pointer, manifest, _ = first.store.load_latest()
            path = first.workspace.path(pointer["ref"]) / manifest["files"][role]["ref"]
            path.unlink()
            with self.subTest(role=role), self.assertRaises(OSError):
                self.runner(name).run(resume=True)
        first = self.runner("bad-hash", observer=lambda r, s: r.pause() if s["micro_batches"] == 1 else None)
        first.run()
        pointer, manifest, _ = first.store.load_latest()
        path = first.workspace.path(pointer["ref"]) / manifest["files"]["optimizer"]["ref"]
        path.write_bytes(b"tampered")
        with self.assertRaisesRegex(PipelineError, "hash mismatch"):
            self.runner("bad-hash").run(resume=True)

    def test_second_writer_is_refused(self):
        root = self.root("writer")
        with checkpoint.writer_lock(SyntheticWorkspace(root)):
            with self.assertRaisesRegex(PipelineError, "Another writer"):
                self.runner("writer").run()
        self.assertFalse((root / 'run.json').exists())

    def worker(self, root, mode):
        config = self.project / "worker-config.json"
        config.write_bytes(canonical(self.settings))
        return subprocess.run([sys.executable, '-B', str(ROOT/'tests/phase02/worker.py'), str(root), str(config), mode],
                              capture_output=True, text=True, encoding='utf-8', timeout=45)

    def test_pause_and_resume_in_separate_processes_match_continuous_tensors(self):
        continuous = self.runner("process-continuous")
        continuous.run()
        root = self.root("process-resume")
        first = self.worker(root, 'pause')
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(json.loads(first.stdout)["status"], "paused")
        second = self.worker(root, 'resume')
        self.assertEqual(second.returncode, 0, second.stderr)
        restored = self.runner("process-resume")
        restored.run(resume=True)
        self.compare_engines(continuous, restored)
        self.assertEqual(self.ids("process-continuous"), self.ids("process-resume"))

    def test_hard_process_exit_releases_writer_and_rolls_back_to_committed_checkpoint(self):
        self.settings["checkpoint_updates"] = 1
        baseline = self.runner("crash-baseline")
        baseline.run()
        root = self.root("crash")
        crashed = self.worker(root, 'crash')
        self.assertEqual(crashed.returncode, 17, crashed.stderr)
        resumed = self.runner("crash")
        resumed.run(resume=True)
        record = next(e for e in self.events("crash") if e["event"] == "resumed")
        self.assertEqual(record["rollback"]["checkpoint_micro_batches"], 2)
        self.assertEqual(record["rollback"]["replayed_micro_batches"], 1)
        self.compare_engines(baseline, resumed)

    def test_synthetic_cli_scope_guard_precedes_model_or_config_reads(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["synthetic-run", "--workspace", str(ROOT), "--config", "missing-config.json"])
        self.assertEqual(code, 2)
        self.assertIn("synthetic", json.loads(output.getvalue())["error"])

    def test_synthetic_cli_runs_pause_and_resume_with_explicit_fixture_mode(self):
        root = self.root('cli')
        config = self.project / 'cli-config.json'
        config.write_bytes(canonical(self.settings))
        for command, extra, expected in (
                ('synthetic-run', ['--pause-after-micro', '1'], 'paused'),
                ('synthetic-resume', [], 'training_completed')):
            output = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                code = main([command, '--workspace', str(root), '--config', str(config), *extra])
            self.assertEqual(code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result['status'], expected)
            self.assertEqual(result['mode'], 'synthetic_cpu')
            self.assertFalse(result['teacher_trained'])


if __name__ == "__main__":
    unittest.main()
