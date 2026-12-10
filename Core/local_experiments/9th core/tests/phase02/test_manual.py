"""Ready theo trạng thái train; fixture CPU, không hỏi GPU hoặc mở corpus test."""

import importlib.util
import unittest
from unittest.mock import patch

import torch
from phase02 import test_completion as fixtures
from core9.phase01.storage import PipelineError, canonical
from core9.phase02 import manual
from core9.phase02.checkpoint import decode
from core9.phase02.local_model import verify_local_snapshot


@unittest.skipUnless(importlib.util.find_spec('peft'), 'Cần PEFT local; chỉ CPU')
class ManualReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f = fixtures.CompletionTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.f.config['runtime']['disk_budget_bytes'] = 1
        self.profile = {'run_id': self.f.ws.run_id}

    def ready(self):
        import core9.phase02.dataset as data
        records = data._records
        def guarded(*args, **kwargs):
            if args[2] == 'test': raise AssertionError('Ready opened test corpus')
            return records(*args, **kwargs)
        with patch.object(manual, 'profile', return_value=(self.profile, self.f.config, self.f.ws)), \
                patch.object(manual, 'verify_local_snapshot', side_effect=lambda *a: verify_local_snapshot(self.f.root, self.f.f.pin)), \
                patch.object(data, '_records', side_effect=guarded), \
                patch('torch.cuda.is_available', side_effect=AssertionError('GPU queried')), \
                patch('transformers.AutoModelForSeq2SeqLM.from_pretrained', side_effect=AssertionError('Model loaded')):
            return manual.readiness(self.f.root)

    def test_new_run_recommends_train(self):
        self.f.evaluate(self.f.f.new_model(), 'evaluation/validation/baseline/report.json', 'pretrained')
        result = self.ready()
        self.assertEqual(result['next_action'], 'train')
        self.assertFalse(result['existing_training_run']); self.assertFalse(result['training_completed'])

    def test_completed_run_does_not_recommend_resume_or_change_files(self):
        self.f.create_run()
        before = {p: p.read_bytes() for p in self.f.root.rglob('*') if p.is_file()}
        result = self.ready()
        self.assertEqual(result['training_status'], 'training_completed')
        self.assertTrue(result['training_completed']); self.assertIsNone(result['next_action'])
        self.assertFalse(result['automatic_next_action']); self.assertFalse(result['gpu_queried'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.f.root.rglob('*') if p.is_file()})

    def test_paused_run_keeps_resume_recommendation(self):
        self.f.create_run()
        path = self.f.ws.path('status.json'); state = decode(path.read_bytes())
        state.update(status='paused', teacher_trained=False); path.write_bytes(canonical(state))
        result = self.ready()
        self.assertEqual(result['next_action'], 'resume'); self.assertFalse(result['training_completed'])

    def test_inconsistent_completed_counters_and_wrong_run_are_rejected(self):
        self.f.create_run()
        path = self.f.ws.path('status.json'); original = decode(path.read_bytes())
        state = {**original, 'optimizer_step': original['optimizer_step'] - 1}
        path.write_bytes(canonical(state))
        with self.assertRaisesRegex(PipelineError, 'counters'): self.ready()
        state = {**original, 'binding': {**original['binding'], 'run_id': 'other'}}
        path.write_bytes(canonical(state))
        with self.assertRaisesRegex(PipelineError, 'không thuộc run'): self.ready()


if __name__ == '__main__': unittest.main()
