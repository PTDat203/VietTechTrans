"""Reader và cập nhật sau bản sửa; chỉ source/model response giả lập viết tay."""

from copy import deepcopy
import importlib.util
import io
import contextlib
import json
import unittest
import unicodedata
from pathlib import Path
from unittest.mock import patch

from . import test_glossary_batches as fixtures
from .test_pipeline import ROOT
from core9.phase01 import glossary_package as package
from core9.phase01 import glossary_revision as revision
from core9.phase01 import glossary_reader as reader
from core9.phase01.glossary_reader import read_glossary
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest


class GlossaryReaderTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.CleanGlossaryBatchTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        if hasattr(self, 'session_override'):
            self.f.session = self.session_override
            self.f.output = self.f.project / self.session_override
        self.root=self.f.project;self.session=self.f.session;self.output=self.f.output
        payload=deepcopy(self.f.fixture.payload)
        for row in payload['accepted']:
            if row['group']!='general':
                row['en']='SYNTHETIC cache removed obsolete newterm shared memory C++ '+row['pair_id']
                row['vi']='GIẢ LẬP bộ nhớ đệm khóa loại mục loại mục mới điện toán '+row['pair_id']
        self.f.fixture.pin_train(payload);self.f.settings(pairs_per_batch=1);self.f.prepare()
        self.terms=[('en','cache'),('vi','bộ nhớ đệm'),('en','removed'),('en','obsolete'),
                    ('vi','khóa loại'),('vi','mục loại')]
        first=[self.entry(lang,term,1) for lang,term in self.terms]
        self.receive(1,first);self.update(1)
        self.receive(2,[self.entry('en','shared memory',2),self.entry('vi','điện toán',2)]);self.update(2)
        self.base=checked_document(json.loads((self.output/'package.json').read_bytes()))
        self.ref=self.session+'/corrections/r02';self.folder=self.root/self.ref;self.folder.mkdir(parents=True)
        manifest=json.loads((self.output/'manifest.json').read_bytes())
        batch=json.loads((self.root/manifest['batches'][0]['input_ref']).read_bytes())
        request={'request_id':'SYNTHETIC-r02','rules':[],'findings':[],'response_template':{},'items':[
            {'entry':e,'source_version':1,'source_entry_index_1based':i,'contexts':batch['pairs']}
            for i,e in enumerate(first,1)]}
        response={'request_id':'SYNTHETIC-r02','decisions':[]}
        for i,e in enumerate(first):
            after={**e,'definition_en':'SYNTHETIC revised label','definition_vi':'GIẢ LẬP cụm sửa'} if i<2 else None
            response['decisions'].append({'language':e['language'],'term':e['term'],
                'action':'replace' if i<2 else 'remove','entry':after,'reason':'SYNTHETIC scope decision'})
        (self.folder/'request.json').write_bytes(canonical(request));(self.folder/'response.json').write_bytes(canonical(response))
        binding={'schema_version':1,'request_id':request['request_id'],'request_sha256':digest(request),
            'base_package_ref':self.session+'/package.json','base_package_sha256':digest(self.base),
            'base_package_file_sha256':package._sha((self.output/'package.json').read_bytes()),
            'base_version':2,'revision':'r02','manifest_sha256':self.base['manifest_sha256'],
            'expected_response_ref':self.ref+'/response.json','expected_model':'gpt-6-luna','expected_effort':'low',
            'runtime_verified':False}
        atomic_document(self.folder/'binding.json',binding)
        revision.publish_revision(self.root,session_ref=self.session,revision_ref=self.ref,execute=True)
        self.descriptor={'schema_version':1,'session_ref':self.session,'package_ref':self.ref+'/package.json',
            'package_sha256':digest(checked_document(json.loads((self.folder/'package.json').read_bytes()))),
            'package_file_sha256':package._sha((self.folder/'package.json').read_bytes()),
            'update_ref':self.session+'/updates/r02'}
        self.binding_path=self.root/'configs/phase01/active_glossary.json';self.save_binding()
        self.protected={p:p.read_bytes() for p in self.output.rglob('*.json') if 'updates' not in p.parts}

    def save_binding(self):self.binding_path.write_bytes(canonical(self.descriptor))

    def entry(self,lang,term,version):
        return {'language':lang,'term':term,'translation':'GIẢ LẬP dịch' if lang=='en' else 'SYNTHETIC term',
            'groups':['it_communication' if version<=2 else 'it_technical'],
            'definition_en':'SYNTHETIC old label','definition_vi':'GIẢ LẬP cụm cũ'}

    def receive(self,version,entries):
        ref=f'{self.session}/inbox/glossary-v{version:06d}.json';p=self.root/ref;p.parent.mkdir(exist_ok=True)
        p.write_bytes(canonical({'schema_version':2,'batch_id':f'clean-batch-{version:06d}',
                                'version':version,'entries':entries}))
        return ref

    def update(self,version,**kwargs):
        return package.update_glossary_package(self.root,session_ref=self.session,version=version,
            response_ref=f'{self.session}/inbox/glossary-v{version:06d}.json',execute=True,**kwargs)

    def read(self):return read_glossary(self.root,session_ref=self.session)

    def next_input(self):
        return self.receive(3,[*[self.entry(lang,term.upper() if lang=='en' else unicodedata.normalize('NFD',term).replace(' ','  '),3) for lang,term in self.terms],
            self.entry('en','newterm',3),self.entry('vi','mục mới',3)])

    def test_reader_checks_revision_without_action_or_any_output(self):
        path=self.root/'configs/phase01/project.toml'
        path.write_text(path.read_text(encoding='utf-8').replace('glossary = true','glossary = false'),encoding='utf-8')
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with (patch.object(package,'atomic_document',side_effect=AssertionError('No writer')),
              patch.object(revision,'atomic_document',side_effect=AssertionError('No writer'))):
            result=self.read()
        self.assertEqual((result['version'],len(result['entries']),len(result['excluded_keys'])),(2,4,4))
        self.assertEqual(result['package_ref'],self.descriptor['package_ref'])
        self.assertFalse((self.output/'updates').exists())
        self.assertEqual(before,{p:p.read_bytes() for p in before})

    def test_next_batch_keeps_fixed_definitions_blocks_removed_and_adds_only_new_terms(self):
        original=self.read()['entries'];self.next_input();result=self.update(3)
        self.assertEqual((result['version'],result['entries'],result['added'],result['duplicates'],result['excluded']),
                         (3,6,2,2,4))
        after=self.read();self.assertEqual(after['entries'][:4],original)
        self.assertEqual([e['term'] for e in after['entries'][4:]],['newterm','mục mới'])
        self.assertEqual(self.protected,{p:p.read_bytes() for p in self.protected})
        current=self.root/result['package_ref'];raw=current.read_bytes();replay=self.update(3)
        self.assertTrue(replay['replayed']);self.assertEqual(current.read_bytes(),raw)
        self.assertEqual(self.read()['version'],3)

    def test_replay_base_batch_does_not_advance_version_or_create_update_folder(self):
        result=self.update(1)
        self.assertEqual((result['version'],result['entries'],result['added']),(2,4,0))
        self.assertTrue(result['replayed']);self.assertFalse((self.output/'updates').exists())

    def test_reader_rejects_wrong_pins_scope_output_and_config_loss_does_not_write_base(self):
        original=deepcopy(self.descriptor)
        for k,v in [('package_sha256','0'*64),('package_file_sha256','0'*64),
                    ('session_ref','data/glossary/other'),('package_ref','../escape.json'),
                    ('update_ref',self.session),('update_ref',self.ref),('schema_version',True)]:
            self.descriptor=deepcopy(original);self.descriptor[k]=v;self.save_binding()
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):self.read()
        self.descriptor=original;self.save_binding();self.binding_path.unlink();self.next_input()
        with self.assertRaisesRegex(PipelineError,'cần binding_ref'):self.update(3)
        self.assertEqual(self.protected[self.output/'package.json'],(self.output/'package.json').read_bytes())

    def test_reader_rebuilds_revision_after_tampered_payload_and_recomputed_pins(self):
        p=self.folder/'package.json';value=checked_document(json.loads(p.read_bytes()))
        value['entries'][0]['definition_en']='SYNTHETIC fabricated label';atomic_document(p,value)
        self.descriptor.update(package_sha256=digest(value),package_file_sha256=package._sha(p.read_bytes()));self.save_binding()
        with self.assertRaisesRegex(PipelineError,'base/correction/nguồn'):self.read()

    def test_correction_request_and_base_tampering_are_not_hidden_by_package_hash(self):
        for name in ('correction.json','request.json'):
            p=self.folder/name;raw=p.read_bytes();value=json.loads(raw)
            if name=='request.json':p.write_bytes(raw+b' ')
            else:value['counts']['remove']+=1;atomic_document(p,{k:v for k,v in value.items() if k!='content_sha256'})
            with self.subTest(name=name),self.assertRaises(PipelineError):self.read()
            p.write_bytes(raw)
        p=self.output/'package.json';p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(PipelineError):self.read()

    def test_tail_delta_tampering_and_changed_replayed_input_stop(self):
        ref=self.next_input();self.update(3)
        current=self.root/self.descriptor['update_ref']/'package.json';before=current.read_bytes()
        payload=checked_document(json.loads(before));payload['revision_binding']['schema_version']=True
        atomic_document(current,payload)
        with self.assertRaises(PipelineError):self.read()
        current.write_bytes(before)
        delta=self.root/self.descriptor['update_ref']/'versions/glossary-v000003.json';raw=delta.read_bytes()
        value=json.loads(raw);value['excluded']=0;delta.write_bytes(canonical(value))
        with self.assertRaises(PipelineError):self.read()
        with self.assertRaises(PipelineError):self.update(3)
        delta.write_bytes(raw)
        p=self.root/ref;p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(PipelineError):self.update(3)
        self.assertFalse((self.output/'.writer').exists())

    def test_contract_error_does_not_commit_or_hide_behind_excluded_key(self):
        self.next_input();p=self.root/f'{self.session}/inbox/glossary-v000003.json';v=json.loads(p.read_bytes())
        v['entries'][2]['translation']='';p.write_bytes(canonical(v))
        with self.assertRaises(PipelineError):self.update(3)
        self.assertEqual(self.read()['version'],2)
        self.assertFalse((self.root/self.descriptor['update_ref']/'package.json').exists())
        self.assertFalse((self.output/'.writer').exists())

    def test_local_commit_failure_resumes_same_raw_delta_and_preserves_seed(self):
        self.next_input();real=package.atomic_document
        def failed(path,value,**kwargs):
            if path.name=='package.json':raise PermissionError('SYNTHETIC local I/O')
            return real(path,value,**kwargs)
        with patch.object(package,'atomic_document',side_effect=failed):
            with self.assertRaises(PermissionError):self.update(3)
        self.assertFalse((self.output/'.writer').exists());self.assertEqual(self.read()['version'],2)
        delta=self.root/self.descriptor['update_ref']/'versions/glossary-v000003.json';raw=delta.read_bytes()
        with self.assertRaises(PipelineError):self.update(4)
        result=self.update(3);self.assertEqual((result['version'],result['entries']),(3,6))
        self.assertEqual(delta.read_bytes(),raw)
        self.assertEqual(self.protected,{p:p.read_bytes() for p in self.protected})

    def test_partial_delta_is_local_error_and_never_replaced(self):
        self.next_input();delta=self.root/self.descriptor['update_ref']/'versions/glossary-v000003.json'
        delta.parent.mkdir(parents=True);delta.write_bytes(b'{')
        with self.assertRaises(PipelineError):self.update(3)
        self.assertEqual(delta.read_bytes(),b'{');self.assertEqual(self.read()['version'],2)
        self.assertFalse((self.output/'.writer').exists())

    def test_live_writer_execute_and_wrong_response_path_guards(self):
        writer=self.output/'.writer';writer.write_text('SYNTHETIC writer',encoding='utf-8')
        with patch.object(Path,'open',side_effect=AssertionError('No state/source I/O')):
            with self.assertRaises(PipelineError):self.read()
            with self.assertRaises(PipelineError):
                package.update_glossary_package(self.root,session_ref=self.session,version=3,
                    response_ref='../outside',execute=False)
        writer.unlink();self.next_input()
        with self.assertRaises(ValueError):
            package.update_glossary_package(self.root,session_ref=self.session,version=3,
                response_ref='../outside',execute=True)
        p=self.root/'configs/phase01/project.toml'
        p.write_text(p.read_text(encoding='utf-8').replace('glossary = true','glossary = false'),encoding='utf-8')
        with self.assertRaises(PipelineError):self.update(3)

    def test_cli_and_range_use_same_selected_revision(self):
        ref=self.next_input()
        spec=importlib.util.spec_from_file_location('glossary_update_bound',ROOT/'scripts/phase01/glossary_update.py')
        script=importlib.util.module_from_spec(spec);spec.loader.exec_module(script)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            code=script.main(['--project-root',str(self.root),'--session-ref',self.session,
                '--version','3','--response-ref',ref,'--execute'])
        self.assertEqual(code,0);self.assertEqual(json.loads(output.getvalue())['excluded'],4)
        result=package.update_glossary_range(self.root,session_ref=self.session,first_version=3,last_version=3,
            execute=True,binding_ref='configs/phase01/active_glossary.json')
        self.assertTrue(result[0]['replayed']);self.assertEqual(self.read()['version'],3)

    def test_only_excluded_and_existing_terms_still_commit_batch_without_resurrection(self):
        self.receive(3,[self.entry(lang,term,3) for lang,term in self.terms])
        result=self.update(3)
        self.assertEqual((result['version'],result['added'],result['duplicates'],result['excluded']),(3,0,2,4))
        self.assertEqual(len(self.read()['entries']),4)

    def test_reader_does_not_return_counts_when_package_changes_during_read(self):
        self.next_input();result=self.update(3);path=self.root/result['package_ref']
        original=reader._load_package
        def changed(ctx):
            loaded=original(ctx);path.write_bytes(path.read_bytes()+b' ');return loaded
        with patch.object(reader,'_load_package',side_effect=changed):
            with self.assertRaisesRegex(PipelineError,'đổi trong khi đọc'):self.read()

    def test_default_binding_only_selects_its_named_session(self):
        other='data/glossary/legacy-other'
        self.f.prepare(session_ref=other)
        ref=other+'/inbox/glossary-v000001.json';p=self.root/ref;p.parent.mkdir()
        p.write_bytes(canonical({'schema_version':2,'batch_id':'clean-batch-000001','version':1,
                                'entries':[self.entry('en','cache',1)]}))
        before=(self.output/'package.json').read_bytes();selected=self.binding_path.read_bytes()
        result=package.update_glossary_package(self.root,session_ref=other,version=1,response_ref=ref,execute=True)
        self.assertEqual(result['version'],1);self.assertEqual(result['package_ref'],other+'/package.json')
        self.assertEqual((self.output/'package.json').read_bytes(),before)
        self.assertEqual(self.binding_path.read_bytes(),selected)
