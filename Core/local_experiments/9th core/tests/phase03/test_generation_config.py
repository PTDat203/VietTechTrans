"""Generation preparation only: tiny CPU fixture, no forward/generate/CUDA."""
import unittest
from unittest.mock import patch
import contextlib
import io
from copy import deepcopy

import torch
from core9.phase03.model_io import load_local_cpu
from core9.phase03.transfer import tensor_inventory
from phase03.fixtures import OfficialFixture
from phase03.fixtures import scripted_generate
from core9.phase01.storage import PipelineError,atomic_document,canonical,digest
from core9.phase03.workspace import json_file,file_hash
from core9.phase03.runner import Phase3Runner
from core9.phase03.checkpoint import StageCheckpoint
from core9.phase03.code_transition import code_files,register,REGISTRATION,read_audit
from core9.phase03.evaluation import evaluate


class GenerationConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.threads=torch.get_num_threads();torch.set_num_threads(1)
    @classmethod
    def tearDownClass(cls):torch.set_num_threads(cls.threads)
    def setUp(self):self.f=OfficialFixture(self)

    def test_local_config_reaches_transformers_preparation_without_forward_or_generate(self):
        from transformers import GenerationConfig
        expected=GenerationConfig.from_pretrained(self.f.folder,local_files_only=True)
        model=load_local_cpu(self.f.folder)
        before=tensor_inventory(model)
        self.assertEqual(model.generation_config.to_dict(),expected.to_dict())
        self.assertEqual(model.generation_config._original_object_hash,hash(model.generation_config))
        with patch.object(model,'forward',side_effect=AssertionError('No forward')), \
             patch.object(model,'generate',side_effect=AssertionError('No generate')):
            prepared,unused=model._prepare_generation_config(None,**self.f.cfg['evaluation']['decoding'])
        self.assertEqual(unused,{})
        for key,value in self.f.cfg['evaluation']['decoding'].items():self.assertEqual(getattr(prepared,key),value)
        self.assertEqual(before,tensor_inventory(model))
        self.assertFalse(torch.cuda.is_initialized())


class CodeTransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.threads=torch.get_num_threads();torch.set_num_threads(1)
    @classmethod
    def tearDownClass(cls):torch.set_num_threads(cls.threads)
    def setUp(self):
        self.f=OfficialFixture(self);self.r=Phase3Runner(self.f.root,self.f.config);self.ws=self.r.ws;self.h=self.r.handoff()
        with contextlib.redirect_stdout(io.StringIO()):
            self.r.run('create-a',execute=True);self.r.run('verify-a',execute=True)
        new=code_files();old=deepcopy(new);old.pop('src/core9/phase03/code_transition.py')
        for i,name in enumerate(('model_io.py','runner.py','checkpoint.py','cli.py')):old['src/core9/phase03/'+name]=str(i)*64
        self.old_sha=digest(old)
        self.verification=self.ws.path('verification/report.json');v=json_file(self.verification)
        v['binding']['code_sha256']=self.old_sha;atomic_document(self.verification,v)
        self.identity=self.r.checkpoint_identity(self.h,'validation');legacy={**self.identity,'code_sha256':self.old_sha}
        cp=StageCheckpoint(self.ws,'validation',legacy)
        cp.bind_units([s['sample_id'] for s in self.f.examples['validation']],lambda *args:None);cp.state('running')
        evidence='artifacts/phase03/synthetic-loader-fix/cpu.log';p=self.f.root/evidence;p.parent.mkdir(parents=True)
        p.write_text('SYNTHETIC CPU evidence, not a real release',encoding='utf-8')
        self.audit={'schema_version':1,'kind':'phase03-generation-config-loader-repair','synthetic':True,
                    'eligible_stage':'validation','run_id':self.ws.run_id,'before_code_files':old,'after_code_files':new,
                    'before_code_sha256':self.old_sha,'after_code_sha256':digest(new),
                    'config_sha256':digest(self.f.config),'source_handoff':self.h['handoff_pin'],
                    'candidate':self.ws.pin('candidate/manifest.json'),'verification':self.ws.pin('verification/report.json'),
                    'validation_session':self.ws.pin('checkpoints/validation/session.json'),
                    'cpu_evidence':{'ref':evidence,'sha256':file_hash(p)}}
        self.ref='artifacts/phase03/synthetic-loader-fix/transition.json';self.publish_audit()
    def publish_audit(self):
        path=self.f.root/self.ref;atomic_document(path,self.audit);self.pin={'ref':self.ref,'sha256':file_hash(path)}

    def test_explicit_transition_preserves_old_proofs_and_resumes_zero_output_once(self):
        originals={p:p.read_bytes() for p in (self.verification,self.ws.path('candidate/manifest.json'),
                                              self.ws.path('checkpoints/validation/session.json'))}
        with self.assertRaises(PipelineError):self.r.copy_gate(self.h)
        with contextlib.redirect_stdout(io.StringIO()), \
             patch.object(self.r,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**kw:evaluate(*a,**kw,generate=scripted_generate)):
            self.r.run('resume',execute=True,target_stage='validation',code_transition=self.pin)
        self.r.validation_gate(self.h)
        cp=StageCheckpoint(self.ws,'validation',self.identity,resume=True)
        self.assertEqual(cp.cursor,len(self.f.examples['validation']))
        self.assertNotEqual(cp.execution_hash,cp.session_hash)
        self.assertTrue(self.ws.path('checkpoints/validation/code-transition.json').exists())
        self.assertTrue(all(r['manifest']['execution_sha256']==cp.execution_hash for r in cp.records))
        with patch.object(self.r,'load_gpu',side_effect=AssertionError('No repeat inference')):
            self.r.run('resume',execute=True,target_stage='validation')
        for p,raw in originals.items():self.assertEqual(p.read_bytes(),raw)
        self.assertFalse(torch.cuda.is_initialized())

    def test_transition_is_not_a_general_code_or_runtime_bypass(self):
        register(self.ws,self.pin,self.r.binding(self.h))
        changed={**self.identity,'runtime':{**self.identity['runtime'],'threads':999}}
        with self.assertRaises(PipelineError):StageCheckpoint(self.ws,'validation',changed,resume=True)
        with self.assertRaises(PipelineError):self.r.checked_report('verification/report.json','wrong-kind',self.h)
        raw=self.ws.path('verification/report.json').read_bytes()
        doc=json_file(self.ws.path('verification/report.json'));doc['binding']['candidate']['sha256']='0'*64
        atomic_document(self.ws.path('verification/report.json'),doc)
        with self.assertRaises(PipelineError):self.r.copy_gate(self.h)
        self.ws.path('verification/report.json').write_bytes(raw)
        self.audit['after_code_files']['src/core9/phase03/transfer.py']='f'*64
        self.audit['after_code_sha256']=digest(self.audit['after_code_files']);self.publish_audit()
        with self.assertRaises(PipelineError):read_audit(self.ws,self.pin,self.r.binding(self.h))

    def test_nonzero_cursor_and_wrong_audit_pin_are_rejected(self):
        with self.assertRaises(PipelineError):register(self.ws,{**self.pin,'sha256':'0'*64},self.r.binding(self.h))
        legacy={**self.identity,'code_sha256':self.old_sha}
        cp=StageCheckpoint(self.ws,'validation',legacy,resume=True)
        cp.bind_units([s['sample_id'] for s in self.f.examples['validation']],lambda *args:None)
        cp.commit({'synthetic':'unrelated-output'})
        with self.assertRaises(PipelineError):register(self.ws,self.pin,self.r.binding(self.h))
        self.assertFalse(self.ws.path(REGISTRATION).exists())


if __name__ == '__main__':unittest.main()
