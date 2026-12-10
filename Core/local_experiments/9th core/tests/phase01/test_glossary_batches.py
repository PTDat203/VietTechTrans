"""Đóng gói clean batch trên project giả; không đọc clean thật hoặc gọi AI."""

from copy import deepcopy
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from . import test_glossary_files as fixtures
from .test_pipeline import ROOT
from core9.phase01 import glossary_batches as batching
from core9.phase01.storage import PipelineError, canonical, digest


class CleanGlossaryBatchTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.GlossaryFileTests()
        self.fixture.setUp()
        self.project = self.fixture.project
        self.settings_path = self.project / 'configs/phase01/glossary-batches.json'
        self.settings_path.write_bytes((ROOT / 'configs/phase01/glossary-batches.json').read_bytes())
        self.session = 'data/glossary/clean-fixture'
        self.output = self.project / self.session

    def tearDown(self):
        self.fixture.tearDown()

    def settings(self, **changes):
        value = json.loads(self.settings_path.read_text(encoding='utf-8'))
        value.update(changes)
        self.settings_path.write_bytes(canonical(value))
        return value

    def prepare(self, **changes):
        args = dict(train_ref=self.fixture.train_ref, train_sha256=self.fixture.pin,
                    session_ref=self.session, execute=True)
        args.update(changes)
        return batching.prepare_clean_batches(self.project, **args)

    def manifest(self):
        return json.loads((self.output / 'manifest.json').read_text(encoding='utf-8'))

    def test_two_it_groups_all_pairs_kept_and_versions_match_templates(self):
        payload = deepcopy(self.fixture.payload)
        next(p for p in payload['accepted'] if p['group'] == 'it_technical')['en'] = 'SYNTHETIC C++ C# .NET HTTP2 client-server'
        self.fixture.pin_train(payload)
        before = (self.project / self.fixture.train_ref).read_bytes()
        self.settings(pairs_per_batch=2)
        result = self.prepare()
        self.assertEqual((result['it_pairs'], result['batch_count']), (4, 2))
        self.assertFalse(result['glossary_created'])
        self.assertFalse(result['runtime_verified'])
        manifest = self.manifest()
        seen = []
        for version, record in enumerate(manifest['batches'], 1):
            batch = json.loads((self.project / record['input_ref']).read_text(encoding='utf-8'))
            template = json.loads((self.project / record['template_ref']).read_text(encoding='utf-8'))
            self.assertEqual(batch['version'], version)
            self.assertEqual(batch['batch_id'], f'clean-batch-{version:06d}')
            self.assertEqual(template, batch['response_template'])
            self.assertEqual(batch['schema_version'], 2)
            self.assertEqual(manifest['schema_version'], 2)
            self.assertEqual(template, {'schema_version': 2, 'batch_id': batch['batch_id'], 'version': version, 'entries': []})
            self.assertTrue(record['expected_output_ref'].endswith(f'/inbox/glossary-v{version:06d}.json'))
            self.assertEqual(digest(batch), record['input_sha256'])
            self.assertEqual(set(batch['entry_template']), {'language', 'term', 'translation', 'groups', 'definition_en', 'definition_vi'})
            self.assertIsNone(batch['entry_template']['translation'])
            self.assertTrue(all(set(p) == {'pair_id', 'en', 'vi', 'group'} for p in batch['pairs']))
            seen.extend(batch['pairs'])
        expected = [{k: p[k] for k in ('pair_id', 'en', 'vi', 'group')}
                    for p in payload['accepted'] if p['group'] in ('it_communication', 'it_technical')]
        self.assertEqual(seen, expected)
        self.assertEqual(len({p['pair_id'] for p in seen}), 4)
        self.assertEqual((self.project / self.fixture.train_ref).read_bytes(), before)
        self.assertFalse((self.output / 'inbox').exists())

    def test_utf8_byte_limit_splits_without_truncation(self):
        rows = [p for p in self.fixture.payload['accepted'] if p['group'] != 'general']
        pairs = [{k: p[k] for k in ('pair_id', 'en', 'vi', 'group')} for p in rows]
        cap = max(len(canonical(batching._input_document(i, [p]))) for i, p in enumerate(pairs, 1))
        self.settings(request_byte_limit=cap)
        self.assertEqual(self.prepare()['batch_count'], 4)
        actual = []
        for record in self.manifest()['batches']:
            raw = (self.project / record['input_ref']).read_bytes()
            self.assertLessEqual(len(raw), cap)
            actual.extend(json.loads(raw)['pairs'])
        self.assertEqual(actual, pairs)

    def test_single_oversized_pair_stops_before_any_output(self):
        self.settings(request_byte_limit=3000)
        payload = deepcopy(self.fixture.payload)
        payload['accepted'][-1]['en'] = 'SYNTHETIC ' + 'word ' * 1000
        self.fixture.pin_train(payload)
        with self.assertRaisesRegex(PipelineError, 'Một cặp clean'):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_execute_and_action_guards_precede_clean_io(self):
        with patch.object(batching, 'read_finalized_train', side_effect=AssertionError('clean I/O before guard')):
            with self.assertRaises(PipelineError):
                self.prepare(execute=False)
            p = self.project / 'configs/phase01/project.toml'
            p.write_text(p.read_text(encoding='utf-8').replace('glossary = true', 'glossary = false'), encoding='utf-8')
            with self.assertRaises(PipelineError):
                self.prepare()
        self.assertFalse(self.output.exists())

    def test_invalid_ref_hash_and_clean_quota_never_publish(self):
        for changes in ({'train_ref': 'data/train/raw/official/general/raw.json'},
                        {'train_sha256': '0' * 64}, {'session_ref': 'data/glossary/../escape'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prepare(**changes)
        payload = deepcopy(self.fixture.payload)
        payload['accepted'].pop()
        self.fixture.pin_train(payload)
        with self.assertRaises(PipelineError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_replay_keeps_all_bytes_and_changed_settings_cannot_rebind(self):
        self.prepare()
        before = {p: p.read_bytes() for p in self.output.rglob('*.json')}
        self.prepare()
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.rglob('*.json')})
        self.settings(pairs_per_batch=1)
        with self.assertRaisesRegex(PipelineError, 'khác bytes'):
            self.prepare()
        self.assertEqual(before, {p: p.read_bytes() for p in self.output.rglob('*.json')})

    def test_legacy_state_not_migrated_or_reset(self):
        self.output.mkdir(parents=True)
        old = self.output / 'state.json'
        old.write_bytes(canonical({'schema_version': 3, 'fixture': True}))
        before = old.read_bytes()
        with self.assertRaisesRegex(PipelineError, 'checkpoint glossary cũ'):
            self.prepare()
        self.assertEqual(old.read_bytes(), before)
        self.assertEqual(list(self.output.iterdir()), [old])

    def test_partial_publish_recovers_same_files_and_versions(self):
        self.settings(pairs_per_batch=2)
        real = batching.immutable_bytes
        calls = []
        def interrupted(path, raw):
            calls.append(path)
            if len(calls) == 3:
                raise OSError('SYNTHETIC interrupted publish')
            return real(path, raw)
        with patch.object(batching, 'immutable_bytes', side_effect=interrupted):
            with self.assertRaises(OSError):
                self.prepare()
        before = {p: p.read_bytes() for p in self.output.rglob('*.json')}
        self.assertEqual(len(before), 2)
        self.assertFalse((self.output / 'manifest.json').exists())
        self.assertFalse((self.output / '.writer').exists())
        self.assertEqual(self.prepare()['batch_count'], 2)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))

    def test_published_manifest_missing_file_is_not_silently_repaired(self):
        self.prepare()
        manifest = self.manifest()
        lost = self.project / manifest['batches'][0]['template_ref']
        lost.unlink()  # Chỉ file fixture trong temporary project.
        with self.assertRaisesRegex(PipelineError, 'thiếu file'):
            self.prepare()
        self.assertFalse(lost.exists())

    def test_settings_caps_and_no_candidate_filter_parameters(self):
        value = batching.load_batch_settings(self.project)
        self.assertEqual((value['pairs_per_batch'], value['request_byte_limit']), (200, 131072))
        self.assertFalse({'min_source_pairs', 'max_phrase_tokens', 'max_candidates_per_language'} & set(value))
        for changes in ({'pairs_per_batch': 501}, {'request_byte_limit': 131073},
                        {'definition_word_limit': 9}, {'source_groups': ['general']},
                        {'expected_model': 'other'}):
            original = self.settings_path.read_bytes()
            self.settings(**changes)
            with self.subTest(changes=changes), self.assertRaises(PipelineError):
                batching.load_batch_settings(self.project)
            self.settings_path.write_bytes(original)

    def test_cli_prepares_fixture_and_does_not_enable_execute(self):
        spec = importlib.util.spec_from_file_location('clean_glossary_script', ROOT / 'scripts/phase01/glossary_prepare.py')
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        argv = ['--project-root', str(self.project), '--train-ref', self.fixture.train_ref,
                '--train-sha256', self.fixture.pin, '--session-ref', self.session]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(script.main(argv), 2)
        self.assertFalse(self.output.exists())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(script.main(argv + ['--execute']), 0)
        self.assertTrue((self.output / 'manifest.json').is_file())
