"""Bản sửa glossary: fixture viết tay, không gọi model hoặc dữ liệu thật."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from . import test_glossary_package as fixtures
from core9.phase01 import glossary_revision as revision
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest


class GlossaryRevisionTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.GlossaryPackageTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.root=self.f.project;self.session=self.f.session
        self.f.apply(1,[self.f.entry()]);self.f.apply(2,[self.f.entry('newterm',version=2)])
        self.base=self.f.current();self.base_path=self.f.output/'package.json';self.base_raw=self.base_path.read_bytes()
        self.ref=self.session+'/corrections/r01';self.folder=self.root/self.ref;self.folder.mkdir(parents=True)
        manifest=json.loads((self.f.output/'manifest.json').read_bytes())
        self.request={'request_id':'SYNTHETIC-fix','rules':[],'findings':[],'response_template':{},'items':[]}
        for version,entry in enumerate(self.base['entries'],1):
            batch=json.loads((self.root/manifest['batches'][version-1]['input_ref']).read_bytes())
            self.request['items'].append({'entry':entry,'source_version':version,'source_entry_index_1based':1,
                                         'contexts':batch['pairs'][:1]})
        self.binding={'schema_version':1,'request_id':'SYNTHETIC-fix','request_sha256':digest(self.request),
            'base_package_ref':self.session+'/package.json','base_package_sha256':digest(self.base),
            'base_package_file_sha256':revision._sha(self.base_raw),'base_version':2,'revision':'r01',
            'manifest_sha256':self.base['manifest_sha256'],'expected_response_ref':self.ref+'/response.json',
            'expected_model':'gpt-6-luna','expected_effort':'low','runtime_verified':False}
        self.response={'request_id':'SYNTHETIC-fix','decisions':[
            {'language':e['language'],'term':e['term'],'action':'keep','entry':deepcopy(e),'reason':'SYNTHETIC giữ đúng'}
            for e in self.base['entries']]}
        self.save()

    def save(self):
        (self.folder/'request.json').write_bytes(canonical(self.request))
        self.binding['request_sha256']=digest(self.request)
        atomic_document(self.folder/'binding.json',self.binding)
        (self.folder/'response.json').write_bytes(canonical(self.response))

    def publish(self,**kwargs):
        return revision.publish_revision(self.root,session_ref=self.session,revision_ref=self.ref,execute=True,**kwargs)

    def test_replace_remove_and_replay_preserve_all_original_bytes(self):
        one,two=self.response['decisions']
        one['action']='replace';one['entry']['definition_vi']='GIẢ LẬP định nghĩa sửa'
        two.update(action='remove',entry=None);self.save()
        protected={p:p.read_bytes() for p in self.f.output.rglob('*.json') if not p.is_relative_to(self.folder)}
        result=self.publish();self.assertEqual((result['version'],result['replace'],result['remove'],result['after']),(2,1,1,1))
        value=checked_document(json.loads((self.folder/'package.json').read_bytes()))
        self.assertEqual(value['entries'],[one['entry']]);self.assertEqual(value['version'],2)
        self.assertEqual(value['kind'],'glossary-corrected-package')
        before=(self.folder/'package.json').read_bytes();self.assertTrue(self.publish()['replayed'])
        self.assertEqual(before,(self.folder/'package.json').read_bytes())
        self.assertEqual(protected,{p:p.read_bytes() for p in protected})
        self.assertFalse((self.f.output/'.writer').exists())

    def test_unrelated_first_entry_stays_exact_and_no_new_key_or_group(self):
        self.response['decisions'][0]['action']='remove';self.response['decisions'][0]['entry']=None;self.save()
        self.publish()
        value=checked_document(json.loads((self.folder/'package.json').read_bytes()))
        self.assertEqual(value['entries'],[self.base['entries'][1]])
        self.assertEqual(self.base_path.read_bytes(),self.base_raw)

    def test_bad_response_scope_definition_group_duplicate_missing_and_shape_stop(self):
        original=deepcopy(self.response)
        changes=[lambda r:r.update(request_id='wrong'),lambda r:r['decisions'][0].update(term='new key'),
            lambda r:r['decisions'].append(deepcopy(r['decisions'][0])),lambda r:r['decisions'].pop(),
            lambda r:r['decisions'][0].update(extra=1),lambda r:r['decisions'][0].update(action=[]),
            lambda r:r['decisions'][0].update(action='replace',entry={**self.base['entries'][0], 'groups':['it_technical']}),
            lambda r:r['decisions'][0].update(action='replace',entry={**self.base['entries'][0], 'translation':''}),
            lambda r:r['decisions'][0].update(action='replace',entry={**self.base['entries'][0], 'definition_en':'word '*9})]
        for i,change in enumerate(changes):
            self.response=deepcopy(original);change(self.response);self.save()
            with self.subTest(i=i),self.assertRaises(PipelineError):self.publish()
            self.assertFalse((self.folder/'package.json').exists())
            self.assertFalse((self.f.output/'.writer').exists())
            self.assertEqual(self.base_path.read_bytes(),self.base_raw)

    def test_wrong_request_hash_source_context_or_base_bytes_stops(self):
        (self.folder/'request.json').write_bytes(canonical(self.request)+b' ')
        with self.assertRaisesRegex(PipelineError,'Request sửa khác pin'):self.publish()
        self.save();original=deepcopy(self.request)
        self.request['items'][0]['contexts']=[{'pair_id':'SYNTHETIC outside'}];self.save()
        with self.assertRaises(PipelineError):self.publish()
        self.request=original;self.save();self.base_path.write_bytes(self.base_raw+b' ')
        with self.assertRaises(PipelineError):self.publish()
        self.assertFalse((self.folder/'package.json').exists())

    def test_local_failure_recovery_no_overwrite_or_new_batch(self):
        real=revision.atomic_document
        def fail_package(path,value,**kwargs):
            if path.name=='package.json':raise PermissionError('SYNTHETIC local I/O')
            return real(path,value,**kwargs)
        with patch.object(revision,'atomic_document',side_effect=fail_package):
            with self.assertRaises(PermissionError):self.publish()
        self.assertTrue((self.folder/'correction.json').exists())
        self.assertFalse((self.folder/'package.json').exists());self.assertFalse((self.f.output/'.writer').exists())
        correction=(self.folder/'correction.json').read_bytes();self.publish()
        self.assertEqual((self.folder/'correction.json').read_bytes(),correction)
        self.response['decisions'][0]['reason']='SYNTHETIC changed bytes';self.save()
        with self.assertRaises(PipelineError):self.publish()
        self.assertEqual(self.base_path.read_bytes(),self.base_raw)

    def test_guard_closed_and_outside_revision_path(self):
        with patch.object(revision,'_load_package',side_effect=AssertionError('No base read')):
            with self.assertRaises(PipelineError):
                revision.publish_revision(self.root,session_ref=self.session,revision_ref=self.ref,execute=False)
            with self.assertRaises(PipelineError):
                revision.publish_revision(self.root,session_ref=self.session,revision_ref='../escape',execute=True)

    def test_one_time_format_fix_changes_only_authorized_vi_definitions(self):
        original=deepcopy(self.response);fixed=deepcopy(original);fixed['request_id']='SYNTHETIC-fix02'
        allowed={(d['language'],d['term']) for d in original['decisions']}
        for d in fixed['decisions']:d['entry']['definition_vi']='GIẢ LẬP cụm rút gọn'
        revision.validate_format_fix(original,fixed,request_id='SYNTHETIC-fix02',allowed_terms=allowed)
        mutations=[lambda x:x['decisions'][0].update(reason='different'),
            lambda x:x['decisions'][0]['entry'].update(definition_en='different'),
            lambda x:x['decisions'][0]['entry'].update(translation='different'),
            lambda x:x['decisions'].reverse(),lambda x:x.update(request_id='wrong')]
        for i,mutate in enumerate(mutations):
            bad=deepcopy(fixed);mutate(bad)
            with self.subTest(i=i),self.assertRaises(PipelineError):
                revision.validate_format_fix(original,bad,request_id='SYNTHETIC-fix02',allowed_terms=allowed)
