"""Freeze theo quyết định original; fixture T5/PEFT CPU, không corpus/model thật."""
from copy import deepcopy
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

import torch
from phase02 import test_completion as fixtures
from core9.phase01.storage import PipelineError, canonical, digest
from core9.phase02 import completion as c
from core9.phase02.checkpoint import decode
from core9.phase02.cli import main
from core9.phase02.contracts import COMPARISON_POLICY, RELEASE_DECISION_REF, validate_test_gate
from core9.phase02.dataset import load_frozen_test
from core9.phase02.manual import command
from core9.phase02.notebook_views import load_view
from core9.phase02.workspace import TeacherWorkspace


@unittest.skipUnless(importlib.util.find_spec('peft'), 'Cần PEFT local; tests chỉ CPU')
class ReleasePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f = fixtures.CompletionTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.root, self.config, self.ws = self.f.root, self.f.config, self.f.ws

    def mismatch(self, *, authorize=True):
        self.f.create_run(); self.f.accept()
        from core9.phase02.validation import generate_details
        def output_fixture(*args, **kwargs):
            value = generate_details(*args, **kwargs)
            return {**value, 'raw_prediction': value['raw_prediction'] + ' SYNTHETIC_DIFFERENCE'}
        # Model nhỏ vẫn generate; biến thể text synthetic tạo sai khác có kiểm soát.
        # Evaluator/metric/report/checkpoint/merge/save/reload đều là code thật.
        with patch('core9.phase02.validation.generate_details', side_effect=output_fixture):
            self.f.snapshot(authorize=False)
        legacy = self.ws.path('release/merge-verification.json').read_bytes()
        self.assertFalse(c.document(self.ws.path('release/merge-verification.json'))['comparison']['accepted'])
        if authorize: self.f.authorize_release()
        return legacy

    def rewrite(self, path, value):
        path.write_bytes(canonical({**value, 'content_sha256': digest(value)}))

    @contextlib.contextmanager
    def guard_test_corpus(self):
        import core9.phase02.dataset as data
        original = data._records
        def guarded(*args, **kwargs):
            split = args[2] if len(args) > 2 else kwargs['split']
            if split == 'test': raise AssertionError('Opened test corpus before gate')
            return original(*args, **kwargs)
        with patch.object(data, '_records', side_effect=guarded): yield

    def test_original_with_mismatch_freezes_without_changing_legacy_or_checkpoint(self):
        legacy = self.mismatch()
        protected = {p:p.read_bytes() for p in self.ws.path('checkpoints').rglob('*') if p.is_file()}
        value = c.freeze(self.ws, self.root, self.config)
        self.assertEqual(value['schema_version'], 2)
        self.assertEqual(value['validation_verification']['status'], 'compared')
        self.assertEqual(value['policy'], COMPARISON_POLICY)
        self.assertNotIn('accepted', value['validation_verification'])
        self.assertEqual(legacy, self.ws.path('release/merge-verification.json').read_bytes())
        for path, raw in protected.items(): self.assertEqual(path.read_bytes(), raw)
        summary = c.document(self.ws.path('release/merge-comparison.json'))['summary']
        self.assertEqual(summary['outputs']['different_text_count'], len(self.f.examples))
        self.assertEqual(summary['outputs']['different_text_percent'], 100.0)
        self.assertEqual(c.verify_freeze(self.ws, self.root, self.config), c.document(self.ws.path('release/freeze.json')))

    def test_missing_decision_or_missing_prepared_report_blocks_freeze(self):
        self.mismatch(authorize=False)
        with self.assertRaises(FileNotFoundError): c.prepare_release(self.ws, self.root, self.config)
        with self.assertRaises(FileNotFoundError): c.freeze(self.ws, self.root, self.config)
        with self.guard_test_corpus(), self.assertRaises(FileNotFoundError):
            load_frozen_test(self.root, self.config, run_id=self.ws.run_id)
        self.assertFalse(self.ws.path('release/freeze.json').exists())

    def test_wrong_decision_fields_and_pins_are_refused(self):
        self.mismatch()
        path = self.root / RELEASE_DECISION_REF; original = c.document(path)
        cases = [('run_id', 'other-run'), ('release_variant', 'merge-a'), ('decision', 'pending'),
                 ('policy', 'tolerance-0.01'), ('config_sha256', 'f'*64)]
        for key in ('selection', 'artifact', 'reference_validation', 'merged_validation', 'legacy_verification'):
            cases.append((key, {**original[key], 'sha256':'f'*64}))
        cases += [('artifact', {**original['artifact'], 'ref':'release/merge-a/teacher-merged/artifact.json'}),
                  ('authority', {**original['authority'], 'kind':'automatic-metric-selector'})]
        for key, replacement in cases:
            changed = deepcopy(original); changed[key] = replacement; self.rewrite(path, changed)
            with self.subTest(key=key), self.assertRaises((PipelineError, ValueError)):
                c.release_comparison(self.ws, self.root, self.config)
        self.rewrite(path, original)

    def test_decision_changed_after_freeze_blocks_test_before_corpus(self):
        self.mismatch(); c.freeze(self.ws, self.root, self.config)
        path = self.root / RELEASE_DECISION_REF; value = c.document(path)
        value['authority']['reason'] += ' CHANGED'; self.rewrite(path, value)
        with self.guard_test_corpus(), self.assertRaises(PipelineError):
            load_frozen_test(self.root, self.config, run_id=self.ws.run_id)

    def test_decision_alone_without_published_comparison_does_not_open_test(self):
        self.mismatch()
        self.ws.path('release/merge-comparison.json').unlink()  # Chỉ fixture synthetic.
        with self.assertRaises(FileNotFoundError): c.freeze(self.ws, self.root, self.config)
        with self.guard_test_corpus(), self.assertRaises(FileNotFoundError):
            load_frozen_test(self.root, self.config, run_id=self.ws.run_id)

    def test_legacy_schema1_metadata_cannot_open_test_runtime(self):
        self.mismatch(); value = c.freeze_payload(self.ws, self.root, self.config)
        value['schema_version'] = 1
        for key in ('release_variant', 'policy', 'release_decision', 'merge_comparison'): value.pop(key)
        value['validation_verification']['status'] = 'accepted'
        validate_test_gate(value)  # Chỉ đọc metadata lịch sử.
        c.publish(self.ws.path('release/freeze.json'), value)
        with self.guard_test_corpus(), self.assertRaises(PipelineError):
            load_frozen_test(self.root, self.config, run_id=self.ws.run_id)

    def test_prepare_io_failure_keeps_legacy_and_does_not_publish_freeze(self):
        legacy = self.mismatch()
        self.ws.path('release/merge-comparison.json').unlink()  # Chỉ fixture synthetic.
        with patch.object(c, 'immutable_bytes', side_effect=OSError('SYNTHETIC disk error')):
            with self.assertRaises(OSError): c.prepare_release(self.ws, self.root, self.config)
        self.assertEqual(legacy, self.ws.path('release/merge-verification.json').read_bytes())
        self.assertFalse(self.ws.path('release/merge-comparison.json').exists())
        self.assertFalse(self.ws.path('release/freeze.json').exists())

    def test_prepared_summary_cannot_hide_differences(self):
        self.mismatch()
        path = self.ws.path('release/merge-comparison.json'); value = c.document(path)
        value['summary']['outputs']['different_text_count'] = 0; self.rewrite(path, value)
        with self.assertRaisesRegex(PipelineError, 'chênh lệch'): c.freeze(self.ws, self.root, self.config)

    def test_legacy_proof_or_validation_tampering_is_still_blocked(self):
        self.mismatch()
        path = self.ws.path('release/merge-verification.json'); raw = path.read_bytes()
        value = c.document(path); value['comparison']['accepted'] = True; self.rewrite(path, value)
        with self.assertRaises(PipelineError): c.freeze(self.ws, self.root, self.config)
        path.write_bytes(raw)
        report_path = self.ws.path('evaluation/validation/merged/report.json')
        value = c.document(report_path); value['count'] -= 1; self.rewrite(report_path, value)
        with self.assertRaises(PipelineError): c.prepare_release(self.ws, self.root, self.config)

    def test_original_gate_rejects_copied_a_evidence(self):
        self.mismatch()
        path = self.ws.path('release/merge-verification.json'); value = c.document(path)
        value['artifact']['ref'] = 'release/merge-a/teacher-merged/artifact.json'; self.rewrite(path, value)
        with self.assertRaises(PipelineError): c.prepare_release(self.ws, self.root, self.config)
        other = TeacherWorkspace(self.root, self.ws.run_id, execution_enabled=True, release_variant='merge-a')
        with self.assertRaisesRegex(PipelineError, 'original'): c.prepare_release(other, self.root, self.config)
        with self.assertRaisesRegex(PipelineError, 'original'): c.freeze(other, self.root, self.config)

    def test_schema2_metadata_has_no_exact_gate_but_refuses_wrong_refs(self):
        self.mismatch(); frozen = c.freeze_payload(self.ws, self.root, self.config)
        with patch.object(Path, 'open', side_effect=AssertionError('Metadata must not perform I/O')):
            validate_test_gate(frozen)
        for field in ('release_decision', 'merge_comparison'):
            changed = deepcopy(frozen); changed[field]['ref'] = 'release/merge-a/other.json'
            with self.subTest(field=field), self.assertRaises(PipelineError): validate_test_gate(changed)
        changed = deepcopy(frozen); changed['validation_verification']['status'] = 'accepted'
        with self.assertRaises(PipelineError): validate_test_gate(changed)

    def test_prepare_is_cpu_only_and_idempotent(self):
        self.mismatch()
        raw = self.ws.path('release/merge-comparison.json').read_bytes()
        with patch('torch.cuda.is_available', side_effect=AssertionError('GPU')), \
                patch.object(c, 'load_merged', side_effect=AssertionError('Model')):
            result = c.prepare_release(self.ws, self.root, self.config)
        self.assertFalse(result['model_loaded']); self.assertFalse(result['test_opened'])
        self.assertFalse(result['automatic_next_action'])
        self.assertEqual(raw, self.ws.path('release/merge-comparison.json').read_bytes())

    def test_full_cpu_test_and_handoff_bind_decision_and_difference_report(self):
        legacy = self.mismatch(); c.freeze(self.ws, self.root, self.config)
        def loader(*args, **kwargs): return self.f.f.new_model(), self.f.tokenizer
        with patch.object(c, 'load_merged', side_effect=loader), patch('torch.cuda.empty_cache'), \
                patch('core9.phase02.local_model.load_teacher', side_effect=lambda *a, **k:(*loader(),{})), \
                contextlib.redirect_stdout(io.StringIO()):
            result = c.test(self.ws, self.root, self.config)
        handoff = c.handoff(self.ws, self.root, self.config)
        self.assertEqual(result['count_per_model'], len(self.f.examples))
        self.assertEqual(handoff['schema_version'], 2)
        self.assertEqual(handoff['model_ref'], 'release/teacher-merged')
        self.assertEqual(handoff['merge_comparison'], c.pin(self.ws, 'release/merge-comparison.json'))
        self.assertEqual(handoff['release_decision']['ref'], RELEASE_DECISION_REF)
        self.assertEqual(legacy, self.ws.path('release/merge-verification.json').read_bytes())
        self.assertFalse(handoff['teacher_generated_training_labels'])

    def test_view_reports_difference_without_quality_failure(self):
        self.mismatch()
        profile = {'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        with patch('core9.phase02.notebook_views.profile', return_value=(profile,self.config,self.ws)), \
                patch('torch.cuda.is_available', side_effect=AssertionError('GPU')):
            view = load_view(self.root, 'merge')
        self.assertIn('different_text_count', str(view['rows']))
        self.assertNotIn('Khớp chính xác sau merge', str(view['checks']))
        self.assertTrue(view['tables'])

    def test_legacy_view_also_reports_difference_without_current_failure_label(self):
        self.mismatch(authorize=False)
        profile = {'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        with patch('core9.phase02.notebook_views.profile', return_value=(profile,self.config,self.ws)):
            view = load_view(self.root, 'merge')
        self.assertIn('different_text_count', str(view['rows']))
        self.assertNotIn('Khớp chính xác sau merge', str(view['checks']))
        self.assertIn('accepted cũ', str(view['rows']))

    def test_cli_and_wrapper_include_cpu_prepare_release_and_refuse_a_release(self):
        profile = {'run_id':self.ws.run_id,'config':{'ref':'synthetic'}}
        with patch('core9.phase02.manual.profile', return_value=(profile,self.config,self.ws)):
            self.assertEqual(command(self.root, 'prepare-release')[0], 'prepare-release')
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('I/O')), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['prepare-release','--project-root',str(self.root),'--config','missing','--run-id',self.ws.run_id]),2)
        for action in ('prepare-release','freeze','test','handoff'):
            with self.subTest(action=action), self.assertRaisesRegex(PipelineError,'original'):
                c.execute(action,self.root,self.config,run_id=self.ws.run_id,execute=True,release_variant='merge-a')


if __name__ == '__main__': unittest.main()
