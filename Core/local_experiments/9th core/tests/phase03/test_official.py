"""Official orchestration on fabricated projects; never real teacher/CUDA/forward."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import torch

from core9.phase01.storage import PipelineError, atomic_document, canonical, digest
from core9.phase03.handoff import verify_handoff
from core9.phase03.model_io import load_candidate, check_snapshot
from core9.phase03.runner import Phase3Runner
from core9.phase03.workspace import file_hash, json_file, publish, safe_path
from core9.phase03.transfer import verify_transfer
from core9.phase03.evaluation import evaluate, protocol, read_examples
from core9.phase03.lookup import lookup
from core9.phase03.resources import measure
from core9.phase03.cli import main
from core9.phase03.checkpoint import StagePaused
from phase03.fixtures import OfficialFixture, scripted_generate


class OfficialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls): torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f = OfficialFixture(self)
        self.runner = Phase3Runner(self.f.root,self.f.config)
        self.ws = self.runner.ws
        self.h = verify_handoff(self.f.root,self.f.pin)

    def create(self):
        self.runner.run('create-a',execute=True)
        self.runner.run('verify-a',execute=True)

    def validation(self):
        with patch.object(self.runner,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**k:evaluate(*a,**k,generate=scripted_generate)):
            self.runner.run('validation',execute=True)

    def resources(self):
        # Exercise orchestration with CPU model and mocked CUDA counters; no CUDA initialization.
        ticks=iter(range(10000))
        with patch.object(self.runner,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.resources.measure',side_effect=lambda *a,**kw:measure(*a,**kw,generate=scripted_generate,clock=lambda:next(ticks))), \
             patch('core9.phase03.resources.device_info',return_value={'device':'SYNTHETIC'}), \
             patch('torch.cuda.synchronize'),patch('torch.cuda.reset_peak_memory_stats'), \
             patch('torch.cuda.max_memory_allocated',return_value=123), \
             patch('torch.cuda.max_memory_reserved',return_value=456),patch('torch.cuda.empty_cache'):
            self.runner.run('benchmark-teacher',execute=True)
            self.runner.run('benchmark-a',execute=True)

    def prepare(self):
        self.create(); self.validation(); self.resources()
        package = {'package_ref':'data/glossary/synthetic/package.json','package_sha256':'a'*64,
                   'package_file_sha256':'b'*64,'version':1,'entries':[], 'complete':False,
                   'revision_binding':{},'excluded_keys':[],'runtime_verified':False}
        with patch('core9.phase01.glossary_reader.read_glossary',return_value=package):
            self.runner.run('lookup',execute=True)
        self.runner.run('review-prepare',execute=True)
        d = json_file(self.ws.path('review/decision-template.json'),checked=False)
        d.update(decision='use-A-10-10',reason='SYNTHETIC owner only',accept_partial_unreviewed_glossary=True)
        for row in d['items']: row.update(rating='acceptable',note='SYNTHETIC')
        self.ws.path('review-decision.json').write_bytes(canonical(d))

    def test_ready_hashes_without_model_or_split_decoding_and_preserves_false_legacy(self):
        before = {p:file_hash(p) for p in self.f.run.rglob('*') if p.is_file()}
        with patch('core9.phase03.model_io.load_local_cpu',side_effect=AssertionError('No model')), \
             patch('core9.phase02.dataset._records',side_effect=AssertionError('No split')):
            r = self.runner.run('ready')
        self.assertFalse(r['model_loaded']);self.assertFalse(r['corpus_opened'])
        self.assertEqual(before,{p:file_hash(p) for p in before})
        self.assertFalse(self.ws.root.exists())

    def test_handoff_external_hash_and_schema_and_original_and_chain_tampering(self):
        path = self.f.root/self.f.pin['ref']; raw = path.read_bytes()
        for change in (lambda h:h.update(schema_version=True),lambda h:h.update(model_ref='release/merge-a/teacher-merged'),
                       lambda h:h.update(student_quality_verified=True),
                       lambda h:h['freeze'].update(sha256='0'*64),
                       lambda h:h['model_manifest'].update(ref='release/other/artifact.json')):
            with self.subTest(change=change):
                h = json_file(path);change(h);atomic_document(path,h)
                pin = {'ref':self.f.pin['ref'],'sha256':file_hash(path)}
                with self.assertRaises((PipelineError,KeyError)):verify_handoff(self.f.root,pin)
                path.write_bytes(raw)
        with self.assertRaises(PipelineError):verify_handoff(self.f.root,{**self.f.pin,'sha256':'0'*64})
        self.f.folder.joinpath('config.json').write_bytes(b'{}')
        with self.assertRaises(PipelineError):verify_handoff(self.f.root,self.f.pin)

    def test_adapter_byte_tampering_stops_before_any_model_decode(self):
        (self.f.run/'checkpoints/synthetic-step/adapter_weights.state').write_bytes(b'changed')
        with patch('core9.phase03.model_io.load_local_cpu',side_effect=AssertionError('No model')):
            with self.assertRaises(PipelineError):self.runner.run('create-a',execute=True)

    def test_rehashed_chain_conflicts_are_not_accepted_by_flags_alone(self):
        mutants = [
            ('release/freeze.json',lambda d:d.update(base_revision='b'*40)),
            ('release/merge-comparison.json',lambda d:d.update(release_variant='merge-a')),
            ('release/test-source-v2/freeze.json',lambda d:d.update(source_max_tokens=True)),
            ('configs/phase02/test-source-v2.json',lambda d:d['binding'].update(encoding_policy='changed')),
            ('artifacts/phase02/synthetic-source-audit.json',lambda d:d['samples'][0].update(eos_last=False)),
            ('evaluation/test/source-v2/merged/report.json',lambda d:d['identity']['binding'].update(verification_sha256='0'*64)),
        ]
        for ref,mutation in mutants:
            with self.subTest(ref=ref):
                f = OfficialFixture(self,mutate={ref:mutation})
                with self.assertRaises(PipelineError):verify_handoff(f.root,f.pin)

    def test_official_conversion_roundtrip_independent_verify_and_no_overwrite(self):
        self.create()
        model = load_candidate(self.ws,self.h)
        verify_transfer(self.f.source,model)
        m = json_file(self.ws.path('candidate/manifest.json'))
        self.assertTrue(m['synthetic']);self.assertTrue(m['teacher_handoff_verified'])
        self.assertFalse(m['quality_evaluated']);self.assertFalse(torch.cuda.is_initialized())
        self.assertEqual(sum(p.numel() for p in model.parameters()),sum(p.numel() for p in load_candidate(self.ws,self.h).parameters()))
        with self.assertRaises(PipelineError):self.runner.run('create-a',execute=True)

    def test_changed_snapshot_tokenizer_or_report_mapping_rejected(self):
        self.create()
        path = self.ws.path('candidate/manifest.json');raw = path.read_bytes();m = json_file(path)
        m['copy_verification']['key_mapping']['shared.weight'] = 'lm_head.weight'
        atomic_document(path,m)
        with self.assertRaises(PipelineError):load_candidate(self.ws,self.h)
        path.write_bytes(raw)
        self.ws.path('candidate/tokenizer_config.json').write_bytes(b'{}')
        with self.assertRaises(PipelineError):check_snapshot(self.ws,self.h)

    def test_snapshot_scope_and_manifest_reparse_guard_precede_json_read(self):
        from types import SimpleNamespace
        import stat
        self.create()
        manifest=self.ws.path('candidate/manifest.json');original=Path.lstat
        def reparse(path):
            if path == manifest:return SimpleNamespace(st_mode=stat.S_IFREG,st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with self.subTest(case='manifest-reparse'),patch.object(Path,'lstat',reparse), \
             patch('core9.phase03.model_io.json_file',side_effect=AssertionError('JSON read before path guard')):
            with self.assertRaises(PipelineError):check_snapshot(self.ws,self.h)
        with self.subTest(case='outside-run'),patch('core9.phase03.model_io.json_file',side_effect=AssertionError('Outside JSON read')):
            with self.assertRaises(PipelineError):check_snapshot(self.ws,self.h,folder=self.f.folder)

    def test_gpu_stages_require_copy_evidence_and_test_gate_precedes_dataset_model(self):
        self.create()
        with patch('core9.phase03.runner.read_examples',side_effect=AssertionError('Test gate must precede corpus')), \
             patch.object(self.runner,'load_gpu',side_effect=AssertionError('No model')):
            with self.assertRaises(FileNotFoundError):self.runner.run('test',execute=True)
        self.ws.path('verification/report.json').unlink()
        with patch('core9.phase03.runner.read_examples',side_effect=AssertionError('No corpus')):
            with self.assertRaises(FileNotFoundError):self.runner.run('validation',execute=True)

    def test_device_move_requests_no_dtype_and_preserves_mixed_weights_without_cuda(self):
        cpu=torch.device('cpu');before={k:t.dtype for k,t in self.f.source.state_dict().items()}
        with patch('torch.cuda.is_available',return_value=True),patch('torch.cuda.set_device'), \
             patch('torch.cuda.manual_seed_all'),patch('torch.device',return_value=cpu), \
             patch('core9.phase03.runner.load_local_cpu',return_value=self.f.source), \
             patch('transformers.AutoTokenizer.from_pretrained',return_value=self.f.tokenizer), \
             patch.object(self.f.source,'to',wraps=self.f.source.to) as move:
            model,_=self.runner.load_gpu(self.h,teacher=True)
        move.assert_called_once_with(device=cpu)
        self.assertEqual(before,{k:t.dtype for k,t in model.state_dict().items()})
        self.assertFalse(torch.cuda.is_initialized())

    def test_execute_and_path_writer_guards_and_interruption(self):
        with patch.object(self.runner,'handoff',side_effect=AssertionError('No handoff I/O')):
            with self.assertRaises(PipelineError):self.runner.run('create-a')
        for ref in ('../x','a/../b','/absolute','C:/x','a\\b','a//b'):
            with self.assertRaises(PipelineError):safe_path(self.f.root,ref)
        with self.assertRaises(KeyboardInterrupt):
            with self.ws.writer('fake-interrupt'):
                with self.ws.folder('unpublished') as pending:
                    (pending/'partial').write_text('SYNTHETIC')
                    raise KeyboardInterrupt()
        self.assertFalse(self.ws.path('unpublished').exists())
        self.assertFalse(self.ws.path('.writer').exists())
        self.assertEqual(json_file(self.ws.path('status.json'))['status'],'interrupted')
        self.assertTrue(list(self.ws.root.glob('.pending-unpublished-*')))

    def test_validation_protocol_reference_metrics_cap_and_no_exact_gate(self):
        self.create();self.validation()
        r = self.runner.validation_gate(self.h)
        self.assertEqual(r['count'],len(self.f.examples['validation']))
        self.assertEqual(r['protocol'],protocol(self.h,'validation'))
        self.assertFalse(r['exact_teacher_output_required'])
        self.assertEqual(r['metrics'],self.h['validation_report']['metrics'])
        comparison = json_file(self.ws.path('validation/comparison.json'))
        self.assertIsNone(comparison['thresholds']);self.assertFalse(comparison['exact_output_gate'])

    def test_cap_hits_recorded_and_interrupted_evaluation_not_published(self):
        self.create()
        def capped(*a,**kw):
            r=scripted_generate(*a,**kw);r.update(cap_hit=True,eos_found=False,generated_tokens=10);return r
        with patch.object(self.runner,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**k:evaluate(*a,**k,generate=capped)):
            self.runner.run('validation',execute=True)
        r=self.runner.validation_gate(self.h)
        self.assertEqual(r['generation_statistics']['cap_hits'],len(self.f.examples['validation']))
        self.assertEqual(r['generation_statistics']['without_eos'],r['count'])
        # Separate run is a technical retry fixture, never a new candidate/selection from test.
        cfg=deepcopy(self.f.config);cfg['run_id']='synthetic-interrupted'
        runner=Phase3Runner(self.f.root,cfg)
        runner.run('create-a',execute=True);runner.run('verify-a',execute=True)
        with patch.object(runner,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=KeyboardInterrupt()):
            with self.assertRaises(StagePaused):runner.run('validation',execute=True)
        self.assertFalse(runner.ws.path('validation').exists())
        self.assertEqual(json_file(runner.ws.path('status.json'))['status'],'paused')

    def test_full_fake_stage_chain_freeze_test_handoff_and_code_config_binding(self):
        before={p:file_hash(p) for p in self.f.run.rglob('*') if p.is_file()}
        self.prepare()
        draft = json_file(self.ws.path('review/decision-template.json'),checked=False)
        self.assertIsNone(draft['decision'])
        with self.assertRaises(PipelineError):self.runner.run('freeze',execute=True,review_ref='review/decision-template.json')
        self.runner.run('freeze',execute=True,review_ref='review-decision.json')
        self.runner.frozen(self.h)
        with patch.object(self.runner,'load_gpu',return_value=(self.f.source,self.f.tokenizer)), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**k:evaluate(*a,**k,generate=scripted_generate)):
            self.runner.run('test',execute=True)
        self.runner.run('handoff-prepare',execute=True)
        decision=json_file(self.ws.path('handoff-review/decision-template.json'),checked=False)
        self.assertIsNone(decision['decision'])
        decision.update(decision='handoff-A-10-10',reason='SYNTHETIC approval',limitations='FAKE DATA ONLY, no actual quality/resources')
        self.ws.path('handoff-decision.json').write_bytes(canonical(decision))
        self.runner.run('handoff',execute=True,decision_ref='handoff-decision.json')
        h = json_file(self.ws.path('handoff/phase04-handoff.json'))
        self.assertTrue(h['binding']['synthetic']);self.assertFalse(h['portable'])
        self.runner.config['benchmark']['repeats'] += 1
        with self.assertRaises(PipelineError):self.runner.frozen(self.h)
        self.assertFalse(torch.cuda.is_initialized())
        self.assertEqual(before,{p:file_hash(p) for p in before})

    def test_notebook_views_are_read_only_without_models_or_split_reads(self):
        from core9.phase03.notebook_views import view,SECTIONS
        (self.f.root/'configs/phase03').mkdir(parents=True,exist_ok=True)
        (self.f.root/'configs/phase03/candidate-a.json').write_bytes(canonical(self.f.config))
        with patch('core9.phase03.model_io.load_local_cpu',side_effect=AssertionError('No model')), \
             patch('core9.phase02.dataset._records',side_effect=AssertionError('No split')):
            for section in SECTIONS:self.assertTrue(view(self.f.root,section)['read_only'])
        self.assertFalse(self.ws.root.exists())

    def test_review_partial_glossary_and_resource_protocol_conflicts_block_freeze(self):
        self.prepare()
        path = self.ws.path('review-decision.json');d=json_file(path,checked=False)
        d['accept_partial_unreviewed_glossary']=False;path.write_bytes(canonical(d))
        with self.assertRaises(PipelineError):self.runner.run('freeze',execute=True,review_ref='review-decision.json')
        d['accept_partial_unreviewed_glossary']=True;path.write_bytes(canonical(d))
        p=self.ws.path('benchmark-a/report.json');r=json_file(p);r['method']['repeats']+=1;atomic_document(p,r)
        with self.assertRaises(PipelineError):self.runner.run('freeze',execute=True,review_ref='review-decision.json')

    def test_benchmark_timing_core_with_scripted_generator_and_clock(self):
        values=iter(range(100))
        r=measure(None,self.f.tokenizer,self.f.examples['validation'],protocol(self.h,'validation'),
                  {'warmup':1,'repeats':2},generate=scripted_generate,clock=lambda:next(values))
        self.assertEqual(r['median_seconds'],1)
        self.assertEqual(len(r['measurements']),2*len(self.f.examples['validation']))
        self.assertEqual(r['generated_tokens_per_second'],3)

    def test_cli_exitcodes_no_execute_and_status_no_models(self):
        (self.f.root/'configs/phase03').mkdir(parents=True,exist_ok=True)
        (self.f.root/'configs/phase03/candidate-a.json').write_bytes(canonical(self.f.config))
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['ready','--project-root',str(self.f.root)]),0)
            self.assertEqual(main(['create-a','--project-root',str(self.f.root)]),2)
            self.assertEqual(main(['status','--project-root',str(self.f.root)]),0)


class LookupTests(unittest.TestCase):
    def entry(self,term,language='en'):
        return {'term':term,'language':language,'translation':'GIẢ LẬP','definition_en':'SYNTHETIC','definition_vi':'GIẢ LẬP'}

    def test_longest_boundaries_symbols_case_unicode_and_original_offsets(self):
        text='C++ C# C C++17 PC# data  base DATABASE Straße CỬA SỔ. cửa sổn'
        entries=[self.entry(x) for x in ('C','C++','C#','data base','database','strasse')]
        r=lookup(text,'en',entries)
        terms=[text[m['start']:m['end']] for m in r['matches']]
        self.assertEqual(terms,['C++','C#','C','data  base','DATABASE','Straße'])
        self.assertEqual(r['text'],text)
        decomposed='Mở cửa sổ.'
        r=lookup(decomposed,'vi',[self.entry('cửa sổ','vi'),self.entry('cửa','vi'),self.entry('Mở','en')])
        self.assertEqual(len(r['matches']),1)
        m=r['matches'][0];self.assertEqual(decomposed[m['start']:m['end']],'cửa sổ')


if __name__ == '__main__':unittest.main()
