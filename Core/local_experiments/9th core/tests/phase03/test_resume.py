"""Checkpoint faults and fresh-process continuation, exclusively synthetic CPU."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import torch
from core9.phase01.storage import PipelineError,atomic_document,canonical
from core9.phase03.workspace import Phase3Workspace,json_file,file_hash,publish
from core9.phase03.checkpoint import StageCheckpoint,StagePaused,request_pause
from core9.phase03.runner import Phase3Runner
from core9.phase03.evaluation import evaluate,protocol
from core9.phase03.resources import measure
from core9.phase03.model_io import load_candidate
from core9.phase03.transfer import verify_transfer
from phase03.fixtures import OfficialFixture,scripted_generate

ROOT=Path(__file__).resolve().parents[2]


class ResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.threads=torch.get_num_threads();torch.set_num_threads(1)
    @classmethod
    def tearDownClass(cls):torch.set_num_threads(cls.threads)
    def setUp(self):
        self.f=OfficialFixture(self);self.r=Phase3Runner(self.f.root,self.f.config);self.ws=self.r.ws
        (self.f.root/'configs/phase03').mkdir(parents=True,exist_ok=True)
        (self.f.root/'configs/phase03/candidate-a.json').write_bytes(canonical(self.f.config))
        self.units=['one','two','three'];self.identity={'binding':'SYNTHETIC','order':'123'}
    def validator(self,index,payload,folder):
        if payload != {'value':self.units[index]}:raise PipelineError('Wrong unit payload')
    def ledger(self,resume=False):
        cp=StageCheckpoint(self.ws,'validation',self.identity,resume=resume);cp.bind_units(self.units,self.validator);return cp
    def worker(self,stage,*args,expected=0):
        env={**os.environ,'CUDA_VISIBLE_DEVICES':'','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
             'USE_TF':'0','USE_FLAX':'0','PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1'}
        p=subprocess.run([sys.executable,'-B',str(ROOT/'tests/phase03/resume_worker.py'),str(self.f.root),stage,*args],
                         cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',timeout=120)
        self.assertEqual(p.returncode,expected,p.stdout[-5000:]);return p
    def create(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.r.run('create-a',execute=True);self.r.run('verify-a',execute=True)
    def trace(self,stage):
        p=self.ws.path('trace-'+stage+'.jsonl')
        return [json.loads(line)['sample_id'] for line in p.read_text().splitlines()] if p.exists() else []

    def test_checkpoint_commit_pause_receipt_rebind_and_second_writer(self):
        with self.ws.writer('validation'):
            cp=self.ledger();cp.commit({'value':'one'})
            request_pause(self.ws,'validation')
            with self.assertRaises(StagePaused):cp.boundary()
            with self.assertRaises(FileExistsError):
                with self.ws.writer('validation'):pass
        resumed=self.ledger(resume=True)
        self.assertEqual(resumed.cursor,1);self.assertFalse(resumed.pause_requested())
        resumed.commit({'value':'two'});resumed.commit({'value':'three'})
        with self.assertRaises(PipelineError):StageCheckpoint(self.ws,'validation',{'binding':'changed'},resume=True)
        with self.assertRaises(PipelineError):resumed.bind_units(list(reversed(self.units)),self.validator)

    def test_incomplete_commit_and_head_write_failure_recover_only_published_head(self):
        cp=self.ledger();cp.commit({'value':'one'})
        with patch('core9.phase03.checkpoint.atomic_document',side_effect=OSError('SYNTHETIC disk failure')):
            with self.assertRaises(OSError):cp.commit({'value':'two'})
        self.assertEqual(self.ledger(resume=True).cursor,1)
        orphan_count=len(list(cp.path('commits').iterdir()))
        with patch('core9.phase03.checkpoint.publish',side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):cp.commit({'value':'two'})
        resumed=self.ledger(resume=True);self.assertEqual(resumed.cursor,1)
        resumed.commit({'value':'two'});resumed.commit({'value':'three'})
        self.assertGreater(len(list(cp.path('commits').iterdir())),orphan_count)
        self.assertEqual([r['payload'] for r in resumed.records],[{'value':u} for u in self.units])

    def test_damaged_saved_output_cursor_or_unit_not_silently_recovered(self):
        cp=self.ledger();cp.commit({'value':'one'});head=cp.path('head.json').read_bytes()
        h=json_file(cp.path('head.json'));h['cursor']=True;atomic_document(cp.path('head.json'),h)
        with self.assertRaises(PipelineError):self.ledger(resume=True)
        cp.path('head.json').write_bytes(head)
        payload=self.ws.path(cp.records[0]['folder_ref']+'/payload.json');payload.write_bytes(b'{}')
        with self.assertRaises(PipelineError):self.ledger(resume=True)

    def test_rehashed_saved_payload_still_checked_against_expected_unit(self):
        cp=self.ledger();cp.commit({'value':'one'})
        ref=cp.records[0]['folder_ref'];payload=self.ws.path(ref+'/payload.json')
        atomic_document(payload,{'value':'two'})
        manifest=json_file(self.ws.path(ref+'/manifest.json'))
        manifest['files']['payload.json']={'bytes':payload.stat().st_size,'sha256':file_hash(payload)}
        atomic_document(self.ws.path(ref+'/manifest.json'),manifest)
        head=json_file(cp.path('head.json'));head['checkpoint']['sha256']=file_hash(self.ws.path(ref+'/manifest.json'))
        atomic_document(cp.path('head.json'),head)
        with self.assertRaises(PipelineError):self.ledger(resume=True)

    def test_failed_pause_receipt_never_reports_paused(self):
        with self.assertRaises(OSError):
            with self.ws.writer('validation'):
                cp=self.ledger();cp.commit({'value':'one'});request_pause(self.ws,'validation')
                with patch('core9.phase03.checkpoint.atomic_document',side_effect=OSError('SYNTHETIC receipt failure')):cp.boundary()
        self.assertEqual(json_file(self.ws.path('status.json'))['status'],'failed')
        self.assertFalse(cp.path('state.json').exists())

    def test_publication_crash_window_reuses_verified_output_without_rewrite(self):
        cp=self.ledger()
        for value in self.units:cp.commit({'value':value})
        writes=[]
        def write(folder):writes.append(True);publish(folder/'report.json',{'synthetic':True})
        with patch('core9.phase03.checkpoint.os.rename',side_effect=OSError('SYNTHETIC rename failure')):
            with self.assertRaises(OSError):cp.finish('validation',write)
        self.assertFalse(self.ws.path('validation').exists())
        resumed=self.ledger(resume=True);resumed.finish('validation',lambda folder:self.fail('Recomputed verified output'))
        before=file_hash(self.ws.path('validation/report.json'))
        self.assertTrue(self.ledger(resume=True).recover_publication('validation'))
        self.assertEqual(before,file_hash(self.ws.path('validation/report.json')));self.assertEqual(len(writes),1)

    def test_long_stages_resume_across_new_processes_and_match_continuous_results(self):
        protected={p:file_hash(p) for p in self.f.run.rglob('*') if p.is_file()}
        for stage in ('create-a','verify-a','validation','benchmark-teacher','benchmark-a'):
            with self.subTest(stage=stage):
                self.worker(stage,'--pause-after','2',expected=3)
                self.assertEqual(json_file(self.ws.path('status.json'))['status'],'paused')
                self.worker(stage,'--resume')
        h=self.r.handoff();verify_transfer(self.f.source,load_candidate(self.ws,h))
        ref=self.ws.path('reference');ref.mkdir()
        expected=evaluate(None,self.f.tokenizer,self.f.examples['validation'],folder=ref,binding=self.r.binding(h),split='validation',
                          evaluation_protocol=protocol(h,'validation'),generate=scripted_generate)
        actual=self.r.validation_gate(h)
        self.assertEqual(expected['metrics'],actual['metrics'])
        self.assertEqual((ref/'predictions.jsonl').read_bytes(),self.ws.path('validation/predictions.jsonl').read_bytes())
        self.assertEqual(self.trace('validation'),[s['sample_id'] for s in self.f.examples['validation']])
        ticks=iter(range(10000))
        baseline=measure(None,self.f.tokenizer,self.f.examples['validation'],protocol(h,'validation'),self.f.config['benchmark'],
                         generate=scripted_generate,clock=lambda:next(ticks))
        for stage in ('benchmark-teacher','benchmark-a'):
            r=json_file(self.ws.path(stage+'/report.json'))
            self.assertEqual(baseline['measurements'],r['measurement']['measurements'])
            self.assertTrue(r['measurement']['segmented']);self.assertEqual(len(r['measurement']['sessions']),2)
            self.assertEqual(r['measurement']['median_seconds'],1)
            self.assertEqual(len(self.trace(stage)),len(baseline['measurements'])+2)  # Warmup each new process.
        package={'package_ref':'data/glossary/synthetic/package.json','package_sha256':'a'*64,'package_file_sha256':'b'*64,
                 'version':1,'entries':[],'complete':False,'revision_binding':{},'excluded_keys':[],'runtime_verified':False}
        with patch('core9.phase01.glossary_reader.read_glossary',return_value=package):self.r.run('lookup',execute=True)
        self.r.run('review-prepare',execute=True)
        decision=json_file(self.ws.path('review/decision-template.json'),checked=False)
        decision.update(decision='use-A-10-10',reason='SYNTHETIC owner',accept_partial_unreviewed_glossary=True)
        for row in decision['items']:row.update(rating='acceptable',note='SYNTHETIC')
        self.ws.path('review-decision.json').write_bytes(canonical(decision))
        self.r.run('freeze',execute=True,review_ref='review-decision.json')
        self.worker('test','--pause-after','2',expected=3);self.worker('test','--resume')
        self.r.test_gate(h)
        self.assertEqual(self.trace('test'),[s['sample_id'] for s in self.f.examples['test']])
        count=len(self.trace('test'));self.worker('test','--resume');self.assertEqual(len(self.trace('test')),count)
        self.assertEqual(protected,{p:file_hash(p) for p in protected})
        self.assertFalse(torch.cuda.is_initialized())

    def test_crash_requires_manual_fixture_lock_review_and_replays_only_unsaved_sentence(self):
        self.create();self.worker('validation','--crash-on-call','2',expected=17)
        self.assertTrue(self.ws.path('.writer').exists())
        self.worker('validation','--resume',expected=2)  # Product never removes stale writer.
        # Simulate an operator only in this isolated fixture, after subprocess is confirmed dead.
        self.ws.path('.writer').unlink()
        self.worker('validation','--resume')
        ids=[s['sample_id'] for s in self.f.examples['validation']]
        self.assertEqual(self.trace('validation'),ids[:2]+ids[1:])
        r=self.r.validation_gate(self.r.handoff());self.assertEqual(r['count'],len(ids))

    def test_new_process_disk_failure_retains_orphan_and_no_duplicate_outputs(self):
        self.create();self.worker('validation','--fail-head-on','2',expected=2)
        folder=self.ws.path('checkpoints/validation/commits');before=set(p.name for p in folder.iterdir())
        self.worker('validation','--resume')
        self.assertTrue(before <= {p.name for p in folder.iterdir()})
        self.assertEqual(json_file(self.ws.path('validation/report.json'))['count'],len(self.f.examples['validation']))

    def test_changed_resume_binding_and_test_gate_precede_reader_and_model(self):
        self.create()
        with patch.object(self.r,'run_long',side_effect=KeyboardInterrupt()):
            with self.assertRaises(StagePaused):self.r.run('validation',execute=True)
        self.r.config['benchmark']['repeats']+=1
        with patch('core9.phase03.runner.read_examples',side_effect=AssertionError('No corpus')):
            with self.assertRaises(PipelineError):self.r.run('resume',target_stage='validation',execute=True)
            with self.assertRaises((PipelineError,FileNotFoundError)):self.r.run('resume',target_stage='test',execute=True)

    def test_cli_pause_ack_exit3_then_resume_and_completed_pause_rejected(self):
        from core9.phase03.cli import main
        self.create();calls=[]
        common=['--project-root',str(self.f.root),'--execute']
        def generate(*a,**kw):calls.append(a[3]['sample_id']);return scripted_generate(*a,**kw)
        def progress(stage):
            def update(done,total,key):
                if done==2:request_pause(self.ws,stage)
            return update
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()), \
             patch('core9.phase03.runner.Phase3Runner.load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**kw:evaluate(*a,**kw,generate=generate)):
            with patch('core9.phase03.runner.Phase3Runner.progress',side_effect=progress):
                self.assertEqual(main(['validation',*common]),3)
            self.assertEqual(json_file(self.ws.path('status.json'))['status'],'paused')
            self.assertEqual(main(['pause','--stage','validation',*common]),0)
            self.assertEqual(main(['resume','--stage','validation',*common]),3)  # New request acknowledged before more work.
            self.assertEqual(main(['resume','--stage','validation',*common]),0)
            self.assertEqual(main(['pause','--stage','validation',*common]),2)
        self.assertEqual(calls,[s['sample_id'] for s in self.f.examples['validation']])

    def test_benchmark_excludes_large_clock_gaps_and_rejects_hardware_change_before_generation(self):
        identity={'scope':'SYNTHETIC benchmark'};clock_value=[0]
        def clock():clock_value[0]+=1;return clock_value[0]
        def memory():
            clock_value[0]+=10000
            return {'ram_peak_sampled_bytes':1,'cuda_peak_allocated_bytes':0,'cuda_peak_reserved_bytes':0}
        def progress(done,total,key):
            if done==2:request_pause(self.ws,'benchmark-a')
        p=protocol(self.r.handoff(),'validation');method=self.f.config['benchmark']
        cp=StageCheckpoint(self.ws,'benchmark-a',identity)
        first={'session_id':'first','hardware':{'device':'SYNTHETIC'},'load_seconds':1.,'warmup':1}
        with self.assertRaises(StagePaused):
            measure(None,self.f.tokenizer,self.f.examples['validation'],p,method,generate=scripted_generate,
                    clock=clock,progress=progress,checkpoint=cp,session=first,memory=memory)
        resumed=StageCheckpoint(self.ws,'benchmark-a',identity,resume=True)
        with self.assertRaises(PipelineError):
            measure(None,self.f.tokenizer,self.f.examples['validation'],p,method,
                    generate=lambda *a,**k:self.fail('Generated on changed hardware'),clock=clock,
                    checkpoint=resumed,session={**first,'session_id':'changed','hardware':{'device':'different'}},memory=memory)
        clock_value[0]+=100000
        result=measure(None,self.f.tokenizer,self.f.examples['validation'],p,method,generate=scripted_generate,
                       clock=clock,checkpoint=resumed,session={**first,'session_id':'resumed'},memory=memory)
        self.assertEqual(result['median_seconds'],1);self.assertEqual(result['generated_tokens_per_second'],3)
        self.assertTrue(result['segmented']);self.assertEqual(len(result['sessions']),2)


if __name__ == '__main__':unittest.main()
