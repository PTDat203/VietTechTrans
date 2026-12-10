"""Manifest raw bằng fixture viết tay; không đọc raw/corpus thật."""

import ast
from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT
from .demo_dataset import setup_project
import core9.phase01.official_files as pipeline
import core9.phase01.raw_manifest as manifests
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document


class RawManifestTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.f = setup_project(self.ws, ROOT)
        self.project = self.f.project
        self.ref = 'data/datasets/fixture_v1/manifest.json'
        self.path = self.project / self.ref
        self.state = self.project / self.f.settings['run_ref'] / 'state.json'
        self.refs = []
        for g in manifests.GROUPS:
            bid = 'fixture-' + g
            ref = f'{manifests.AREA}/{g}/{bid}.json'
            p = self.project / ref
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(canonical({'batch_id': bid, 'pairs': [dict(en=f'SYNTHETIC cache {g} {i}',
                vi=f'GIẢ LẬP bộ nhớ đệm {g} {i}', group=g) for i in range(2)]}))
            self.refs.append(ref)

    def package(self, refs=None):
        self.f.actions()
        result = manifests.package_raw(self.project, self.refs if refs is None else refs, self.ref,
            name='SYNTHETIC dataset', received_from='SYNTHETIC manual unverified', execute=True)
        self.f.actions(processing=True)
        return result

    def document(self):
        return checked_document(json.loads(self.path.read_text(encoding='utf-8')))

    def process(self):
        return pipeline.process_official(self.project, manifest_ref=self.ref, execute=True)

    def test_roundtrip_explicit_manifest_clean_replay_and_original_bytes(self):
        before = {r: (self.project/r).read_bytes() for r in self.refs}
        lock = self.f.lock.read_bytes()
        report = self.package(list(reversed(self.refs)))
        self.assertEqual((report['file_count'], report['pair_count']), (3, 6))
        specs, pins, summary = manifests.manifest_inputs(self.project, self.ref)
        self.assertEqual([s['raw_ref'] for s in specs], self.refs)
        self.assertEqual(len(pins), 3)
        self.assertFalse(self.state.parent.exists())
        result = self.process()
        self.assertEqual(result['clean_by_group'], {g: 2 for g in manifests.GROUPS})
        self.assertEqual(result['selected_manifest'], summary)
        old = self.state.read_bytes()
        self.process()
        self.assertEqual(self.state.read_bytes(), old)
        self.assertEqual(self.f.lock.read_bytes(), lock)
        self.assertEqual({r: (self.project/r).read_bytes() for r in self.refs}, before)
        self.assertFalse((self.project/self.f.settings['finalized_ref']).exists())

    def test_bad_metadata_all_checked_before_raw_or_processing_write(self):
        self.package()
        original = self.document()
        for kind in ('ref', 'group', 'id', 'count', 'hash', 'duplicate', 'order', 'shape', 'project', 'stage', 'summary'):
            value = deepcopy(original)
            e = value['entries'][-1]
            if kind == 'ref': e['raw_ref'] = 'data/train/raw/trial/general/last.json'
            if kind == 'group': e['group'] = 'general'
            if kind == 'id': e['batch_id'] = 'wrong'
            if kind == 'count': e['received_pairs'] = True
            if kind == 'hash': e['raw_sha256'] = 'bad'
            if kind == 'duplicate': value['entries'].append(deepcopy(e))
            if kind == 'order': value['entries'].reverse()
            if kind == 'shape': e['extra'] = 1
            if kind == 'project': value['project'] = 'another-project'
            if kind == 'stage': value['stage'] = 'clean'
            if kind == 'summary': value['summary']['pair_count'] = 99
            atomic_document(self.path, value)
            with self.subTest(kind=kind), patch.object(manifests, '_entry', side_effect=AssertionError('No raw I/O for bad metadata')):
                with self.assertRaises(PipelineError): self.process()
            self.assertFalse(self.state.parent.exists())

    def test_valid_shape_wrong_hash_or_count_and_changed_raw_stop_before_run_io(self):
        self.package()
        original = self.document()
        for kind in ('count', 'hash', 'bytes'):
            value = deepcopy(original)
            raw = (self.project/self.refs[-1]).read_bytes()
            if kind == 'count': value['entries'][-1]['received_pairs'] = 1
            if kind == 'hash': value['entries'][-1]['raw_sha256'] = '0'*64
            if kind == 'bytes': (self.project/self.refs[-1]).write_bytes(raw+b'\n')
            value['summary'] = manifests._summary(value['entries'])
            atomic_document(self.path, value)
            with self.subTest(kind=kind), self.assertRaises(PipelineError): self.process()
            self.assertFalse(self.state.parent.exists())
            (self.project/self.refs[-1]).write_bytes(raw)

    def test_fixed_list_ignores_extra_trial_and_official_files(self):
        self.package()
        for ref in ('data/train/raw/trial/general/no.json', manifests.AREA+'/general/extra.json'):
            p=self.project/ref;p.parent.mkdir(parents=True, exist_ok=True);p.write_bytes(b'NOT JSON')
        with patch.object(Path, 'iterdir', side_effect=AssertionError('No scanning on processing')):
            report=self.process()
        self.assertEqual(report['files_used'],3)
        self.assertEqual(set(report['batches']), {'fixture-'+g for g in manifests.GROUPS})

    def test_manifest_binding_hash_corrupt_and_mixed_inputs_rejected(self):
        self.package()
        b=self.path.read_bytes();self.path.write_bytes(b.replace(b'raw_unprocessed',b'raw_unprocesseX'))
        with self.assertRaises(PipelineError): self.process()
        self.path.write_bytes(b)
        with self.assertRaises(PipelineError): pipeline.process_official(self.project, [], manifest_ref=self.ref, execute=True)
        self.assertFalse(self.state.parent.exists())

    def test_local_pending_recall_whole_manifest_reuses_preceding_committed(self):
        self.package()
        raw_reader=pipeline._raw
        def fail_second(ctx, source):
            if source['target']['group']=='it_communication': raise OSError('SYNTHETIC local read')
            return raw_reader(ctx, source)
        with patch.object(pipeline,'_raw',side_effect=fail_second), self.assertRaises(OSError): self.process()
        state=checked_document(json.loads(self.state.read_text(encoding='utf-8')))
        self.assertEqual(state['batches']['fixture-general']['counts']['accepted'],2)
        pending=state['batches']['fixture-it_communication']
        self.assertEqual(pending['status'],'pending');self.assertIsNone(pending['counts'])
        result=self.process()
        self.assertEqual(result['files_used'],3)
        self.assertEqual(result['clean_by_group'],dict.fromkeys(manifests.GROUPS,2))

    def test_change_between_preflight_and_processing_keeps_pending_no_repin(self):
        self.package()
        reader=pipeline._raw
        def changed(ctx, source):
            path=self.project/source['raw_ref'];path.write_bytes(path.read_bytes()+b'\n')
            return reader(ctx,source)
        with patch.object(pipeline,'_raw',side_effect=changed),self.assertRaisesRegex(PipelineError,'sau preflight'):
            self.process()
        state=checked_document(json.loads(self.state.read_text(encoding='utf-8')))
        pending=state['batches']['fixture-general']
        self.assertEqual(pending['status'],'pending');self.assertIsNone(pending['counts'])
        self.assertIsNone(pending['input']['raw_sha256']);self.assertEqual(state['accepted'],[])

    def test_package_immutable_guard_and_duplicate_refs_no_processing(self):
        with patch.object(manifests,'_entry',side_effect=AssertionError('No raw read')):
            with self.assertRaises(PipelineError): manifests.package_raw(self.project,self.refs,self.ref,name='x',received_from='x')
            with self.assertRaises(ValueError): manifests.package_raw(self.project,self.refs,self.ref,name='x',received_from='x',execute=True)
        self.package();before=self.path.read_bytes()
        self.package();self.assertEqual(before,self.path.read_bytes())
        with self.assertRaises(PipelineError): self.package(self.refs[:-1])
        self.assertEqual(before,self.path.read_bytes())
        with self.assertRaises(PipelineError): self.package(self.refs+self.refs[:1])
        self.assertFalse(self.state.exists())

    def test_execute_action_guards_before_manifest_io(self):
        self.package()
        with patch.object(manifests,'manifest_inputs',side_effect=AssertionError('No manifest I/O')):
            with self.assertRaises(PipelineError): pipeline.process_official(self.project,manifest_ref=self.ref)
            self.f.actions()
            with self.assertRaises(PipelineError): self.process()
        self.assertFalse(self.state.parent.exists())

    def test_bad_raw_contract_or_io_in_last_file_never_creates_processing(self):
        self.package()
        last=self.project/self.refs[-1]
        original=last.read_bytes()
        for value in (b'not JSON', b'\xff', canonical({'batch_id':'wrong','pairs':[]}),
                      canonical({'batch_id':'fixture-it_technical','pairs':[dict(en='x',vi='y',group='general')]})):
            last.write_bytes(value)
            with self.assertRaises(PipelineError): self.process()
            self.assertFalse(self.state.parent.exists())
        last.unlink()
        with self.assertRaises(OSError): self.process()
        self.assertFalse(self.state.parent.exists())
        last.write_bytes(original)

    def test_manifest_keeps_existing_zero_progress_stop_and_does_not_start_next_file(self):
        value=json.loads((self.project/self.refs[0]).read_text(encoding='utf-8'))
        value['pairs']=[dict(en='https://a.example',vi='https://b.example',group='general')]
        (self.project/self.refs[0]).write_bytes(canonical(value))
        self.package()
        result=self.process()
        self.assertEqual(result['stop_reason'],'zero_progress')
        self.assertEqual(result['files_used'],1)
        self.assertEqual(result['unprocessed_inputs'],self.refs[1:])
        self.assertEqual(result['batches']['fixture-general']['counts']['screened_out'],1)
        self.assertEqual(result['clean_by_group'],dict.fromkeys(manifests.GROUPS,0))

    def test_package_interrupted_publication_resumes_same_bytes(self):
        self.f.actions()
        publish=manifests.immutable_bytes
        def interrupted(path,raw):
            if path.name=='README.md': raise OSError('SYNTHETIC publish interruption')
            return publish(path,raw)
        with patch.object(manifests,'immutable_bytes',side_effect=interrupted),self.assertRaises(OSError):
            self.package()
        original=self.path.read_bytes()
        self.assertFalse(self.path.with_name('README.md').exists())
        self.assertFalse((self.project/manifests.AREA/'.writer').exists())
        self.package()
        self.assertEqual(self.path.read_bytes(),original)
        self.assertTrue(self.path.with_name('README.md').exists())

    def test_relocated_command_keeps_known_legacy_package_readme_immutable(self):
        self.package()
        readme = self.path.with_name('README.md')
        new = readme.read_bytes()
        self.assertIn(b'scripts/phase01/dataset.py', new)
        old = new.replace(b'scripts/phase01/dataset.py', b'process_official.py')
        readme.write_bytes(old)
        manifest = self.path.read_bytes()
        self.package()
        self.assertEqual(readme.read_bytes(), old)
        self.assertEqual(self.path.read_bytes(), manifest)
        readme.write_bytes(b'SYNTHETIC conflicting notice')
        with self.assertRaises(PipelineError): self.package()
        self.assertEqual(readme.read_bytes(), b'SYNTHETIC conflicting notice')

    def test_notebook_manifest_optional_calls_same_api_only_on_fixture(self):
        self.package()
        nb=json.loads((ROOT/'notebooks/phase01/lam_sach.ipynb').read_text(encoding='utf-8'))
        source=''.join(next(c for c in nb['cells'] if c.get('id')=='official-file-manual-run')['source'])
        tree=ast.parse(source)
        parameters={'CHAY_OFFICIAL':True,'THAO_TAC_OFFICIAL':'process','MANIFEST_OFFICIAL':self.ref}
        for node in tree.body:
            if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in parameters:
                node.value=ast.Constant(parameters[node.targets[0].id])
        ast.fix_missing_locations(tree)
        namespace={'ROOT':self.project,'json':json}
        with patch.object(pipeline,'finalize_official',side_effect=AssertionError('No finalize')), \
             patch.object(pipeline,'export_official',side_effect=AssertionError('No export')),contextlib.redirect_stdout(io.StringIO()):
            exec(compile(tree,'synthetic-manifest-notebook','exec'),namespace)
        self.assertEqual(namespace['ket_qua_official']['files_used'],3)

    def test_cli_explicit_manifest(self):
        self.package()
        spec=importlib.util.spec_from_file_location('synthetic_manifest_cli',ROOT/'scripts/phase01/dataset.py')
        cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            status=cli.main(['process','--project-root',str(self.project),'--manifest',self.ref,'--execute'])
        self.assertEqual(status,0);self.assertEqual(json.loads(output.getvalue())['files_used'],3)
