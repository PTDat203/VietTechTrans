"""Regression checks for the five Phase3 findings, fabricated CPU projects only."""
from copy import deepcopy
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import torch
from core9.phase01.storage import PipelineError, atomic_document, canonical
from core9.phase03.workspace import json_file, file_hash
from core9.phase03.evaluation import evaluate
from core9.phase03.notebook_views import view
from core9.phase03.recheck import recheck_handoff
from phase03 import test_official as fixture
from phase03.fixtures import scripted_generate


class ReconciliationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.case = fixture.OfficialTests(); self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.r,self.ws,self.h = self.case.runner,self.case.ws,self.case.h

    def prepare(self, completed=False):
        with contextlib.redirect_stdout(io.StringIO()):
            self.case.prepare()
            if completed:
                self.r.run('freeze',execute=True,review_ref='review-decision.json')
                with patch.object(self.r,'load_gpu',return_value=(self.case.f.source,self.case.f.tokenizer)), \
                     patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**kw:evaluate(*a,**kw,generate=scripted_generate)):
                    self.r.run('test',execute=True)
                self.r.run('handoff-prepare',execute=True)
                d=json_file(self.ws.path('handoff-review/decision-template.json'),checked=False)
                d.update(decision='handoff-A-10-10',reason='SYNTHETIC',limitations='SYNTHETIC ONLY')
                self.ws.path('handoff-decision.json').write_bytes(canonical(d))
                self.r.run('handoff',execute=True,decision_ref='handoff-decision.json')

    def test_validation_rehashed_identity_reference_order_and_flags_rejected(self):
        self.prepare()
        self.check_predictions('validation',self.r.validation_gate)

    def test_test_rehashed_identity_reference_order_and_flags_rejected(self):
        self.prepare(completed=True)
        self.check_predictions('test',self.r.test_gate)

    def check_predictions(self, split, gate):
        p=self.ws.path(split+'/predictions.jsonl'); rp=self.ws.path(split+'/report.json')
        raw=p.read_bytes(); report_raw=rp.read_bytes(); original=[json.loads(x) for x in raw.splitlines()]
        changes=[]
        for key,value in [('sample_id','WRONG-ID'),('source','WRONG SOURCE'),('target','WRONG TARGET'),
                          ('reference','WRONG REF'),('direction','vi_to_en'),('group','WRONG'),
                          ('prediction','WRONG B'),('raw_prediction','WRONG RAW'),
                          ('generated_tokens',True),('cap_hit',True),('eos_found',False)]:
            changes.append(lambda rows,k=key,v=value:rows[0].update(**{k:v}))
        changes.extend([lambda rows:rows.reverse(),lambda rows:rows.pop()])
        for mutation in changes:
            with self.subTest(mutation=mutation):
                rows=deepcopy(original);mutation(rows)
                p.write_bytes(b''.join(canonical(x)+b'\n' for x in rows))
                report=json.loads(report_raw);report['prediction_sha256']=file_hash(p);atomic_document(rp,report)
                with self.assertRaises((PipelineError,KeyError)):gate(self.h)
                p.write_bytes(raw);rp.write_bytes(report_raw)
        gate(self.h)

    def test_recomputed_metrics_and_statistics_reject_consistent_false_comparison(self):
        self.prepare()
        rp=self.ws.path('validation/report.json');cp=self.ws.path('validation/comparison.json')
        report=json_file(rp);comparison=json_file(cp)
        report['metrics']['en_to_vi']['all']['chrf++']+=17
        comparison['student']=report['metrics'];comparison['delta_student_minus_teacher']['en_to_vi']['all']['chrf++']+=17
        atomic_document(rp,report);atomic_document(cp,comparison)
        with self.assertRaisesRegex(PipelineError,'Metric khác'):self.r.validation_gate(self.h)
        report['metrics']['en_to_vi']['all']['chrf++']-=17
        report['generation_statistics']['cap_hits']+=1;atomic_document(rp,report)
        with self.assertRaisesRegex(PipelineError,'cap/EOS'):self.r.validation_gate(self.h)

    def test_benchmark_aggregates_sessions_and_nonfinite_values_rejected(self):
        self.prepare();original=json_file(self.ws.path('benchmark-a/report.json'))
        changes=[]
        for key in ('median_seconds','p95_seconds','generated_tokens_per_second'):
            changes.append(lambda r,k=key:r['measurement'].update(**{k:999999}))
        changes.extend([lambda r:r['measurement']['measurements'][0].update(seconds=float('inf')),
                        lambda r:r['measurement']['measurements'][0].update(seconds=float('nan')),
                        lambda r:r['measurement']['measurements'][0].update(cap_hit=True),
                        lambda r:r['measurement']['sessions'][0].update(seconds=999999),
                        lambda r:r['measurement'].update(segmented=True)])
        self.r.resource_gate(original,self.h)
        for mutation in changes:
            r=deepcopy(original);mutation(r)
            with self.subTest(mutation=mutation),self.assertRaises(PipelineError):self.r.resource_gate(r,self.h)

    def test_notebook_config_kind_scope_and_cross_report_binding_rejected(self):
        self.prepare();root=self.case.f.root;path=root/'configs/phase03/candidate-a.json'
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(canonical(self.case.f.config))
        before={p:file_hash(p) for p in self.ws.root.rglob('*') if p.is_file()}
        with patch('core9.phase03.model_io.load_local_cpu',side_effect=AssertionError('No model')), \
             patch('core9.phase02.dataset._records',side_effect=AssertionError('No split')):
            self.assertTrue(view(root,'validation')['read_only'])
        self.assertEqual(before,{p:file_hash(p) for p in before})
        cfg=deepcopy(self.case.f.config);cfg['benchmark']['repeats']+=1;path.write_bytes(canonical(cfg))
        with self.assertRaises(PipelineError):view(root,'validation')
        path.write_bytes(canonical(self.case.f.config));rp=self.ws.path('validation/report.json');raw=rp.read_bytes()
        for mutate in (lambda r:r.update(kind='phase03-test'),lambda r:r['binding'].update(synthetic=False),
                       lambda r:r['binding'].update(code_sha256='f'*64),lambda r:r.update(schema_version=True)):
            r=json.loads(raw);mutate(r);atomic_document(rp,r)
            with self.assertRaises(PipelineError):view(root,'validation')
            rp.write_bytes(raw)

    def test_read_only_recheck_uses_external_pin_without_authorizing_resume(self):
        self.prepare(completed=True)
        pin={'ref':self.ws.root.relative_to(self.case.f.root).as_posix()+'/handoff/phase04-handoff.json',
             'sha256':file_hash(self.ws.path('handoff/phase04-handoff.json'))}
        before={p:file_hash(p) for p in self.ws.root.rglob('*') if p.is_file()}
        with patch.object(self.r,'code_pins',return_value={'changed.py':'f'*64}):
            with self.assertRaises(PipelineError):self.r.frozen(self.h)
        with patch('core9.phase03.model_io.load_local_cpu',side_effect=AssertionError('No model')):
            result=recheck_handoff(self.case.f.root,self.case.f.config,pin)
        self.assertFalse(result['resume_authorized']);self.assertFalse(result['model_loaded'])
        self.assertTrue(result['historical_code_binding_verified'])
        self.assertFalse(result['historical_source_bytes_verified'])
        self.assertNotIn('historical_code_preserved',result)
        self.assertEqual(result['test_count'],6)
        with self.assertRaises(PipelineError):recheck_handoff(self.case.f.root,self.case.f.config,{**pin,'sha256':'0'*64})
        self.assertEqual(before,{p:file_hash(p) for p in before})
        self.assertFalse(torch.cuda.is_initialized())


if __name__ == '__main__':
    unittest.main()
