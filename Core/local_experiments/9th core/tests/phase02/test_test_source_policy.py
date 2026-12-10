"""Policy nguồn test độc lập train; fixture CPU/T5/PEFT, không test/model thật."""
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
from core9.phase02 import test_policy as p
from core9.phase02.cli import main
from core9.phase02.contracts import TEST_SOURCE_POLICY_REF, TEST_SOURCE_PROTOCOL, validate_test_gate
from core9.phase02.dataset import load_frozen_test
from core9.phase02.local_model import environment_inventory, load_tokenizer
from core9.phase02.tokenization import Seq2SeqCollator, translation_examples
from core9.phase02.validation import corpus_metrics, generate_details, generation_statistics
from core9.phase02.workspace import TeacherWorkspace


@unittest.skipUnless(importlib.util.find_spec('peft'), 'Cần PEFT local; chỉ CPU')
class TestSourcePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads=torch.get_num_threads();torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f=fixtures.CompletionTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.root,self.ws,self.cfg=self.f.root,self.f.ws,self.f.config
        self.cfg['runtime']['versions']=environment_inventory()
        self.tokenizer=self.f.tokenizer

    def make_policy(self, *, prepare=True):
        self.f.create_run();self.f.accept();self.f.snapshot();c.freeze(self.ws,self.root,self.cfg)
        self.teacher_raw=self.ws.path('release/freeze.json').read_bytes()
        self.examples=translation_examples(load_frozen_test(self.root,self.cfg,run_id=self.ws.run_id)['records'])
        binding=p.policy_binding(self.ws,self.cfg)
        audit=p.audit_test_sources(self.examples,self.tokenizer,binding=binding)
        audit_path=self.root/'artifacts/phase02/test-source-audit.json'
        c.publish(audit_path,audit)
        self.policy_path=self.root/TEST_SOURCE_POLICY_REF
        c.publish(self.policy_path,{'schema_version':1,'kind':'phase02-test-source-policy',
            'protocol':TEST_SOURCE_PROTOCOL,'binding':binding,'source_max_tokens':audit['source_max_tokens'],
            'truncation':False,'add_special_tokens':True,'models':['baseline','merged'],
            'audit':{'ref':audit_path.relative_to(self.root).as_posix(),'sha256':c.file_sha256(audit_path)}})
        if prepare:self.prepare()

    def prepare(self):
        # Native loader vẫn kiểm hash và nạp tokenizer fixture local; chỉ đổi ID pin fixture.
        with patch('core9.phase02.local_model.load_tokenizer',side_effect=lambda *a,**k:load_tokenizer(self.root,{'model':self.f.f.pin})), \
                patch('torch.cuda.is_available',side_effect=AssertionError('GPU query')), \
                patch('transformers.AutoModelForSeq2SeqLM.from_pretrained',side_effect=AssertionError('Model load')):
            return p.prepare_test_v2(self.ws,self.root,self.cfg)

    def rewrite(self,path,value):
        path.write_bytes(canonical({**value,'content_sha256':digest(value)}))

    def cpu_test(self, **kwargs):
        def loader(*a,**k):return self.f.f.new_model(),self.tokenizer
        with patch.object(c,'load_merged',side_effect=loader),patch('torch.cuda.empty_cache'), \
                patch('core9.phase02.local_model.load_teacher',side_effect=lambda *a,**k:(*loader(),{})), \
                contextlib.redirect_stdout(io.StringIO()):
            return c.test(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL,**kwargs)

    def test_long_source_keeps_all_prefix_tokens_eos_and_tiny_cpu_generation(self):
        for direction,prefix in (('en_to_vi','en: '),('vi_to_en','vi: ')):
            sample={'sample_id':'SYNTHETIC/'+direction,'pair_id':'SYNTHETIC','group':'it_technical',
                    'direction':direction,'source':prefix+'SYNTHETIC '*400,'target':'vi: SYNTHETIC'}
            raw=self.tokenizer(sample['source'],add_special_tokens=True,truncation=False,padding=False)['input_ids']
            self.assertEqual(len(raw),402)
            with self.assertRaisesRegex(PipelineError,'source_tokens=402; source_limit=327'):
                Seq2SeqCollator(self.tokenizer,source_limit=327).inputs([sample])
            collator=Seq2SeqCollator(self.tokenizer,source_limit=605)
            encoded=collator.inputs([sample])
            self.assertEqual(encoded['input_ids'][0].tolist(),raw)
            self.assertEqual(raw[-1],self.tokenizer.eos_token_id)
            self.assertEqual(raw[0],3 if direction=='en_to_vi' else 4)
            generated=generate_details(self.f.f.new_model(),self.tokenizer,collator,sample,self.f.f.decoding)
            self.assertTrue(generated['eos_found'])
            self.assertEqual(self.cfg['training']['source_max_tokens'],64)
            self.assertEqual(self.f.f.decoding['max_new_tokens'],6)

    def test_empty_source_and_prefix_only_are_errors_not_skipped(self):
        sample=self.f.examples[0]
        for source in ('','   ','en:   '):
            with self.subTest(source=source),self.assertRaisesRegex(PipelineError,'nguồn rỗng.*source_tokens='):
                Seq2SeqCollator(self.tokenizer,source_limit=605).inputs([{**sample,'direction':'en_to_vi','source':source}])

    def test_audit_keeps_two_directions_and_token_ids_without_truncation(self):
        examples=[{'sample_id':'SYNTHETIC/'+d,'pair_id':'SYNTHETIC','group':'it_technical','direction':d,
                   'source':prefix+'SYNTHETIC '*400,'target':'vi: SYNTHETIC'}
                  for d,prefix in (('en_to_vi','en: '),('vi_to_en','vi: '))]
        result=p.audit_test_sources(examples,self.tokenizer,binding={'synthetic':True})
        self.assertEqual(result['count'],2);self.assertEqual(result['source_max_tokens'],402)
        self.assertEqual(result['truncated_examples'],0)
        self.assertTrue(all(s['eos_last'] for s in result['samples']))

    def test_prepare_is_cpu_only_and_preserves_old_freeze_pending_and_reports(self):
        self.make_policy(prepare=False)
        pending=self.ws.path('evaluation/test/.pending-baseline-SYNTHETIC');pending.mkdir(parents=True)
        marker=pending/'SYNTHETIC-marker';marker.write_bytes(b'SYNTHETIC keep')
        previous={q:q.read_bytes() for q in self.ws.root.rglob('*') if q.is_file()}
        result=self.prepare();self.assertFalse(result['model_loaded']);self.assertFalse(result['gpu_queried'])
        self.assertFalse(result['automatic_next_action']);self.assertFalse(result['inference_run'])
        for path,raw in previous.items():self.assertEqual(path.read_bytes(),raw)
        frozen=p.verify_test_freeze(self.ws,self.cfg);validate_test_gate(frozen)
        self.assertEqual(frozen['schema_version'],3)
        self.assertEqual(self.teacher_raw,self.ws.path('release/freeze.json').read_bytes())
        again=self.prepare();self.assertEqual(result,again)

    def test_missing_v2_freeze_blocks_reader_before_corpus(self):
        self.make_policy(prepare=False)
        import core9.phase02.dataset as data
        original = data._records
        def guarded(*args,**kwargs):
            if args[2] == 'test': raise AssertionError('Test corpus opened')
            return original(*args,**kwargs)
        with patch.object(data,'_records',side_effect=guarded):
            with self.assertRaises(FileNotFoundError):
                load_frozen_test(self.root,self.cfg,run_id=self.ws.run_id,test_protocol=TEST_SOURCE_PROTOCOL)

    def test_legacy_test_and_handoff_do_not_silently_use_old_length_policy(self):
        self.make_policy()
        for action in (c.test,c.handoff):
            with self.subTest(action=action.__name__),self.assertRaisesRegex(PipelineError,'test-v2/handoff-v2'):
                action(self.ws,self.root,self.cfg)

    def test_wrong_cap_binding_truncation_or_model_set_is_rejected(self):
        self.make_policy();original=c.document(self.policy_path)
        cases=[('source_max_tokens',original['source_max_tokens']+1),('truncation',True),
               ('models',['baseline']),('protocol','other')]
        for key,value in cases:
            changed=deepcopy(original);changed[key]=value;self.rewrite(self.policy_path,changed)
            with self.subTest(key=key),self.assertRaises(PipelineError):p.verify_test_freeze(self.ws,self.cfg)
        changed=deepcopy(original);changed['binding']['decoding_sha256']='f'*64
        self.rewrite(self.policy_path,changed)
        with self.assertRaises(PipelineError):p.verify_test_freeze(self.ws,self.cfg)

    def test_policy_byte_change_invalidates_v2_freeze(self):
        self.make_policy();self.policy_path.write_bytes(self.policy_path.read_bytes()+b' ')
        with self.assertRaisesRegex(PipelineError,'freeze3'):p.verify_test_freeze(self.ws,self.cfg)

    def test_prepare_retokenizes_and_refuses_forged_audit(self):
        self.make_policy(prepare=False)
        policy=c.document(self.policy_path);audit_path=self.root/policy['audit']['ref'];audit=c.document(audit_path)
        audit['token_ids_sha256']='f'*64;self.rewrite(audit_path,audit)
        policy['audit']['sha256']=c.file_sha256(audit_path);self.rewrite(self.policy_path,policy)
        with self.assertRaisesRegex(PipelineError,'tính lại khác'):self.prepare()
        self.assertFalse(self.ws.path(p.FREEZE_REF).exists())

    def test_both_models_share_policy_coverage_and_handoff_uses_v2_refs(self):
        self.make_policy();observed=[]
        from core9.phase02.validation import evaluate_test
        def inspect(*args,**kwargs):
            observed.append((args[2].source_limit,kwargs['binding']['test_input_policy'],kwargs['decoding']))
            return evaluate_test(*args,**kwargs)
        with patch('core9.phase02.validation.evaluate_test',side_effect=inspect):result=self.cpu_test()
        self.assertEqual(len(observed),2);self.assertEqual(observed[0],observed[1])
        self.assertEqual(result['count_per_model'],len(self.examples))
        self.assertEqual(result['test_protocol'],TEST_SOURCE_PROTOCOL)
        handoff=c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)
        self.assertEqual(handoff['schema_version'],3)
        self.assertEqual(handoff['model_ref'],'release/teacher-merged')
        self.assertEqual(handoff['freeze']['ref'],'release/freeze.json')
        self.assertEqual(handoff['test_freeze']['ref'],p.FREEZE_REF)
        self.assertEqual(handoff['test_summary']['ref'],p.SUMMARY_REF)
        self.assertFalse(self.ws.path('release/test-summary.json').exists())
        self.assertFalse(self.ws.path('release/phase03-handoff.json').exists())
        self.assertEqual(self.teacher_raw,self.ws.path('release/freeze.json').read_bytes())

    def test_old_report_cannot_be_reused_under_v2_binding(self):
        self.make_policy()
        ref=p.output_ref('baseline')+'/report.json'
        self.f.evaluate(self.f.f.new_model(),ref,'pretrained',split='test',examples=self.examples)
        before=self.ws.path(ref).read_bytes()
        with self.assertRaisesRegex(PipelineError,'identity'):self.cpu_test()
        self.assertEqual(before,self.ws.path(ref).read_bytes())

    def test_partial_inference_has_no_per_sentence_resume_and_restarts_baseline(self):
        self.make_policy()
        seen=[]
        def fail(*args,**kwargs):
            seen.append(args[3]['sample_id'])
            if len(seen)==3:raise PipelineError('SYNTHETIC interrupted source')
            return generate_details(*args,**kwargs)
        with patch('core9.phase02.validation.generate_details',side_effect=fail):
            with self.assertRaisesRegex(PipelineError,'interrupted'):self.cpu_test()
        self.assertFalse(self.ws.path(p.output_ref('baseline')).exists())
        pending=list(self.ws.path('evaluation/test/source-v2').glob('.pending-baseline-*'))
        self.assertTrue(pending);self.assertTrue(all(not list(q.iterdir()) for q in pending))
        seen.clear()
        def record(*args,**kwargs):seen.append(args[3]['sample_id']);return generate_details(*args,**kwargs)
        with patch('core9.phase02.validation.generate_details',side_effect=record):self.cpu_test()
        expected=[e['sample_id'] for e in self.examples]
        self.assertEqual(seen,expected+expected)
        self.assertTrue(all(q.exists() for q in pending))

    def test_corrupt_summary_and_wrong_branch_cannot_handoff(self):
        self.make_policy();self.cpu_test()
        path=self.ws.path(p.SUMMARY_REF);summary=c.document(path);summary['test_protocol']='legacy'
        self.rewrite(path,summary)
        with self.assertRaises(PipelineError):c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)
        other=TeacherWorkspace(self.root,self.ws.run_id,execution_enabled=True,release_variant='merge-a')
        with self.assertRaisesRegex(PipelineError,'original'):p.prepare_test_v2(other,self.root,self.cfg)

    def test_new_cli_actions_keep_execution_guard(self):
        for action in ('prepare-test-v2','test-v2','handoff-v2'):
            with self.subTest(action=action),patch.object(Path,'read_bytes',side_effect=AssertionError('I/O')),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([action,'--config','missing','--project-root',str(self.root),'--run-id','synthetic']),2)

    def test_notebook_views_follow_v2_without_opening_test_corpus(self):
        self.make_policy();self.cpu_test();c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)
        from core9.phase02.notebook_views import load_view
        import core9.phase02.dataset as data
        original=data._records
        def guarded(*args,**kwargs):
            if args[2]=='test':raise AssertionError('View opened test corpus')
            return original(*args,**kwargs)
        profile={'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        before = {path:c.file_sha256(path) for path in self.root.rglob('*') if path.is_file()}
        with patch.object(data,'_records',side_effect=guarded), \
                patch('core9.phase02.dataset.load_frozen_test', side_effect=AssertionError('View opened test corpus')), \
                patch('core9.phase02.completion.load_merged', side_effect=AssertionError('View loaded model')), \
                patch('core9.phase02.local_model.load_teacher', side_effect=AssertionError('View loaded teacher')), \
                patch('torch.cuda.is_available', side_effect=AssertionError('View queried GPU')), \
                patch('core9.phase02.notebook_views.profile',return_value=(profile,self.cfg,self.ws)):
            for stage in ('test','handoff'):
                view=load_view(self.root,stage)
                self.assertIn('source-v2',view['title'])
                self.assertIn('test-source-v2',str(view['rows']))
                self.assertEqual(view['verification_scope'], {'artifact_integrity_verified':True,
                    'prediction_ids_checked_against_source_audit':True,'saved_prediction_metrics_recomputed':True,
                    'reference_checked_against_locked_corpus':False,'test_corpus_opened':False})
                self.assertIn(('Reference test so với corpus đã khóa', None),
                              [(label,verified) for label,verified,_ in view['checks']])
                self.assertFalse(all(check[1] is True for check in view['checks']))
        self.assertEqual(before, {path:c.file_sha256(path) for path in self.root.rglob('*') if path.is_file()})

    def test_notebook_rejects_incomplete_models_counts_and_summary_identity(self):
        self.make_policy(); self.cpu_test(); c.handoff(self.ws, self.root, self.cfg, test_protocol=TEST_SOURCE_PROTOCOL)
        from core9.phase02.notebook_views import load_view
        path = self.ws.path(p.SUMMARY_REF); original = c.document(path)
        handoff_path = self.ws.path(p.HANDOFF_REF); handoff = c.document(handoff_path)
        profile = {'config': {'ref': 'synthetic', 'sha256': '0'*64}, 'run_id': self.ws.run_id}
        variants = []
        for name in ('baseline', 'merged'):
            changed = deepcopy(original); changed['reports'].pop(name); variants.append(changed)
        for key, value in (('reports', {}), ('count_per_model', original['count_per_model'] - 1),
                           ('count_per_model', True), ('schema_version', 1), ('schema_version', True),
                           ('test_protocol', 'legacy'), ('freeze', {}), ('kind', 'other'),
                           ('run_id', 'other'), ('selection_after_test', True)):
            changed = deepcopy(original); changed[key] = value; variants.append(changed)
        changed = deepcopy(original)
        changed['reports']['merged'] = changed['reports']['baseline']; variants.append(changed)
        import core9.phase02.dataset as data
        records = data._records
        def guarded(*args, **kwargs):
            if args[2] == 'test': raise AssertionError('Notebook opened test corpus')
            return records(*args, **kwargs)
        with patch.object(data, '_records', side_effect=guarded), \
                patch('core9.phase02.notebook_views.profile', return_value=(profile, self.cfg, self.ws)):
            for index, changed in enumerate(variants):
                with self.subTest(case=index):
                    self.rewrite(path, changed)
                    handoff['test_summary'] = c.pin(self.ws, p.SUMMARY_REF)
                    self.rewrite(handoff_path, handoff)
                    for stage in ('test', 'handoff'):
                        with self.subTest(stage=stage), self.assertRaises(PipelineError):
                            load_view(self.root, stage)
            self.rewrite(path, original)
            handoff['test_summary'] = c.pin(self.ws, p.SUMMARY_REF)
            self.rewrite(handoff_path, handoff)
            for stage in ('test', 'handoff'):
                self.assertTrue(load_view(self.root, stage)['checks'][-1][1])

    def test_handoff_view_rejects_rehashed_wrong_identity_method_policy_and_refs(self):
        self.make_policy();self.cpu_test();c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)
        from core9.phase02.notebook_views import load_view
        path=self.ws.path(p.HANDOFF_REF);original=c.document(path)
        profile={'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        mutants=[]
        for key,value in [('schema_version',True),('schema_version',2),('kind','wrong'),('run_id','other'),
                          ('model_ref','release/merge-a/teacher-merged'),('release_variant','merge-a'),
                          ('policy','wrong'),('test_protocol','legacy'),('teacher_config',{}),
                          ('phase03_method','distillation'),('teacher_generated_training_labels',True),
                          ('student_quality_verified',True),('student_quality_verified',0),('glossary_role','rewrite-B')]:
            d=deepcopy(original);d[key]=value;mutants.append(d)
        d=deepcopy(original);d['model_manifest']=d['selection'];mutants.append(d)
        d=deepcopy(original);d['test_summary']=d['merge_comparison'];mutants.append(d)
        with patch('core9.phase02.notebook_views.profile',return_value=(profile,self.cfg,self.ws)):
            for i,changed in enumerate(mutants):
                with self.subTest(case=i):
                    self.rewrite(path,changed)
                    with self.assertRaises(PipelineError):load_view(self.root,'handoff')
            self.rewrite(path,original)
            with patch('core9.phase02.dataset.load_frozen_test',side_effect=AssertionError('No test corpus')):
                self.assertTrue(load_view(self.root,'handoff')['checks'][-1][1])

    def test_notebook_rejects_rehashed_child_reports_in_test_and_handoff(self):
        self.make_policy(); self.cpu_test(); c.handoff(self.ws, self.root, self.cfg, test_protocol=TEST_SOURCE_PROTOCOL)
        from core9.phase02.notebook_views import load_view
        report_ref = p.output_ref('merged') + '/report.json'
        report_path = self.ws.path(report_ref); original = c.document(report_path)
        summary_path = self.ws.path(p.SUMMARY_REF); summary = c.document(summary_path)
        handoff_path = self.ws.path(p.HANDOFF_REF); handoff = c.document(handoff_path)
        profile = {'config': {'ref': 'synthetic', 'sha256': '0'*64}, 'run_id': self.ws.run_id}
        mutants = []
        report = deepcopy(original); report['identity']['binding']['checkpoint'] = 'pretrained'
        mutants.append(report)
        report = deepcopy(original); report['identity']['examples_sha256'] = 'f'*64
        mutants.append(report)
        report = deepcopy(original); report['identity']['decoding']['num_beams'] += 1
        mutants.append(report)
        with patch('core9.phase02.notebook_views.profile', return_value=(profile, self.cfg, self.ws)):
            for index, report in enumerate(mutants):
                self.rewrite(report_path, report)
                summary['reports']['merged'] = c.pin(self.ws, report_ref)
                self.rewrite(summary_path, summary)
                handoff['test_summary'] = c.pin(self.ws, p.SUMMARY_REF)
                self.rewrite(handoff_path, handoff)
                for stage in ('test', 'handoff'):
                    with self.subTest(case=index, stage=stage), self.assertRaises(PipelineError):
                        load_view(self.root, stage)


    def test_views_check_rehashed_prediction_membership_metrics_and_reference_scope(self):
        self.make_policy(); self.cpu_test(); c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)
        from core9.phase02.notebook_views import load_view
        import core9.phase02.dataset as data
        report_ref = p.output_ref('merged') + '/report.json'
        report_path = self.ws.path(report_ref); predictions_path = report_path.with_name('predictions.jsonl')
        summary_path = self.ws.path(p.SUMMARY_REF); handoff_path = self.ws.path(p.HANDOFF_REF)
        originals = {path:path.read_bytes() for path in (report_path,predictions_path,summary_path,handoff_path)}
        rows_original = [c.decode(line) for line in originals[predictions_path].splitlines()]
        profile = {'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        records = data._records
        def guarded(*args,**kwargs):
            if args[2] == 'test': raise AssertionError('View opened test corpus')
            return records(*args,**kwargs)
        def restore():
            for path,raw in originals.items(): path.write_bytes(raw)
        def publish_rows(rows, *, stale_metric=False):
            predictions_path.write_bytes(b''.join(canonical(row)+b'\n' for row in rows))
            report = c.document(report_path); report['prediction_sha256'] = c.file_sha256(predictions_path)
            report['generation_statistics'] = generation_statistics(rows,self.cfg['evaluation']['cap_hit_policy'])
            report['metrics'] = corpus_metrics(rows,self.cfg['evaluation'])
            if stale_metric: report['metrics']['en_to_vi']['all']['chrf++'] += 17
            self.rewrite(report_path,report)
            summary = c.document(summary_path); summary['reports']['merged'] = c.pin(self.ws,report_ref)
            self.rewrite(summary_path,summary)
            handoff = c.document(handoff_path); handoff['test_summary'] = c.pin(self.ws,p.SUMMARY_REF)
            self.rewrite(handoff_path,handoff)
        other_group = 'general' if rows_original[0]['group'] != 'general' else 'it_technical'
        mutants = [lambda rows:rows[0].update(sample_id=rows[1]['sample_id']),
                   lambda rows:rows[0].update(sample_id='WRONG-ID'),
                   lambda rows:rows[0].update(pair_id='WRONG-PAIR'),
                   lambda rows:rows[0].update(group=other_group),
                   lambda rows:rows[0].update(direction='vi_to_en'),
                   lambda rows:rows.reverse(), lambda rows:None]
        with patch.object(data,'_records',side_effect=guarded), \
                patch('core9.phase02.dataset.load_frozen_test',side_effect=AssertionError('No test reader')), \
                patch('core9.phase02.notebook_views.profile',return_value=(profile,self.cfg,self.ws)):
            for index,mutate in enumerate(mutants):
                restore(); rows = deepcopy(rows_original); mutate(rows)
                publish_rows(rows,stale_metric=index==len(mutants)-1)
                for stage in ('test','handoff'):
                    with self.subTest(case=index,stage=stage),self.assertRaises(PipelineError):load_view(self.root,stage)
            # Rescoring a changed reference cannot prove it matches the locked corpus.
            # The view must retain an explicit pending reference check in both stages.
            restore(); rows = deepcopy(rows_original); rows[0]['reference'] = 'SYNTHETIC WRONG REFERENCE'
            publish_rows(rows)
            for stage in ('test','handoff'):
                view = load_view(self.root,stage)
                self.assertFalse(view['verification_scope']['reference_checked_against_locked_corpus'])
                self.assertFalse(all(check[1] is True for check in view['checks']))
                self.assertIn(('Reference test so với corpus đã khóa',None),
                              [(label,verified) for label,verified,_ in view['checks']])
        with self.assertRaisesRegex(PipelineError,'Predictions khác membership'):
            c.handoff(self.ws,self.root,self.cfg,test_protocol=TEST_SOURCE_PROTOCOL)

    def test_legacy_views_keep_corpus_reference_and_source_audit_scope_pending(self):
        self.f.create_run(); self.f.accept(); self.f.snapshot(); c.freeze(self.ws,self.root,self.cfg)
        def loader(*args,**kwargs): return self.f.f.new_model(),self.tokenizer
        with patch.object(c,'load_merged',side_effect=loader),patch('torch.cuda.empty_cache'), \
                patch('core9.phase02.local_model.load_teacher',side_effect=lambda *a,**k:(*loader(),{})), \
                contextlib.redirect_stdout(io.StringIO()):
            c.test(self.ws,self.root,self.cfg)
        c.handoff(self.ws,self.root,self.cfg)
        from core9.phase02.notebook_views import load_view
        profile = {'config':{'ref':'synthetic','sha256':'0'*64},'run_id':self.ws.run_id}
        with patch('core9.phase02.dataset.load_frozen_test',side_effect=AssertionError('No test reader')), \
                patch('core9.phase02.notebook_views.profile',return_value=(profile,self.cfg,self.ws)):
            for stage in ('test','handoff'):
                view = load_view(self.root,stage);scope = view['verification_scope']
                self.assertFalse(scope['prediction_ids_checked_against_source_audit'])
                self.assertFalse(scope['reference_checked_against_locked_corpus'])
                self.assertTrue(scope['saved_prediction_metrics_recomputed'])
                self.assertIn(('ID/thứ tự test theo audit nguồn',None),
                              [(label,verified) for label,verified,_ in view['checks']])
                self.assertFalse(all(check[1] is True for check in view['checks']))


if __name__=='__main__':unittest.main()
