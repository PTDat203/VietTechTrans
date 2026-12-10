"""Bàn giao/export giả, không dùng câu thật, model hoặc GPU."""

from copy import deepcopy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from phase01 import test_official_files as fixtures
from phase02 import test_scaffold as metadata
from core9.phase01 import official_files
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest
from core9.phase02.configuration import build_plan, training_arithmetic, validate_config
from core9.phase02.cli import main
from core9.phase02.data import directed_examples
from core9.phase02.dataset import load_split, read_dataset_manifest, read_handoff_metadata, verify_phase01_handoff


class DatasetReaderTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.OfficialFileTests()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.f.fill()
        official_files.finalize_official(self.f.project, execute=True)
        exported = official_files.export_official(self.f.project, execute=True)
        self.root = self.f.project
        self.config = json.loads((fixtures.ROOT / 'configs/phase02/teacher.json').read_text(encoding='utf-8'))
        ref = exported['manifest_ref']
        self.manifest_path = self.root / ref
        self.m = checked_document(json.loads(self.manifest_path.read_bytes()))
        self.config['dataset'].update(manifest_ref=ref, manifest_sha256=digest(self.m),
            manifest_file_sha256=hashlib.sha256(self.manifest_path.read_bytes()).hexdigest(),
            verification_ref=None, verification_sha256=None)
        self.pin_report()

    def pin_report(self):
        report = verify_phase01_handoff(self.root, self.config)
        ref = 'artifacts/phase02/fixture/handoff.json'
        atomic_document(self.root / ref, report)
        self.config['dataset'].update(verification_ref=ref, verification_sha256=digest(report))
        return report

    def rewrite_manifest(self):
        atomic_document(self.manifest_path, self.m)
        self.config['dataset'].update(manifest_sha256=digest(self.m),
            manifest_file_sha256=hashlib.sha256(self.manifest_path.read_bytes()).hexdigest())

    def change_split(self, split, mutate):
        path = self.root / self.m['artifacts'][split]['ref']
        value = checked_document(json.loads(path.read_bytes()))
        mutate(value)
        atomic_document(path, value)
        self.m['artifacts'][split]['sha256'] = digest(value)
        self.rewrite_manifest()

    def test_full_handoff_actual_shape_counts_credit_and_directions(self):
        report = self.pin_report()
        self.assertEqual(report['total_pairs'], 12)
        self.assertNotIn('records', report)
        self.assertFalse(report['model_loaded'])
        self.assertFalse(report['test_evaluated'])
        loaded = load_split(self.root, self.config, split='train', usage='train')
        self.assertEqual(loaded['records'], self.f.state()['accepted'])
        view = list(directed_examples(loaded['records']))
        self.assertEqual(len(view), 12)
        for p, en, vi in zip(loaded['records'], view[::2], view[1::2]):
            self.assertEqual((en.pair_id,en.group,en.direction,en.source,en.target),
                (p['pair_id'],p['group'],'en_to_vi','en: '+p['en'],'vi: '+p['vi']))
            self.assertEqual(vi.target, 'en: '+p['en'])
            self.assertEqual(set(vars(en)), {'pair_id','group','direction','source','target'})
        self.assertEqual(build_plan(self.config)['planned']['train_pairs'], None)

    def test_train_reads_only_train_and_finalized_not_other_splits_lock_or_glossary(self):
        original = Path.open
        forbidden = [self.m['artifacts'][s]['ref'] for s in ('test','validation','audit')]
        forbidden += [self.m['binding']['holdout']['membership_ref']]
        opened = []
        def guard(path, *args, **kwargs):
            ref = path.relative_to(self.root).as_posix();opened.append(ref)
            self.assertNotIn(ref, forbidden)
            self.assertFalse(any(s in ref for s in ('glossary','raw/','state.json')))
            return original(path,*args,**kwargs)
        for usage in ('train','preflight','token_audit'):
            with patch.object(Path,'open',guard):
                load_split(self.root,self.config,split='train',usage=usage)
        self.assertIn(self.m['artifacts']['train']['ref'],opened)

    def test_validation_reader_does_not_open_train_test_or_holdout(self):
        original = Path.open;opened=[]
        allowed = {self.config['dataset']['manifest_ref'],self.config['dataset']['verification_ref'],
                   self.m['artifacts']['validation']['ref']}
        def guard(path,*args,**kwargs):
            ref=path.relative_to(self.root).as_posix();opened.append(ref)
            self.assertIn(ref,allowed)
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',guard):
            value=load_split(self.root,self.config,split='validation',usage='selection')
        self.assertEqual(len(value['records']),3)
        self.assertTrue(opened)

    def test_bad_usage_and_even_valid_freeze_metadata_cannot_open_test(self):
        freeze = metadata.Phase02ScaffoldTests().freeze()
        for split, usage, extra in [('test','evaluate',{}),('test','evaluate',{'freeze_metadata':freeze}),
                                    ('validation','train',{}),('train','selection',{}),('unknown','train',{})]:
            with self.subTest(split=split,usage=usage), patch.object(Path,'open',side_effect=AssertionError('No I/O')):
                with self.assertRaises(PipelineError):
                    load_split(self.root,self.config,split=split,usage=usage,**extra)

    def test_hash_byte_pin_and_missing_file_never_fallback(self):
        original=self.manifest_path.read_bytes()
        self.manifest_path.write_bytes(original+b'\n')
        with self.assertRaisesRegex(PipelineError,'byte SHA'):read_dataset_manifest(self.root,self.config)
        self.manifest_path.write_bytes(original)
        self.config['dataset']['manifest_sha256']='0'*64
        with self.assertRaisesRegex(PipelineError,'payload SHA'):read_dataset_manifest(self.root,self.config)
        self.config['dataset']['manifest_sha256']=digest(self.m)
        path=self.root/self.m['artifacts']['train']['ref'];path.unlink()
        with self.assertRaises(FileNotFoundError):load_split(self.root,self.config,split='train',usage='train')

    def test_schema_project_scope_complete_counts_and_report_binding(self):
        original=deepcopy(self.m)
        for field,value in [('schema_version',True),('project','other'),('complete',False),('shared_membership',False)]:
            self.m=deepcopy(original);self.m[field]=value;self.rewrite_manifest()
            with self.subTest(field=field),self.assertRaises(PipelineError):read_dataset_manifest(self.root,self.config)
        self.m=deepcopy(original);self.m['artifacts']['train']['ref']='../escape.json';self.rewrite_manifest()
        with self.assertRaises(PipelineError):read_dataset_manifest(self.root,self.config)
        self.m=deepcopy(original);self.m['counts']['train']['general']+=1;self.rewrite_manifest()
        with self.assertRaises(PipelineError):verify_phase01_handoff(self.root,self.config)
        with self.assertRaises(PipelineError):read_handoff_metadata(self.root,self.config)

    def test_record_rights_provenance_evidence_count_direction_and_normalization(self):
        path=self.root/self.m['artifacts']['train']['ref'];old=path.read_bytes();manifest=deepcopy(self.m)
        mutations = [lambda v:v['records'][0].update(permitted_uses=['test']),
            lambda v:v['records'][0]['source'].update(ordinal=50),
            lambda v:v['records'][0].update(pair_id='invented'),
            lambda v:v['evidence'].clear(), lambda v:v['records'].pop(),
            lambda v:v.update(directions=['en_to_vi']),
            lambda v:v['records'][0].update(en='SYNTHETIC e\u0301'),
            lambda v:v['records'].append(deepcopy(v['records'][0]))]
        for i,mutate in enumerate(mutations):
            path.write_bytes(old);self.m=deepcopy(manifest);self.rewrite_manifest();self.change_split('train',mutate)
            with self.subTest(i=i),self.assertRaises(PipelineError):verify_phase01_handoff(self.root,self.config)

    def test_holdout_purpose_development_credit_and_membership(self):
        path=self.root/self.m['artifacts']['test']['ref'];old=path.read_bytes();manifest=deepcopy(self.m)
        for i,mutate in enumerate([lambda v:v['records'][0].update(permitted_uses=['test']),
                lambda v:v['records'][0].update(development_use=True),
                lambda v:v['evidence'].update(credit='changed notice'),
                lambda v:v['records'][0].update(en='SYNTHETIC changed source text')]):
            path.write_bytes(old);self.m=deepcopy(manifest);self.rewrite_manifest();self.change_split('test',mutate)
            with self.subTest(i=i),self.assertRaises(PipelineError):verify_phase01_handoff(self.root,self.config)

    def test_train_tamper_after_report_publication_detected(self):
        path=self.root/self.m['artifacts']['train']['ref']
        v=json.loads(path.read_bytes());v['records'][0]['en']='SYNTHETIC tampered';path.write_bytes(canonical(v))
        with self.assertRaises(PipelineError):load_split(self.root,self.config,split='train',usage='train')

    def test_explicit_integrity_rejects_cross_split_pair_ids(self):
        train=checked_document(json.loads((self.root/self.m['artifacts']['train']['ref']).read_bytes()))
        self.change_split('validation',lambda v:v['records'][0].update(pair_id=train['records'][0]['pair_id']))
        with self.assertRaises(PipelineError):verify_phase01_handoff(self.root,self.config)

    def test_audit_tamper_rejected_even_with_new_artifact_hash(self):
        path=self.root/self.m['artifacts']['audit']['ref']
        v=checked_document(json.loads(path.read_bytes()))
        job=next(iter(v['batches'].values()));job['binding_sha256']='0'*64
        atomic_document(path,v);self.m['artifacts']['audit']['sha256']=digest(v);self.rewrite_manifest()
        with self.assertRaises(PipelineError):verify_phase01_handoff(self.root,self.config)

    def test_cli_reads_explicit_train_and_does_not_return_text_or_enable_runtime(self):
        config_path=self.root/'teacher.json';config_path.write_bytes(canonical(self.config))
        before={p:p.read_bytes() for p in self.root.rglob('*.json')}
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=main(['dataset-check','--project-root',str(self.root),'--config',str(config_path),'--split','train'])
        result=json.loads(out.getvalue());self.assertEqual(code,0)
        self.assertEqual(result['records_read'],6)
        self.assertNotIn('records',result);self.assertFalse(result['training_started'])
        self.assertEqual(before,{p:p.read_bytes() for p in before})

    def test_manifest_strict_json_keys_constants_and_payload_checksum(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":Infinity}',b'{}'):
            self.manifest_path.write_bytes(raw)
            self.config['dataset']['manifest_file_sha256']=hashlib.sha256(raw).hexdigest()
            with self.subTest(raw=raw),self.assertRaises((PipelineError,ValueError)):
                read_dataset_manifest(self.root,self.config)

    def test_invalid_verification_paths_missing_or_model_claims(self):
        original=deepcopy(self.config)
        for ref in ('../escape.json','data/glossary/handoff.json'):
            self.config=deepcopy(original);self.config['dataset']['verification_ref']=ref
            with self.assertRaises(PipelineError):validate_config(self.config)
        self.config=deepcopy(original);ref=self.config['dataset']['verification_ref'];path=self.root/ref
        report=checked_document(json.loads(path.read_bytes()));report['test_evaluated']=True
        atomic_document(path,report);self.config['dataset']['verification_sha256']=digest(report)
        with self.assertRaises(PipelineError):read_handoff_metadata(self.root,self.config)

    def test_arithmetic_actual_counts_tail_and_unknown_teacher_runtime(self):
        counts={'train':dict(zip(('general','it_communication','it_technical'),(23813,23997,23981))),
                'validation':dict(zip(('general','it_communication','it_technical'),(1334,1333,1333))),
                'test':dict(zip(('general','it_communication','it_technical'),(1333,1334,1333)))}
        with patch.object(Path,'open',side_effect=AssertionError('Pure counts only')):
            stats=training_arithmetic(self.config,counts)
        self.assertEqual(stats['directed_by_split'],dict(train=143582,validation=8000,test=8000))
        self.assertEqual((stats['full_updates_per_epoch'],stats['tail_micro_batches'],stats['conditional_updates_per_epoch'],
                          stats['conditional_max_updates']),(17947,6,17948,17948))
        self.assertEqual(stats['max_directed_examples'],143582)
        self.assertFalse(stats['teacher_sampler_policy_verified'])
        self.assertIsNone(stats['vram_bytes'])


if __name__=='__main__':unittest.main()
