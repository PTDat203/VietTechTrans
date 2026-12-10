"""Dữ liệu/model T5 cực nhỏ trên CPU; không đọc corpus/model EnViT5 hoặc hỏi CUDA."""

from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

from phase02 import test_backend as fixtures
from core9.phase01.storage import PipelineError, canonical, digest
from core9.phase02 import completion as c
from core9.phase02.backend import _validation_binding
from core9.phase02.checkpoint import decode
from core9.phase02.cli import main
from core9.phase02.configuration import COMPLETION_COMMANDS
from core9.phase02.dataset import load_frozen_test, load_split
from core9.phase02.runner import TrainingRunner
from core9.phase02.tokenization import translation_examples
from core9.phase02.torch_engine import TorchEngine
from core9.phase02.validation import evaluate_validation, evaluate_test, read_validation_artifact
from core9.phase02.workspace import TeacherWorkspace


@unittest.skipUnless(importlib.util.find_spec('peft'), 'Kiểm release cần PEFT; chạy trong env sẵn có, toàn bộ model/device CPU')
class CompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f = fixtures.BackendTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.root = self.f.root; self.config = self.f.config
        self.config['execution_enabled'] = True
        self.config['model'].update({key: self.f.pin[key] for key in ('revision', 'tokenizer_revision',
            'artifact_manifest_ref', 'artifact_manifest_sha256')})
        self.config['evaluation'] = self.f.metrics
        self.config['evaluation']['decoding'] = self.f.decoding
        self.config['training'].update(max_epochs=1, source_max_tokens=64, target_max_tokens=64)
        self.examples = translation_examples(load_split(self.root, self.config, split='validation', usage='validation')['records'])
        self.train = translation_examples(load_split(self.root, self.config, split='train', usage='train')['records'])
        ids = {'schema_version': 1, 'kind': 'phase02-validation-review', 'sample_ids': [e['sample_id'] for e in self.examples]}
        ids_path = self.root / 'artifacts/phase02/review-ids.json'; ids_path.write_bytes(canonical(ids))
        self.config['evaluation'].update(review_ids_ref='artifacts/phase02/review-ids.json', review_ids_sha256=c.file_sha256(ids_path))
        self.ws = TeacherWorkspace(self.root, 'synthetic-release', execution_enabled=True); self.ws.root.mkdir(parents=True)
        self.tokenizer = self.f.tokenizer; self.collator = self.f.collator

    def evaluate(self, model, ref, checkpoint, split='validation', examples=None):
        function = evaluate_validation if split == 'validation' else evaluate_test
        return function(model, self.tokenizer, self.collator, examples or self.examples,
            output_dir=self.ws.path(ref).parent,
            binding={**_validation_binding(self.config, checkpoint), 'split': split},
            decoding=self.config['evaluation']['decoding'], metric_config=self.config['evaluation'])

    def create_run(self, *, lora=True):
        self.evaluate(self.f.new_model(), 'evaluation/validation/baseline/report.json', 'pretrained')
        model = self.f.new_model()
        if lora:
            from peft import LoraConfig, TaskType, get_peft_model
            model.requires_grad_(False)
            model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_2_SEQ_LM, r=4, lora_alpha=8,
                lora_dropout=0, target_modules=['q', 'v'], bias='none'))
            with torch.no_grad():
                for name, parameter in model.named_parameters():
                    if 'lora_A' in name: parameter.fill_(0.02)
                    if 'lora_B' in name: parameter.fill_(0.01)
        optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=0.001, foreach=False)
        planned = (len(self.train) + 7) // 8
        scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda step: max(0, 1-step/planned))
        def loss(net, sample):
            return net(**self.collator([sample])).loss
        engine = TorchEngine(model, optimizer, scheduler, loss, loss_identity='synthetic-release', adapter_state=lora,
                             pinned_identity={'teacher_config_sha256': digest(self.config), 'planned_updates': planned})
        settings = {'schema_version': 1, 'mode': 'teacher_lora', 'epochs': 1, 'accumulation': 8,
                    'checkpoint_updates': 1, 'logging_updates': 1, 'seed': 42, 'data_seed': 42}
        def callback(runner):
            ref = 'evaluation/validation/epoch-01/report.json'
            result = self.evaluate(model, ref, runner.state['last_checkpoint'])
            return {'ref': ref, **result}
        runner = TrainingRunner(self.ws.root, engine, self.train, settings, workspace=self.ws, console=io.StringIO(),
            binding={'run_id': self.ws.run_id, 'base_revision': self.config['model']['revision'],
                'tokenizer_revision': self.config['model']['tokenizer_revision'],
                'dataset_manifest_sha256': self.config['dataset']['manifest_sha256']}, epoch_callback=callback)
        result = runner.run(); self.assertTrue(result['teacher_trained'])
        self.runner = runner
        self.model = model

    def test_disk_floor_stops_before_new_checkpoint_and_preserves_latest(self):
        self.create_run()
        previous = self.ws.path('latest.json').read_bytes()
        self.ws.minimum_free_bytes = 10**30
        with self.assertRaisesRegex(PipelineError, 'Dung lượng trống'): self.runner._save()
        self.assertEqual(previous, self.ws.path('latest.json').read_bytes())

    def accept(self):
        c.review_prepare(self.ws, self.root, self.config)
        path = self.ws.path('review/draft.json'); review = decode(path.read_bytes())
        review.update(decision='accept', reviewer='SYNTHETIC reviewer', reason='SYNTHETIC comparison of all groups and directions')
        for item in review['items']: item.update(verdict='acceptable', note='SYNTHETIC fixture only')
        path.write_bytes(canonical(review))
        return c.select(self.ws, self.root, self.config)

    def snapshot(self, *, authorize=True):
        self.merge_on_cpu()
        _, folder = c.verify_snapshot(self.ws, self.config)
        reloaded = AutoModelForSeq2SeqLM.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
        self.evaluate(reloaded, 'evaluation/validation/merged/report.json', c.pin(self.ws, 'release/teacher-merged/artifact.json'))
        c.publish(self.ws.path('release/merge-verification.json'), c.comparison(self.ws, self.root, self.config))
        if authorize:
            self.authorize_release()

    def authorize_release(self):
        """Quyết định CHỈ cho fixture, gắn hash thật của các artifact synthetic."""
        from core9.phase02.contracts import COMPARISON_POLICY, RELEASE_DECISION_REF
        selected = c.selection(self.ws, self.root, self.config)
        legacy = c.document(self.ws.path('release/merge-verification.json'))
        path = self.root / RELEASE_DECISION_REF; path.parent.mkdir(parents=True, exist_ok=True)
        c.publish(path, {'schema_version': 1, 'kind': 'phase02-merged-release-decision',
            'run_id': self.ws.run_id, 'release_variant': 'original', 'policy': COMPARISON_POLICY,
            'decision': 'use-selected-merged', 'config_sha256': digest(self.config),
            'authority': {'kind': 'project-owner', 'date': '2026-12-06', 'reason': 'SYNTHETIC fixture only'},
            'selection': c.pin(self.ws, 'release/selection.json'), 'artifact': legacy['artifact'],
            'reference_validation': selected['evidence']['validation'],
            'merged_validation': legacy['validation'],
            'legacy_verification': c.pin(self.ws, 'release/merge-verification.json')})
        return c.prepare_release(self.ws, self.root, self.config)

    def merge_on_cpu(self):
        from peft import LoraConfig, TaskType, get_peft_model
        def loader(*args, **kwargs):
            base = self.f.new_model(); base.requires_grad_(False)
            return get_peft_model(base, LoraConfig(task_type=TaskType.SEQ_2_SEQ_LM, r=4, lora_alpha=8,
                lora_dropout=0, target_modules=['q', 'v'], bias='none')), self.tokenizer, {}
        with patch('core9.phase02.local_model.load_teacher', side_effect=loader), patch('torch.cuda.empty_cache', return_value=None):
            return c.merge(self.ws, self.root, self.config)

    def test_cli_requires_execute_before_any_io(self):
        for command in COMPLETION_COMMANDS:
            with self.subTest(command=command), patch.object(Path, 'read_bytes', side_effect=AssertionError('I/O')):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    code = main([command, '--config', 'missing', '--project-root', str(self.root), '--run-id', 'x'])
                self.assertEqual(code, 2); self.assertIn('EXECUTION_DISABLED', output.getvalue())

    def test_no_candidate_before_training_and_review_is_required(self):
        with self.assertRaises(FileNotFoundError): c.review_prepare(self.ws, self.root, self.config)
        self.create_run(); c.review_prepare(self.ws, self.root, self.config)
        with self.assertRaisesRegex(PipelineError, 'quyết định'): c.select(self.ws, self.root, self.config)
        self.assertFalse(self.ws.path('release/selection.json').exists())

    def test_review_missing_item_or_note_rejected(self):
        self.create_run(); c.review_prepare(self.ws, self.root, self.config)
        path = self.ws.path('review/draft.json'); review = decode(path.read_bytes())
        review.update(decision='accept', reviewer='synthetic', reason='synthetic')
        path.write_bytes(canonical(review))
        with self.assertRaisesRegex(PipelineError, 'nhận xét'): c.select(self.ws, self.root, self.config)
        review['items'].pop(); path.write_bytes(canonical(review))
        with self.assertRaisesRegex(PipelineError, 'đủ mẫu'): c.select(self.ws, self.root, self.config)

    def test_selection_pins_evaluated_checkpoint_not_latest(self):
        self.create_run(); selected = self.accept()
        latest = decode(self.ws.path('latest.json').read_bytes())
        self.assertNotEqual(selected['evidence']['checkpoint'], latest)
        self.assertEqual(c.selection(self.ws, self.root, self.config)['evidence'], selected['evidence'])
        original = self.ws.path('release/selection.json').read_bytes()
        c.select(self.ws, self.root, self.config)  # Replay cùng bytes không thay selection.
        self.assertEqual(original, self.ws.path('release/selection.json').read_bytes())

    def test_checkpoint_tamper_stops_selection(self):
        self.create_run(); self.accept()
        selected = c.document(self.ws.path('release/selection.json'))
        pointer = selected['evidence']['checkpoint']; manifest, folder = c.checked_checkpoint(self.ws, self.config, pointer)
        path = folder / manifest['files']['optimizer']['ref']; path.write_bytes(b'changed')
        with self.assertRaisesRegex(PipelineError, 'Checkpoint sai'): c.selection(self.ws, self.root, self.config)

    def test_exact_comparison_rejects_any_text_flags_or_metric_difference(self):
        self.create_run(); self.accept(); self.snapshot()
        actual = c.document(self.ws.path('evaluation/validation/merged/report.json'))
        rows = [decode(line) for line in self.ws.path('evaluation/validation/merged/predictions.jsonl').read_bytes().splitlines()]
        self.assertTrue(c.compare_exact(actual, actual, rows, rows)['accepted'])
        for field, value in [('prediction', 'different'), ('raw_prediction', 'different'), ('cap_hit', True), ('generated_tokens', 9)]:
            changed = deepcopy(rows); changed[0][field] = value
            with self.subTest(field=field): self.assertFalse(c.compare_exact(actual, actual, rows, changed)['accepted'])
        altered = deepcopy(actual); altered['metrics']['en_to_vi']['all']['bleu'] += 1e-15
        self.assertFalse(c.compare_exact(actual, altered, rows, rows)['accepted'])

    def test_missing_real_freeze_blocks_test_reader_before_test_io(self):
        with patch('core9.phase02.dataset._records', side_effect=AssertionError('Test corpus opened')):
            with self.assertRaises(FileNotFoundError): load_frozen_test(self.root, self.config, run_id=self.ws.run_id)
        c.publish(self.ws.path('release/freeze.json'), {'status': 'accepted'})
        with patch('core9.phase02.dataset._records', side_effect=AssertionError('Test corpus opened')):
            with self.assertRaises((FileNotFoundError, PipelineError, KeyError)):
                load_frozen_test(self.root, self.config, run_id=self.ws.run_id)

    def test_snapshot_added_file_and_external_tokenizer_rejected(self):
        self.create_run(); self.accept(); self.snapshot()
        folder = self.ws.path('release/teacher-merged')
        (folder / 'extra.json').write_bytes(b'{}')
        with self.assertRaisesRegex(PipelineError, 'sai hash'): c.verify_snapshot(self.ws, self.config)
        (folder / 'extra.json').unlink()
        token = decode((folder / 'tokenizer_config.json').read_bytes()); token['tokenizer_file'] = '../outside.json'
        (folder / 'tokenizer_config.json').write_bytes(canonical(token))
        artifact = c.document(folder / 'artifact.json'); artifact['files'] = c.snapshot_files(folder)
        (folder / 'artifact.json').write_bytes(canonical({**artifact, 'content_sha256': digest(artifact)}))
        with self.assertRaisesRegex(PipelineError, 'trỏ ngoài'): c.verify_snapshot(self.ws, self.config)

    def test_tampered_legacy_comparison_cannot_freeze_or_open_test(self):
        self.create_run(); self.accept(); self.snapshot()
        path = self.ws.path('release/merge-verification.json'); proof = c.document(path)
        proof['comparison']['accepted'] = False
        path.write_bytes(canonical({**proof, 'content_sha256': digest(proof)}))
        with self.assertRaises(PipelineError): c.freeze(self.ws, self.root, self.config)
        with patch('core9.phase02.dataset._records', side_effect=AssertionError('Test corpus opened')):
            with self.assertRaises(FileNotFoundError): load_frozen_test(self.root, self.config, run_id=self.ws.run_id)

    def test_generation_difference_is_reported_without_quality_failure(self):
        self.create_run(); self.accept(); self.merge_on_cpu()
        _, folder = c.verify_snapshot(self.ws, self.config)
        reloaded = AutoModelForSeq2SeqLM.from_pretrained(folder, local_files_only=True)
        from core9.phase02.validation import generate_details
        def injected_difference(*args, **kwargs):
            result = generate_details(*args, **kwargs)
            return {**result, 'raw_prediction': result['raw_prediction'] + ' SYNTHETIC_DIFFERENCE'}
        with patch.object(c, 'load_merged', return_value=(reloaded, self.tokenizer)), \
                patch('core9.phase02.validation.generate_details', side_effect=injected_difference), \
                patch('torch.cuda.empty_cache', return_value=None), contextlib.redirect_stdout(io.StringIO()):
            result = c.verify_merged_validation(self.ws, self.root, self.config)
        self.assertNotIn('accepted', result['summary'])
        self.assertEqual(result['summary']['outputs']['different_text_count'], len(self.examples))
        proof = c.document(self.ws.path('release/merge-verification.json'))
        self.assertFalse(proof['comparison']['accepted'])
        self.assertEqual(len(proof['comparison']['different_sample_ids']), len(self.examples))
        self.authorize_release()
        c.freeze(self.ws, self.root, self.config)
        self.assertEqual(c.verify_freeze(self.ws, self.root, self.config)['validation_verification']['status'], 'compared')

    def test_cpu_full_release_freeze_test_handoff_and_tamper(self):
        self.create_run(); self.accept(); self.snapshot(); c.freeze(self.ws, self.root, self.config)
        baseline_bytes = self.ws.path('evaluation/validation/baseline/report.json').read_bytes()
        def cpu_loader(*args, **kwargs): return self.f.new_model(), self.tokenizer
        with patch.object(c, 'load_merged', side_effect=cpu_loader), \
                patch('core9.phase02.local_model.load_teacher', side_effect=lambda *a, **k: (*cpu_loader(), {})), \
                patch('torch.cuda.empty_cache', return_value=None), contextlib.redirect_stdout(io.StringIO()):
            summary = c.test(self.ws, self.root, self.config)
        self.assertEqual(summary['count_per_model'], 6)
        handoff = c.handoff(self.ws, self.root, self.config)
        self.assertFalse(handoff['teacher_generated_training_labels']); self.assertFalse(handoff['student_quality_verified'])
        self.assertEqual(baseline_bytes, self.ws.path('evaluation/validation/baseline/report.json').read_bytes())
        self.ws.path('release/teacher-merged/model.safetensors').write_bytes(b'corrupted')
        with self.assertRaisesRegex(PipelineError, 'sai hash'): c.verify_freeze(self.ws, self.root, self.config)

    def test_notebook_pending_is_read_only_and_no_model_or_test(self):
        from core9.phase02.notebook_views import load_view
        profile = {'config': {'ref': 'fixture', 'sha256': '0'*64}, 'run_id': self.ws.run_id}
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('*'))
        with patch('core9.phase02.notebook_views.profile', return_value=(profile, self.config, self.ws)), \
                patch('torch.cuda.is_available', side_effect=AssertionError('GPU queried')), \
                patch('core9.phase02.dataset._records', side_effect=AssertionError('Dataset opened')):
            for stage in ('train', 'selection', 'merge', 'test', 'handoff'):
                view = load_view(self.root, stage)
                self.assertIn('Chưa thực hiện', str(view['rows']))
        self.assertEqual(before, sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('*')))

    @unittest.skipUnless(importlib.util.find_spec('peft'), 'PEFT không có trong CPU env; kiểm riêng trong env sẵn có, device CPU')
    def test_real_peft_merge_and_standalone_reload_on_tiny_cpu_t5(self):
        self.create_run(lora=True); self.accept()
        base = self.f.new_model()
        from peft import LoraConfig, TaskType, get_peft_model
        def load_fixture(*args, **kwargs):
            base.requires_grad_(False)
            return get_peft_model(base, LoraConfig(task_type=TaskType.SEQ_2_SEQ_LM, r=4, lora_alpha=8,
                lora_dropout=0, target_modules=['q', 'v'], bias='none')), self.tokenizer, {}
        with patch('core9.phase02.local_model.load_teacher', side_effect=load_fixture), patch('torch.cuda.empty_cache', return_value=None):
            c.merge(self.ws, self.root, self.config)
        _, folder = c.verify_snapshot(self.ws, self.config)
        reloaded = AutoModelForSeq2SeqLM.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
        self.assertFalse(any('lora_' in k for k in reloaded.state_dict()))
        self.assertTrue(any(not torch.equal(p, self.f.new_model().state_dict()[k]) for k, p in reloaded.state_dict().items()))
        token = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        with patch.object(c, 'load_merged', return_value=(reloaded, token)), patch('torch.cuda.empty_cache', return_value=None), contextlib.redirect_stdout(io.StringIO()):
            proof = c.verify_merged_validation(self.ws, self.root, self.config)
        self.assertEqual(proof['summary']['outputs']['different_text_count'], 0)
        self.authorize_release()
        c.freeze(self.ws, self.root, self.config)
