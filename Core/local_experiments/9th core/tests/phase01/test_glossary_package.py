"""Gói glossary chỉ thêm mới; mọi file và câu bên dưới là fixture giả."""

from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unicodedata
import unittest
from unittest.mock import patch

from . import test_glossary_batches as fixtures
from .test_pipeline import ROOT
from core9.phase01 import glossary_package as package
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest


class GlossaryPackageTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.CleanGlossaryBatchTests()
        self.fixture.setUp()
        self.project = self.fixture.project
        self.session = self.fixture.session
        self.output = self.fixture.output
        self.fixture.settings(pairs_per_batch=2)
        payload = deepcopy(self.fixture.fixture.payload)
        for row in payload['accepted']:
            if row['group'] in ('it_communication', 'it_technical'):
                row['en'] = f"SYNTHETIC Cache shared memory C++ C# .NET newterm {row['pair_id']}"
                row['vi'] = f"GIẢ LẬP bộ nhớ đệm điện toán {row['pair_id']}"
        self.fixture.fixture.pin_train(payload)
        self.fixture.prepare()

    def tearDown(self):
        self.fixture.tearDown()

    def entry(self, term='cache', *, language='en', version=1, **changes):
        value = {'language': language, 'term': term,
                 'translation': 'bộ nhớ đệm' if language == 'en' else 'cache',
                 'groups': ['it_communication' if version == 1 else 'it_technical'],
                 'definition_en': 'SYNTHETIC technical term', 'definition_vi': 'GIẢ LẬP thuật ngữ'}
        value.update(changes)
        return value

    def response(self, version, entries):
        ref = f'{self.session}/inbox/glossary-v{version:06d}.json'
        path = self.project / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        value = {'schema_version': 2, 'batch_id': f'clean-batch-{version:06d}', 'version': version, 'entries': entries}
        path.write_bytes(canonical(value))
        return ref

    def apply(self, version, entries=None, **changes):
        if entries is not None:
            ref = self.response(version, entries)
        else:
            ref = f'{self.session}/inbox/glossary-v{version:06d}.json'
        args = dict(session_ref=self.session, version=version, response_ref=ref, execute=True)
        args.update(changes)
        return package.update_glossary_package(self.project, **args)

    def current(self):
        return checked_document(json.loads((self.output / 'package.json').read_text(encoding='utf-8')))

    def test_new_batch_appends_only_new_terms_and_keeps_old_entries(self):
        result = self.apply(1, [self.entry(), self.entry('CACHE')])
        self.assertEqual((result['version'], result['added'], result['duplicates'], result['entries']), (1, 1, 1, 1))
        old = deepcopy(self.current()['entries'][0])
        delta1 = (self.output / 'versions/glossary-v000001.json').read_bytes()
        result = self.apply(2, [self.entry(version=2, translation='bản dịch khác', definition_en='Different later label'),
                                *[self.entry(term, version=2) for term in ('newterm', 'C++', 'C#', '.NET')]])
        self.assertEqual((result['version'], result['added'], result['duplicates'], result['entries']), (2, 4, 1, 5))
        self.assertTrue(result['complete'])
        current = self.current()
        self.assertEqual(current['entries'][0], old)
        self.assertEqual((self.output / 'versions/glossary-v000001.json').read_bytes(), delta1)
        delta2 = json.loads((self.output / 'versions/glossary-v000002.json').read_text(encoding='utf-8'))
        self.assertEqual([e['term'] for e in delta2['entries']], ['newterm', 'C++', 'C#', '.NET'])
        self.assertEqual(len({package.term_key(e['language'], e['term']) for e in current['entries']}), 5)

    def test_unicode_case_and_whitespace_dedup_keep_languages_distinct(self):
        first = [self.entry('shared memory'), self.entry('điện toán', language='vi'), self.entry('Cache')]
        self.apply(1, first)
        old = deepcopy(self.current()['entries'])
        decomposed = unicodedata.normalize('NFD', 'điện toán')
        result = self.apply(2, [self.entry('SHARED   MEMORY', version=2),
                               self.entry(decomposed, language='vi', version=2),
                               self.entry('cache', version=2), self.entry('bộ nhớ đệm', language='vi', version=2)])
        self.assertEqual((result['added'], result['duplicates'], result['entries']), (1, 3, 4))
        self.assertEqual(self.current()['entries'][:3], old)
        self.assertNotEqual(package.term_key('en', 'cache'), package.term_key('vi', 'cache'))
        self.assertNotEqual(package.term_key('en', 'C++'), package.term_key('en', 'C#'))

    def test_duplicate_only_batch_increments_version_without_new_data(self):
        self.apply(1, [self.entry()])
        old = deepcopy(self.current()['entries'])
        result = self.apply(2, [self.entry('CACHE', version=2), self.entry(version=2)])
        self.assertEqual((result['version'], result['added'], result['duplicates'], result['entries']), (2, 0, 2, 1))
        self.assertEqual(self.current()['entries'], old)
        self.assertEqual(json.loads((self.output / 'versions/glossary-v000002.json').read_text(encoding='utf-8'))['entries'], [])

    def test_empty_valid_output_counts_batch_without_claiming_terms_found(self):
        result = self.apply(1, [])
        self.assertEqual((result['version'], result['entries'], result['added']), (1, 0, 0))
        self.assertFalse(result['complete'])
        self.assertFalse(result['runtime_verified'])

    def test_replay_old_batch_never_increments_or_rewrites_package(self):
        self.apply(1, [self.entry()])
        self.apply(2, [self.entry('newterm', version=2)])
        before = {p: p.read_bytes() for p in self.output.rglob('*.json')}
        result = self.apply(1)
        self.assertEqual((result['version'], result['added'], result['entries']), (2, 0, 2))
        self.assertTrue(result['replayed'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.rglob('*.json')})

    def test_replayed_batch_with_changed_bytes_is_rejected(self):
        self.apply(1, [self.entry()])
        before = (self.output / 'package.json').read_bytes()
        self.response(1, [self.entry(definition_en='Later changed label')])
        with self.assertRaisesRegex(PipelineError, 'bytes khác'):
            self.apply(1)
        self.assertEqual((self.output / 'package.json').read_bytes(), before)

    def test_cannot_skip_batch_or_use_wrong_output_filename(self):
        with self.assertRaisesRegex(PipelineError, 'batch kế tiếp'):
            self.apply(2, [self.entry(version=2)])
        self.response(1, [self.entry()])
        with self.assertRaisesRegex(PipelineError, 'đúng tên file'):
            self.apply(1, response_ref=f'{self.session}/inbox/glossary-v000002.json')
        self.assertFalse((self.output / 'package.json').exists())
        self.assertFalse((self.output / 'responses').exists())

    def test_hallucinated_term_is_archived_but_never_committed_or_replaced(self):
        ref = self.response(1, [self.entry(), self.entry('NOT_IN_THE_CLEAN_BATCH')])
        before = (self.project / ref).read_bytes()
        with self.assertRaisesRegex(PipelineError, 'không xuất hiện'):
            self.apply(1)
        archived = self.output / 'responses/glossary-v000001.json'
        self.assertEqual(archived.read_bytes(), before)
        self.assertFalse((self.output / 'package.json').exists())
        self.assertFalse((self.output / 'versions').exists())
        self.response(1, [self.entry()])
        with self.assertRaisesRegex(PipelineError, 'khác nội dung'):
            self.apply(1)
        self.assertEqual(archived.read_bytes(), before)

    def test_bad_header_definition_and_group_fail_validation(self):
        ctx = package._context(self.project, self.session, True)
        _, batch = package._batch(ctx, 1)
        valid = {'schema_version': 2, 'batch_id': batch['batch_id'], 'version': 1, 'entries': [self.entry()]}
        variants = []
        for version in (True, 2):
            value = deepcopy(valid)
            value['version'] = version
            variants.append(value)
        for field, invalid in (('definition_en', 'x' * 65), ('definition_vi', 'a b c d e f g h i'),
                               ('groups', ['it_technical']), ('language', 'other'), ('definition_vi', None)):
            value = deepcopy(valid)
            value['entries'][0][field] = invalid
            variants.append(value)
        for value in variants:
            with self.subTest(value=value), self.assertRaises(PipelineError):
                package._response(canonical(value), batch, ctx['settings'])
        with self.assertRaises(ValueError):
            package._response(b'{"version":1,"version":1}', batch, ctx['settings'])

    def test_package_entry_tampering_even_with_recomputed_hash_is_detected(self):
        self.apply(1, [self.entry()])
        original = self.current()
        for field in ('definition_en', 'translation'):
            value = deepcopy(original)
            value['entries'][0][field] = 'Tampered current label'
            atomic_document(self.output / 'package.json', value)
            with self.subTest(field=field), self.assertRaisesRegex(PipelineError, 'lịch sử chỉ thêm mới'):
                self.apply(2, [self.entry('newterm', version=2)])
            self.assertFalse((self.output / 'versions/glossary-v000002.json').exists())

    def test_both_translation_directions_round_trip_without_entry_links(self):
        entries = [self.entry(), self.entry('bộ nhớ đệm', language='vi'), self.entry('C++', translation='C++')]
        ref = self.response(1, entries)
        raw = (self.project / ref).read_bytes()
        result = self.apply(1)
        self.assertEqual((result['added'], result['duplicates']), (3, 0))
        self.assertEqual(self.current()['schema_version'], 2)
        self.assertEqual(self.current()['entries'], entries)
        delta = json.loads((self.output / 'versions/glossary-v000001.json').read_bytes())
        self.assertEqual(delta['schema_version'], 2)
        self.assertEqual(delta['entries'], entries)
        self.assertEqual((self.output / 'responses/glossary-v000001.json').read_bytes(), raw)
        self.assertTrue(self.apply(1)['replayed'])
        self.apply(2, [self.entry('CACHE', version=2, translation='bản dịch khác')])
        self.assertEqual(self.current()['entries'], entries)

    def test_translation_required_text_single_line_in_both_languages(self):
        ctx = package._context(self.project, self.session, True)
        _, batch = package._batch(ctx, 1)
        for language, term in (('en', 'cache'), ('vi', 'bộ nhớ đệm')):
            original = self.entry(term, language=language)
            missing = deepcopy(original)
            missing.pop('translation')
            variants = [missing]
            for invalid in (None, 7, [], '', '  ', ' cache', 'cache ', 'cache\nterm',
                            'cache\rterm', 'cache\u2028term', 'cache\x00term', '\ufffd'):
                variants.append({**original, 'translation': invalid})
            variants.append({**original, 'linked_entry_id': 'unrequested-link'})
            for entry in variants:
                with self.subTest(language=language, entry=entry), self.assertRaises(PipelineError):
                    package._response(canonical({**batch['response_template'], 'entries': [entry]}), batch, ctx['settings'])

    def test_invalid_translation_never_commits_part_of_batch(self):
        self.apply(1, [self.entry()])
        before = (self.output / 'package.json').read_bytes()
        ref = self.response(2, [self.entry('newterm', version=2),
                                self.entry('bộ nhớ đệm', language='vi', version=2, translation=None)])
        raw = (self.project / ref).read_bytes()
        with self.assertRaises(PipelineError):
            self.apply(2)
        self.assertEqual((self.output / 'package.json').read_bytes(), before)
        self.assertFalse((self.output / 'versions/glossary-v000002.json').exists())
        self.assertEqual((self.output / 'responses/glossary-v000002.json').read_bytes(), raw)

    def test_schema_one_without_translation_is_not_silently_upgraded(self):
        ctx = package._context(self.project, self.session, True)
        _, batch = package._batch(ctx, 1)
        old_entry = self.entry()
        old_entry.pop('translation')
        with self.assertRaises(PipelineError):
            package._response(canonical({**batch['response_template'], 'schema_version': 1,
                                         'entries': [old_entry]}), batch, ctx['settings'])
        manifest_path = self.output / 'manifest.json'
        old_manifest = json.loads(manifest_path.read_bytes())
        old_manifest['schema_version'] = 1
        manifest_path.write_bytes(canonical(old_manifest))
        before = manifest_path.read_bytes()
        with self.assertRaises(PipelineError):
            self.apply(1, [self.entry()])
        with self.assertRaises(PipelineError):
            self.fixture.prepare()
        self.assertEqual(manifest_path.read_bytes(), before)
        self.assertFalse((self.output / 'package.json').exists())

    def test_delta_or_archived_response_tampering_blocks_next_commit(self):
        self.apply(1, [self.entry()])
        delta = self.output / 'versions/glossary-v000001.json'
        raw = delta.read_bytes()
        delta.write_bytes(raw + b' ')
        with self.assertRaisesRegex(PipelineError, 'delta glossary đã thay đổi'):
            self.apply(2, [self.entry('newterm', version=2)])
        delta.write_bytes(raw)
        archived = self.output / 'responses/glossary-v000001.json'
        archived.write_bytes(archived.read_bytes() + b' ')
        with self.assertRaisesRegex(PipelineError, 'glossary đã thay đổi'):
            self.apply(2)
        self.assertEqual(self.current()['version'], 1)

    def test_source_pair_cannot_be_reused_under_a_new_batch_number(self):
        manifest_path = self.output / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        first = json.loads((self.project / manifest['batches'][0]['input_ref']).read_text(encoding='utf-8'))
        second_path = self.project / manifest['batches'][1]['input_ref']
        second = json.loads(second_path.read_text(encoding='utf-8'))
        second['pairs'] = first['pairs']
        second_path.write_bytes(canonical(second))
        manifest['batches'][1]['input_sha256'] = digest(second)
        manifest_path.write_bytes(canonical(manifest))
        self.apply(1, [self.entry()])
        with self.assertRaisesRegex(PipelineError, 'Clean pair đã được nhập'):
            self.apply(2, [self.entry()])
        self.assertEqual(self.current()['version'], 1)

    def test_failed_atomic_commit_recovers_same_delta_without_double_add(self):
        self.apply(1, [self.entry()])
        before = (self.output / 'package.json').read_bytes()
        self.response(2, [self.entry('newterm', version=2), self.entry(version=2)])
        with patch.object(package, 'atomic_document', side_effect=PermissionError('SYNTHETIC commit failed')):
            with self.assertRaises(PermissionError):
                self.apply(2)
        delta = (self.output / 'versions/glossary-v000002.json').read_bytes()
        self.assertEqual((self.output / 'package.json').read_bytes(), before)
        self.assertFalse((self.output / '.writer').exists())
        result = self.apply(2)
        self.assertEqual((result['version'], result['entries'], result['added']), (2, 2, 1))
        self.assertEqual((self.output / 'versions/glossary-v000002.json').read_bytes(), delta)

    def test_closed_guards_precede_manifest_and_clean_io(self):
        with patch.object(package, 'read_finalized_train', side_effect=AssertionError('I/O before guard')):
            with self.assertRaises(PipelineError):
                self.apply(1, execute=False)
            path = self.project / 'configs/phase01/project.toml'
            path.write_text(path.read_text(encoding='utf-8').replace('glossary = true', 'glossary = false'), encoding='utf-8')
            with self.assertRaises(PipelineError):
                self.apply(1)
        self.assertFalse((self.output / 'package.json').exists())

    def test_cli_requires_execute_and_reports_package_version(self):
        spec = importlib.util.spec_from_file_location('glossary_package_script', ROOT / 'scripts/phase01/glossary_update.py')
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        ref = self.response(1, [self.entry()])
        argv = ['--project-root', str(self.project), '--session-ref', self.session,
                '--version', '1', '--response-ref', ref]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(script.main(argv), 2)
        self.assertFalse((self.output / 'package.json').exists())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(script.main(argv + ['--execute']), 0)
        self.assertEqual(json.loads(output.getvalue())['version'], 1)

    def test_range_uses_one_context_first_wins_and_replay_keeps_bytes(self):
        one = self.response(1, [self.entry()])
        changed = self.entry('CACHE', version=2, translation='bản dịch giả lập khác')
        two = self.response(2, [changed, self.entry('newterm', version=2)])
        originals = {ref:(self.project/ref).read_bytes() for ref in (one,two)}
        progress=[]
        with patch.object(package, '_context', wraps=package._context) as context:
            results=package.update_glossary_range(self.project,session_ref=self.session,
                first_version=1,last_version=2,execute=True,on_commit=lambda v,r:progress.append((v,r['entries'])))
        self.assertEqual(context.call_count,1)
        self.assertEqual(progress,[(1,1),(2,2)])
        self.assertEqual(results[-1]['duplicates'],1)
        self.assertEqual(self.current()['entries'][0],self.entry())
        before=(self.output/'package.json').read_bytes()
        replay=package.update_glossary_range(self.project,session_ref=self.session,
            first_version=1,last_version=2,execute=True)
        self.assertTrue(all(r['replayed'] for r in replay))
        self.assertEqual((self.output/'package.json').read_bytes(),before)
        self.assertEqual(originals,{ref:(self.project/ref).read_bytes() for ref in originals})
        self.assertFalse((self.output/'.writer').exists())

    def test_range_contract_error_preserves_prefix_stops_and_releases_writer(self):
        self.response(1,[self.entry()])
        ref=self.response(2,[self.entry('newterm',version=2)])
        p=self.project/ref;value=json.loads(p.read_bytes());value['entries'][0]['translation']=''
        p.write_bytes(canonical(value));raw=p.read_bytes()
        with self.assertRaises(PipelineError):
            package.update_glossary_range(self.project,session_ref=self.session,
                first_version=1,last_version=2,execute=True)
        self.assertEqual(self.current()['version'],1)
        self.assertEqual(p.read_bytes(),raw)
        self.assertFalse((self.output/'.writer').exists())
        self.assertFalse((self.output/'versions/glossary-v000002.json').exists())

    def test_range_local_commit_failure_resumes_same_inputs_without_double_count(self):
        for v,term in ((1,'cache'),(2,'newterm')):self.response(v,[self.entry(term,version=v)])
        real=package.atomic_document
        def fail_second(path,value,**kwargs):
            if value.get('version')==2:raise PermissionError('SYNTHETIC local commit')
            return real(path,value,**kwargs)
        with patch.object(package,'atomic_document',side_effect=fail_second):
            with self.assertRaises(PermissionError):
                package.update_glossary_range(self.project,session_ref=self.session,
                    first_version=1,last_version=2,execute=True)
        self.assertEqual(self.current()['version'],1)
        self.assertFalse((self.output/'.writer').exists())
        delta=(self.output/'versions/glossary-v000002.json').read_bytes()
        result=package.update_glossary_range(self.project,session_ref=self.session,
            first_version=1,last_version=2,execute=True)
        self.assertTrue(result[0]['replayed']);self.assertEqual(result[1]['added'],1)
        self.assertEqual((self.output/'versions/glossary-v000002.json').read_bytes(),delta)

    def test_range_bounds_action_and_execute_guard(self):
        with patch.object(package,'read_finalized_train',side_effect=AssertionError('No data I/O')):
            with self.assertRaises(PipelineError):
                package.update_glossary_range(self.project,session_ref=self.session,
                    first_version=1,last_version=2,execute=False)
        for first,last in ((2,1),(0,1),(True,1),(1,999)):
            with self.subTest(first=first,last=last),self.assertRaises(PipelineError):
                package.update_glossary_range(self.project,session_ref=self.session,
                    first_version=first,last_version=last,execute=True)
        self.assertFalse((self.output/'package.json').exists())
