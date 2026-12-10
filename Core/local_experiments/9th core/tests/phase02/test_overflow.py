"""Replay AMP bằng GradScaler CPU thật; không EnViT5, autocast FP16 hoặc CUDA."""

from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, PropertyMock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

import torch
from core9.phase01.storage import PipelineError, canonical
from core9.phase02.synthetic import make_fixture_runner
from core9.phase02.torch_engine import TorchEngine, load_tensors


def inject_overflow(runner, *, persistent=False, tail_only=False, after_update=0):
    """Loss hữu hạn; hook đưa Inf vào gradient để AMP CPU phát hiện thật."""
    def hook(gradient):
        target = ((not tail_only or runner.cursor == len(runner.examples) - 1)
                  and runner.state['optimizer_step'] >= after_update)
        if target and (persistent or runner.engine.scaler.get_scale() > 32):
            return gradient * float('inf')
        return gradient
    runner.engine.model.b.register_hook(hook)


class OverflowTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / 'tests/.synthetic_runs'
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='overflow-', dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = json.loads((ROOT / 'configs/phase02/synthetic-runner.json').read_text())
        self.settings.update(epochs=1, checkpoint_updates=100)

    def runner(self, name, *, scale=128, **kwargs):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        return make_fixture_runner(folder, self.settings,
            scaler=torch.amp.GradScaler('cpu', init_scale=scale, growth_interval=1000),
            console=io.StringIO(), **kwargs)

    def events(self, name):
        return [json.loads(line) for f in (self.root / name / 'events').glob('*.jsonl')
                for line in f.read_text().splitlines()]

    def equal(self, a, b):
        if isinstance(a, torch.Tensor):
            self.assertTrue(torch.equal(a, b))
        elif isinstance(a, dict):
            self.assertEqual(a.keys(), b.keys())
            for k in a: self.equal(a[k], b[k])
        elif isinstance(a, (list, tuple)):
            self.assertEqual(len(a), len(b))
            for x, y in zip(a, b): self.equal(x, y)
        else:
            self.assertEqual(a, b)

    def compare(self, a, b):
        for role in ('adapter_weights', 'optimizer', 'scheduler', 'scaler', 'rng'):
            self.equal(load_tensors(a.engine.capture()[role]), load_tensors(b.engine.capture()[role]))

    def test_real_scaler_replays_same_group_rng_and_never_counts_skipped_step(self):
        control = self.runner('control', scale=32); control.run()
        replay = self.runner('replay'); inject_overflow(replay)
        result = replay.run()
        self.compare(control, replay)
        self.assertEqual((result['micro_batches'], result['optimizer_step']), (8, 4))
        self.assertEqual(result['amp_overflow_count'], 2)
        self.assertEqual(result['amp_discarded_micro_batches'], 4)
        failures = [e for e in self.events('replay') if e['event'] == 'amp_overflow_retry']
        self.assertEqual([(e['old_scale'], e['new_scale']) for e in failures], [(128, 64), (64, 32)])
        self.assertEqual(failures[0]['discarded_sample_ids'], failures[1]['discarded_sample_ids'])
        self.assertTrue(all(e['state']['optimizer_step'] == 0 and e['state']['micro_batches'] == 0
                            and e['state']['accumulation_step'] == 0 for e in failures))
        committed = [e for e in self.events('replay') if e['event'] == 'micro_batch' and e['update_committed']]
        self.assertEqual(len(committed), 4)
        covered, pending = [], []
        for event in self.events('replay'):
            if event['event'] == 'micro_batch':
                pending.append(event['sample_id'])
                if event['update_committed']:
                    covered.extend(pending); pending = []
            elif event['event'] == 'amp_overflow_retry':
                # Micro cuối phát hiện lỗi ở update nên chưa emit micro_batch;
                # event rollback chứa đủ nhóm, kể cả micro cuối đó.
                self.assertEqual(pending, event['discarded_sample_ids'][:-1]); pending = []
        expected = [e['sample_id'] for e in self.events('control') if e['event'] == 'micro_batch']
        self.assertEqual(covered, expected)
        self.assertEqual(len(set(covered)), 8)

    def test_pause_after_overflow_saves_lower_scale_and_resumes_exactly(self):
        full = self.runner('full'); inject_overflow(full); full.run()
        first = self.runner('pause', observer=lambda r, s: r.pause() if s['micro_batches'] == 1 else None)
        inject_overflow(first); result = first.run()
        self.assertEqual((result['status'], result['optimizer_step'], result['micro_batches']), ('paused', 0, 0))
        pointer, _, files = first.store.load_latest()
        self.assertEqual(load_tensors(files['scaler'])['scale'], 64)
        self.assertTrue(all(p.grad is None for p in first.engine.model.parameters()))
        old = {p: p.read_bytes() for p in first.workspace.path(pointer['ref']).iterdir()}
        resumed = self.runner('pause'); inject_overflow(resumed); final = resumed.run(resume=True)
        self.compare(full, resumed)
        self.assertEqual(final['amp_overflow_count'], 2)
        for p, data in old.items(): self.assertEqual(p.read_bytes(), data)

    def test_legacy_checkpoint_requires_no_repin_or_rewrite(self):
        full = self.runner('full-legacy'); inject_overflow(full, after_update=1); full.run()
        first = self.runner('legacy', observer=lambda r, s: r.pause() if s['micro_batches'] == 1 else None)
        with patch.object(TorchEngine, 'overflow_policy', new_callable=PropertyMock, return_value=None):
            first.run()
        pointer, _, files = first.store.load_latest()
        self.assertNotIn('amp_overflow_policy', json.loads(files['progress']))
        original_run = first.workspace.path('run.json').read_bytes()
        old = {p: p.read_bytes() for p in first.workspace.path(pointer['ref']).iterdir()}
        resumed = self.runner('legacy'); inject_overflow(resumed, after_update=1); result = resumed.run(resume=True)
        self.compare(full, resumed)
        self.assertEqual(result['amp_overflow_policy']['version'], 'amp-replay-v1')
        transition = [e for e in self.events('legacy') if e['event'] == 'amp_policy'][0]
        self.assertEqual(transition['previous_policy'], 'strict-v1')
        self.assertEqual(first.workspace.path('run.json').read_bytes(), original_run)
        for p, data in old.items(): self.assertEqual(p.read_bytes(), data)

    def test_tail_accumulation_replayed_without_drop_or_extra_update(self):
        samples = [{'sample_id': f'synthetic-tail-{i}', 'x': [i/5, .2], 'y': [i/5]} for i in range(5)]
        control = self.runner('tail-control', scale=32, examples=samples); control.run()
        replay = self.runner('tail', examples=samples); inject_overflow(replay, tail_only=True)
        # Cố định thứ tự để nhóm tail có một mẫu; hook dùng cursor, không phụ thuộc ID.
        result = replay.run()
        self.assertEqual((result['micro_batches'], result['optimizer_step']), (5, 3))
        self.assertEqual(result['amp_discarded_micro_batches'], 2)
        for role in ('adapter_weights', 'optimizer', 'scheduler', 'rng'):
            self.equal(load_tensors(control.engine.capture()[role]), load_tensors(replay.engine.capture()[role]))
        self.assertEqual(replay.engine.scaler.get_scale(), 32)
        self.assertEqual(replay.engine.scaler.state_dict()['_growth_tracker'], 1)

    def test_retry_limit_stops_and_preserves_latest_weights_optimizer_and_scheduler(self):
        replay = self.runner('exhausted'); inject_overflow(replay, persistent=True)
        initial = deepcopy(replay.engine.model.state_dict())
        with self.assertRaisesRegex(PipelineError, 'vượt giới hạn'):
            replay.run()
        _, manifest, files = replay.store.load_latest()
        self.assertEqual(manifest['cursor']['optimizer_step'], 0)
        self.assertEqual(replay.state['amp_overflow_count'], 5)
        self.assertEqual(replay.engine.scheduler.last_epoch, 0)
        self.equal(initial, replay.engine.model.state_dict())
        self.assertEqual(load_tensors(files['scaler'])['scale'], 128)
        self.assertEqual(self.events('exhausted')[-1]['event'], 'failed')
        self.assertFalse(any(e['event'] == 'micro_batch' and e['update_committed'] for e in self.events('exhausted')))

    def test_scale_floor_stops_before_unbounded_retries(self):
        replay = self.runner('floor', scale=1); inject_overflow(replay, persistent=True)
        with self.assertRaisesRegex(PipelineError, 'vượt giới hạn'):
            replay.run()
        self.assertEqual(replay.state['amp_overflow_count'], 1)
        self.assertEqual(replay.store.load_latest()[1]['cursor']['optimizer_step'], 0)

    def test_nonfinite_loss_and_oom_remain_fatal_without_retry(self):
        for name, error in [('oom', RuntimeError('SYNTHETIC OOM')), ('io', OSError('SYNTHETIC I/O'))]:
            runner = self.runner(name)
            def fail(model, sample): raise error
            runner.engine.loss_fn = fail
            with self.assertRaises(type(error)): runner.run()
            self.assertEqual(runner.state['amp_overflow_count'], 0)
            self.assertEqual(runner.store.load_latest()[1]['cursor']['optimizer_step'], 0)
        runner = self.runner('nan-loss')
        runner.engine.loss_fn = lambda m, s: m.b.sum() * float('nan')
        with self.assertRaisesRegex(PipelineError, 'Non-finite loss'): runner.run()
        self.assertEqual(runner.state['amp_overflow_count'], 0)

    def test_scaler_must_actually_backoff_and_io_after_recovery_is_terminal(self):
        runner = self.runner('bad-scaler'); inject_overflow(runner)
        with patch.object(runner.engine.scaler, 'update'), self.assertRaisesRegex(PipelineError, 'không giảm scale'):
            runner.run()
        self.assertEqual(runner.store.load_latest()[1]['cursor']['optimizer_step'], 0)

    def test_pause_resume_cannot_reset_retry_budget_for_same_update(self):
        for attempt in range(1, 5):
            runner = self.runner('bounded-pause', observer=lambda r, s: r.pause() if s['micro_batches'] == 1 else None)
            inject_overflow(runner, persistent=True)
            result = runner.run(resume=attempt > 1)
            self.assertEqual((result['status'], result['amp_update_retries']), ('paused', attempt))
        pointer = runner.workspace.path('latest.json').read_bytes()
        resumed = self.runner('bounded-pause'); inject_overflow(resumed, persistent=True)
        with self.assertRaisesRegex(PipelineError, 'vượt giới hạn'):
            resumed.run(resume=True)
        self.assertEqual(resumed.workspace.path('latest.json').read_bytes(), pointer)
        self.assertEqual(resumed.state['amp_overflow_count'], 5)

    def test_resume_refuses_missing_changed_or_invalid_policy_state(self):
        for name in ('missing', 'version', 'budget'):
            first = self.runner('policy-' + name,
                                observer=lambda r, s: r.pause() if s['micro_batches'] == 1 else None)
            first.run()
            _, manifest, files = first.store.load_latest()
            progress = json.loads(files['progress'])
            if name == 'missing': del progress['amp_update_retries']
            elif name == 'version': progress['amp_overflow_policy']['version'] = 'invalid'
            else: progress['amp_update_retries'] = 5
            files['progress'] = canonical(progress)
            first.store.save(files, manifest['cursor'])  # Fixture only, không checkpoint thật.
            before = first.workspace.path('status.json').read_bytes()
            resumed = self.runner('policy-' + name)
            with self.subTest(name=name), self.assertRaisesRegex(PipelineError, 'AMP'):
                resumed.run(resume=True)
            self.assertEqual(resumed.workspace.path('status.json').read_bytes(), before)
        def fault(stage):
            if runner.state['optimizer_step'] and stage == 'before_latest': raise OSError('SYNTHETIC save failure')
        runner = self.runner('bad-save', save_fault=fault,
                             observer=lambda r, s: r.pause() if s['micro_batches'] == 3 else None)
        inject_overflow(runner)
        with self.assertRaisesRegex(OSError, 'save failure'): runner.run()
        self.assertEqual(runner.state['status'], 'failed')
        self.assertEqual(runner.store.load_latest()[1]['cursor']['optimizer_step'], 0)
        self.assertNotIn('paused', [e['event'] for e in self.events('bad-save')])

    def test_buffers_restored_before_replay(self):
        def with_buffer(name, scale):
            from core9.phase02.synthetic import TinyAdapter
            torch.random.default_generator.manual_seed(1234)
            model = TinyAdapter(); model.register_buffer('seen', torch.tensor(0))
            runner = self.runner(name, scale=scale, model=model)
            loss = runner.engine.loss_fn
            def counted(m, sample):
                m.seen.add_(1)
                return loss(m, sample)
            runner.engine.loss_fn = counted
            return runner
        control = with_buffer('buffer-control', 32); control.run()
        replay = with_buffer('buffer-replay', 128); inject_overflow(replay); replay.run()
        self.compare(control, replay)
        self.assertEqual(replay.engine.model.seen.item(), 8)

    def test_process_pause_and_crash_resume_replay_exact_states(self):
        full = self.runner('process-full'); inject_overflow(full); full.run()
        config = self.root / 'settings.json'; config.write_text(json.dumps(self.settings))
        for mode in ('pause', 'crash'):
            folder = self.root / ('process-' + mode); folder.mkdir()
            def worker(action):
                return subprocess.run([sys.executable, '-B', __file__, '--worker', str(folder), str(config), action],
                                      capture_output=True, text=True, timeout=45)
            first = worker(mode)
            self.assertEqual(first.returncode, 0 if mode == 'pause' else 17, first.stderr)
            second = worker('resume'); self.assertEqual(second.returncode, 0, second.stderr)
            restored = self.runner('process-' + mode); inject_overflow(restored); restored.run(resume=True)
            self.compare(full, restored)


def worker():
    import os
    folder, config, mode = sys.argv[2:]
    def observer(r, s):
        if mode == 'pause' and s['micro_batches'] == 1: r.pause()
        if mode == 'crash' and s['amp_overflow_count'] == 1: os._exit(17)
    runner = make_fixture_runner(Path(folder), json.loads(Path(config).read_text()),
        scaler=torch.amp.GradScaler('cpu', init_scale=128, growth_interval=1000),
        console=io.StringIO(), observer=observer)
    inject_overflow(runner)
    print(json.dumps(runner.run(resume=mode == 'resume')))


if __name__ == '__main__':
    if '--worker' in sys.argv: worker()
    else: unittest.main()
