"""Official file pipeline trên project giả; không dùng cặp thật hoặc model."""

from copy import deepcopy
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import patch

from . import test_glossary_files as file_fixtures
from .test_pipeline import FixtureCase, ROOT
from .demo_dataset import run_official_demo, setup_project
from core9.phase01.contracts import GROUPS, GenerationRequest
from core9.phase01.glossary_files import GlossaryFileWorkspace
import core9.phase01.official_files as pipeline
from core9.phase01.raw_files import save_raw_response
from core9.phase01.storage import PipelineError, SyntheticWorkspace, atomic_document, canonical, checked_document, digest


class OfficialFileTests(FixtureCase):
    interrupted_temp = file_fixtures.GlossaryFileTests.interrupted_temp

    def setUp(self):
        super().setUp()
        self.fixture = setup_project(self.ws, ROOT)
        self.project = self.fixture.project
        self.source = 'SYNTHETIC manual fixture'
        self.run = self.project / self.fixture.settings['run_ref']
        self.state_path = self.run / 'state.json'
        self.finalized_path = self.project / self.fixture.settings['finalized_ref']
        self.export = self.project / self.fixture.settings['export_ref']
        self.legacy = self.project / 'jobs/phase01/train-run/state.json'
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(b'SYNTHETIC legacy zero_progress, do not read/reset')

    def save(self, bid='one', group='general', pairs=None):
        pairs = [(f'SYNTHETIC cache {bid}', f'GIẢ LẬP bộ nhớ đệm {bid}')] if pairs is None else pairs
        raw = canonical({'batch_id': bid, 'pairs': [dict(en=en, vi=vi, group=group) for en, vi in pairs]})
        path = save_raw_response(self.project, 'official', GenerationRequest(bid, group, 50), raw,
                                 received_from=self.source, execute=True)
        return pipeline.input_spec(path.relative_to(self.project).as_posix(), received_from=self.source)

    def process(self, *specs):
        return pipeline.process_official(self.project, list(specs), execute=True)

    def state(self):
        return checked_document(json.loads(self.state_path.read_text(encoding='utf-8')))

    def fill(self):
        specs = [self.save('fill-' + g, g, [(f'SYNTHETIC {g} {i}', f'GIẢ LẬP {g} {i}') for i in range(2)]) for g in GROUPS]
        self.process(*specs)
        self.fixture.actions(processing=True, export=True)
        return specs

    def test_append_selected_file_after_intake_growth_replay_and_binding_preserved(self):
        one = self.save()
        first = self.process(one)
        self.assertEqual(first['remaining_by_group'], dict(general=1, it_communication=2, it_technical=2))
        original = deepcopy(self.state()['batches']['one'])
        two = self.save('two', pairs=[('SYNTHETIC cache one', 'GIẢ LẬP bộ nhớ đệm one'), ('SYNTHETIC new', 'GIẢ LẬP mới')])
        second = self.process(two)
        self.assertEqual(second['clean_by_group']['general'], 2)
        self.assertEqual(second['batches']['two']['counts']['duplicate_train'], 1)
        self.assertEqual(self.state()['batches']['one'], original)
        before = self.state_path.read_bytes()
        self.process(one)
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual(self.legacy.read_bytes(), b'SYNTHETIC legacy zero_progress, do not read/reset')

    def test_ten_step_rules_and_cross_group_exact_without_relabeling(self):
        p = self.fixture.cfg / 'policy.json'
        policy = json.loads(p.read_text(encoding='utf-8'));policy['targets']['train']['general'] = 4
        p.write_bytes(canonical(policy))
        held = self.fixture.membership['validation'][0]
        spec = self.save(pairs=[('SYNTHETIC e\u0301', 'GIẢ LẬP e\u0301'), ('SYNTHETIC é', 'GIẢ LẬP é'),
            (held['en'], held['vi']), ('', 'GIẢ LẬP rỗng'), ('bad\x00', 'GIẢ LẬP lỗi'),
            ('https://a.example', 'https://b.example'), ('Open https://a.example', 'Mở https://a.example'),
            ('Keep `key_e\u0301`', 'Giữ `key_e\u0301`')])
        result = self.process(spec)
        counts = result['batches']['one']['counts']
        self.assertEqual((counts['generated'], counts['accepted'], counts['mechanical'], counts['holdout_overlap'],
                          counts['duplicate_train'], counts['screened_out']), (8, 3, 2, 1, 1, 1))
        other = self.save('comm', 'it_communication', [('SYNTHETIC é', 'GIẢ LẬP é'),
            ('SYNTHETIC help one', 'GIẢ LẬP hỗ trợ một'), ('SYNTHETIC help two', 'GIẢ LẬP hỗ trợ hai')])
        result = self.process(other)
        self.assertEqual(result['batches']['comm']['counts']['duplicate_train'], 1)
        self.assertEqual(result['clean_by_group']['it_communication'], 2)
        self.assertTrue(result['batches']['comm']['audit']['after']['balance_matches'])

    def test_replay_modified_bytes_stops_without_counting_or_overwriting_state(self):
        one = self.save();self.process(one)
        before = self.state_path.read_bytes()
        (self.project / one['raw_ref']).write_bytes(b'{}')
        with self.assertRaises(PipelineError): self.process(one)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_missing_file_pending_blocks_next_file_and_recovers_same_target(self):
        spec = pipeline.input_spec('data/train/raw/official/general/missing.json', received_from=self.source)
        with self.assertRaises(FileNotFoundError): self.process(spec)
        state = self.state();self.assertEqual(state['batches']['missing']['status'], 'pending')
        self.assertIsNone(state['batches']['missing']['counts'])
        other = self.save('other')
        with self.assertRaises(PipelineError): self.process(other)
        self.save('missing')
        result = self.process(spec)
        self.assertEqual((result['files_used'], result['clean_by_group']['general']), (1, 1))

    def test_atomic_commit_failure_keeps_pending_and_resume_counts_once(self):
        one = self.save()
        original = pipeline._persist
        def writing(ctx, state):
            if state['batches']['one']['status'] == 'committed': raise OSError('SYNTHETIC commit failure')
            return original(ctx, state)
        with patch.object(pipeline, '_persist', side_effect=writing), self.assertRaises(OSError): self.process(one)
        self.assertEqual(self.state()['accepted'], [])
        self.assertEqual(self.state()['batches']['one']['status'], 'pending')
        result = self.process(one)
        self.assertEqual((result['files_used'], result['clean_by_group']['general']), (1, 1))

    def test_zero_progress_and_contract_failure_do_not_advance_to_next_input(self):
        zero = self.save('zero', pairs=[])
        next_file = self.save('next', 'it_technical')
        result = self.process(zero, next_file)
        self.assertEqual(result['stop_reason'], 'zero_progress')
        self.assertEqual(result['unprocessed_inputs'], [next_file['raw_ref']])
        self.assertEqual(len(self.state()['batches']), 1)
        with self.assertRaises(PipelineError): self.process(next_file)
        self.fixture.actions(processing=True, export=True)
        with self.assertRaises(PipelineError): pipeline.finalize_official(self.project, execute=True)
        self.assertFalse(self.finalized_path.exists())

    def test_bad_contract_discards_whole_batch_with_actual_count_no_salvage(self):
        spec = pipeline.input_spec('data/train/raw/official/general/bad.json', received_from=self.source)
        path = self.project / spec['raw_ref'];path.parent.mkdir(parents=True)
        path.write_bytes(canonical({'batch_id': 'bad', 'pairs': [dict(en='SYNTHETIC good', vi='GIẢ LẬP', group='general'),
            dict(en='SYNTHETIC wrong group', vi='GIẢ LẬP', group='it_technical')]}))
        result = self.process(spec)
        self.assertEqual(result['stop_reason'], 'ai_batch_error')
        self.assertEqual(result['clean_by_group']['general'], 0)
        self.assertEqual(result['batches']['bad']['counts']['generated'], 2)
        self.assertEqual(result['batches']['bad']['counts']['ai_unprocessed'], 2)
        self.assertEqual(self.state()['accepted'], [])

    def test_unreadable_contract_count_unknown_not_requested_pairs(self):
        spec = pipeline.input_spec('data/train/raw/official/general/bad.json', received_from=self.source)
        path = self.project / spec['raw_ref'];path.parent.mkdir(parents=True);path.write_bytes(b'{invalid')
        result = self.process(spec)
        self.assertIsNone(result['batches']['bad']['counts']['generated'])
        self.assertIsNone(result['batches']['bad']['audit']['after']['balance_matches'])

    def test_above_plan_is_accepted_without_trimming_and_can_append(self):
        spec = self.save(pairs=[(f'SYNTHETIC over {i}', f'GIẢ LẬP quá {i}') for i in range(3)])
        self.process(spec)
        result = self.process(self.save('next'))
        self.assertEqual(result['clean_by_group']['general'], 4)
        state = self.state()
        self.assertEqual(state['batches']['one']['status'], 'committed')
        self.assertIsNone(state['stop_reason'])
        self.fixture.actions(processing=True, export=True)
        final = pipeline.finalize_official(self.project, execute=True)
        self.fixture.actions(glossary=True)
        reader = GlossaryFileWorkspace(self.project, session_ref='data/glossary/above-plan',
            train_ref=final['train_ref'], train_sha256=final['train_sha256'], execute=True)
        self.assertEqual(len(reader.train['accepted']), 4)

    def test_finite_file_limit_distinct_from_old_generation_budget(self):
        p = self.fixture.cfg / 'processing-files.json';settings = json.loads(p.read_text(encoding='utf-8'))
        settings['max_files'] = 1;p.write_bytes(canonical(settings))
        one = self.save();self.process(one)
        two = self.save('two')
        result = self.process(two)
        self.assertEqual((result['stop_reason'], result['files_used'], result['files_remaining']), ('file_limit', 1, 0))
        self.assertEqual(result['unprocessed_inputs'], [two['raw_ref']])
        self.assertNotIn('two', self.state()['batches'])

    def test_execute_action_dispatch_active_guards_before_data_io(self):
        one = self.save()
        original = pipeline._read_json
        def metadata_only(path):
            if not Path(path).is_relative_to(self.fixture.cfg): raise AssertionError('data I/O before guard')
            return original(path)
        with patch.object(pipeline, '_read_json', side_effect=metadata_only):
            with self.assertRaises(PipelineError): pipeline.process_official(self.project, [one])
            self.fixture.actions()
            with self.assertRaises(PipelineError): self.process(one)
            self.fixture.actions(processing=True)
            atomic_document(self.fixture.cfg / 'active_holdout.json', {'schema_version': 1, 'status': 'pending', 'membership_ref': None, 'membership_sha256': None})
            with self.assertRaises(PipelineError): self.process(one)
        self.assertFalse(self.state_path.exists())

    def test_path_selected_only_and_no_directory_scan_or_runtime_dependency(self):
        one = self.save()
        (self.project / 'data/train/raw/official/general/unselected.json').write_bytes(b'INVALID UNSELECTED')
        with patch.object(Path, 'iterdir', side_effect=AssertionError('No scan')), patch('core9.phase01.raw_files.load_run', side_effect=AssertionError('No legacy runtime')):
            result = self.process(one)
        self.assertEqual(result['files_used'], 1)
        for ref in ('data/train/raw/trial/general/x.json', '../8th core/x.json', 'data/holdout/x.json'):
            with self.assertRaises(ValueError): pipeline.input_spec(ref, received_from=self.source)

    def test_scope_target_limits_or_holdout_pin_change_cannot_resume(self):
        one = self.save();self.process(one)
        before = self.state_path.read_bytes()
        p = self.fixture.cfg / 'processing-files.json';settings = json.loads(p.read_text(encoding='utf-8'))
        settings['max_files'] += 1;p.write_bytes(canonical(settings))
        with self.assertRaises(PipelineError): self.process(one)
        self.assertEqual(self.state_path.read_bytes(), before)
        p.write_bytes(canonical(self.fixture.settings))
        atomic_document(self.fixture.cfg / 'active_holdout.json', {'schema_version': 1, 'status': 'ready',
            'membership_ref': self.fixture.lock.relative_to(self.project).as_posix(), 'membership_sha256': '0' * 64})
        with self.assertRaises(PipelineError): self.process(one)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_below_plan_can_finalize_and_export_actual_counts(self):
        self.process(self.save())
        self.fixture.actions(processing=True, export=True)
        final = pipeline.finalize_official(self.project, execute=True)
        result = pipeline.export_official(self.project, execute=True)
        self.assertEqual(result['counts']['train'], dict(general=1, it_communication=0, it_technical=0))
        payload = checked_document(json.loads(self.finalized_path.read_text(encoding='utf-8')))
        self.assertEqual(payload['schema_version'], 2)
        self.assertEqual(payload['planned_counts'], dict.fromkeys(GROUPS, 2))
        self.assertEqual(payload['counts'], result['counts']['train'])
        self.fixture.actions(glossary=True)
        reader = GlossaryFileWorkspace(self.project, session_ref='data/glossary/below-plan',
            train_ref=final['train_ref'], train_sha256=final['train_sha256'], execute=True)
        self.assertEqual(len(reader.train['accepted']), 1)

    def test_finalize_producer_glossary_reader_split_credit_membership_and_replay(self):
        specs = self.fill()
        held = self.fixture.lock.read_bytes();legacy = self.legacy.read_bytes()
        final = pipeline.finalize_official(self.project, execute=True)
        result = pipeline.export_official(self.project, execute=True)
        before = {p.name: p.read_bytes() for p in self.export.iterdir()}
        for split in ('validation', 'test'):
            value = checked_document(json.loads((self.export / (split + '.json')).read_text(encoding='utf-8')))
            self.assertEqual(value['records'], self.fixture.membership[split])
            self.assertEqual(value['evidence'], self.fixture.membership['evidence'])
            self.assertTrue(value['shared_membership'])
        pipeline.finalize_official(self.project, execute=True);pipeline.export_official(self.project, execute=True)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.export.iterdir()})
        self.assertEqual(self.fixture.lock.read_bytes(), held)
        self.assertEqual(self.legacy.read_bytes(), legacy)
        self.fixture.actions(glossary=True)
        reader = GlossaryFileWorkspace(self.project, session_ref='data/glossary/producer', train_ref=final['train_ref'], train_sha256=final['train_sha256'], execute=True)
        self.assertEqual(len(reader.train['accepted']), 6)

    def test_finalize_checks_original_raw_and_recomputed_clean_not_just_state_hash(self):
        self.fill()
        state = self.state()
        state['accepted'][0]['en'] = 'SYNTHETIC changed accepted with recalculated local checksum'
        atomic_document(self.state_path, state)
        with self.assertRaises(PipelineError): pipeline.finalize_official(self.project, execute=True)
        self.assertFalse(self.finalized_path.exists())

    def test_export_partial_io_can_resume_same_manifest_without_overwrite(self):
        self.fill();pipeline.finalize_official(self.project, execute=True)
        original = pipeline.atomic_document
        def writing(path, value, **kwargs):
            if path.name == 'validation.json': raise OSError('SYNTHETIC split I/O')
            return original(path, value, **kwargs)
        with patch.object(pipeline, 'atomic_document', side_effect=writing), self.assertRaises(OSError): pipeline.export_official(self.project, execute=True)
        self.assertTrue((self.export / 'train.json').exists())
        self.assertFalse((self.export / 'manifest.json').exists())
        before = (self.export / 'train.json').read_bytes()
        pipeline.export_official(self.project, execute=True)
        self.assertEqual((self.export / 'train.json').read_bytes(), before)

    def test_export_reader_and_notebook_are_readonly_with_actions_closed(self):
        self.fill(); pipeline.finalize_official(self.project, execute=True)
        result = pipeline.export_official(self.project, execute=True)
        self.fixture.actions()
        before = {p.name: p.read_bytes() for p in self.export.iterdir()}
        config = (self.fixture.cfg / 'project.toml').read_bytes()
        with patch.object(pipeline, '_context', side_effect=AssertionError('No action/writer context')), \
             patch.object(pipeline, '_load', side_effect=AssertionError('No state read')):
            view = pipeline.read_export_summary(self.project, result['manifest_ref'])
            namespace = {'ROOT':self.project}
            with patch('IPython.display.display'), contextlib.redirect_stdout(io.StringIO()):
                exec(compile(self.official_notebook_cell('official-export-ver1'), 'export-view-fixture', 'exec'), namespace)
        self.assertEqual(view['counts'], result['counts'])
        self.assertEqual(namespace['KET_QUA_XUAT'], view)
        self.assertTrue(view['complete'])
        self.assertEqual(before, {p.name:p.read_bytes() for p in self.export.iterdir()})
        self.assertEqual((self.fixture.cfg / 'project.toml').read_bytes(), config)

    def test_export_reader_rejects_missing_wrong_hash_path_or_counts(self):
        self.fill();pipeline.finalize_official(self.project,execute=True)
        result=pipeline.export_official(self.project,execute=True)
        manifest_path=self.export/'manifest.json'
        original=checked_document(json.loads(manifest_path.read_text(encoding='utf-8')))
        for change in ('path','hash','counts','incomplete'):
            value=deepcopy(original)
            if change=='path':value['artifacts']['train']['ref']='data/train/finalized/manual-v1.json'
            elif change=='hash':value['artifacts']['train']['sha256']='0'*64
            elif change=='counts':value['counts']['train']['general']+=1
            else:value['complete']=False
            atomic_document(manifest_path,value)
            with self.assertRaises(PipelineError):pipeline.read_export_summary(self.project,result['manifest_ref'])
        atomic_document(manifest_path,original)
        (self.export/'audit.json').unlink()
        with self.assertRaises(OSError):pipeline.read_export_summary(self.project,result['manifest_ref'])

    def test_notebook_clean_report_after_finalize_is_labelled_history(self):
        self.fill();pipeline.finalize_official(self.project,execute=True)
        self.fixture.actions()
        state_before=self.state_path.read_bytes();report_before=(self.run/'report.json').read_bytes()
        namespace={'ROOT':self.project}
        with patch('IPython.display.display'), contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.official_notebook_cell('official-report-ver1'),'historical-clean-fixture','exec'),namespace)
        self.assertTrue(namespace['BAO_CAO_LICH_SU'])
        self.assertEqual(self.state_path.read_bytes(),state_before)
        self.assertEqual((self.run/'report.json').read_bytes(),report_before)
        state=self.state();state['accepted'][0]['en']='SYNTHETIC tamper after finalize'
        atomic_document(self.state_path,state)
        with self.assertRaisesRegex(RuntimeError,'không khớp checkpoint'):
            exec(compile(self.official_notebook_cell('official-report-ver1'),'historical-clean-tamper','exec'),{'ROOT':self.project})

    def test_notebook_export_absent_does_not_publish_or_call_writer(self):
        self.fixture.actions()
        namespace={'ROOT':self.project}
        with patch.object(pipeline,'read_export_summary',side_effect=AssertionError('No manifest to read')), \
             patch.object(pipeline,'export_official',side_effect=AssertionError('No automatic export')), \
             contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.official_notebook_cell('official-export-ver1'),'export-absent','exec'),namespace)
        self.assertIsNone(namespace['KET_QUA_XUAT'])
        self.assertFalse(self.export.exists())

    def test_replay_cell_refuses_finalized_run_without_refreshing_old_report(self):
        import os
        self.fill();pipeline.finalize_official(self.project,execute=True)
        before=self.state_path.read_bytes();old_report=(self.run/'report.json').read_bytes()
        with patch.dict(os.environ,{'CORE9_REPLAY_VER1':'1'}), \
             patch.object(pipeline,'process_official',side_effect=AssertionError('No finalized replay')), \
             self.assertRaisesRegex(RuntimeError,'đã finalized'):
            exec(compile(self.official_notebook_cell('official-replay-ver1'),'finalized-replay-guard','exec'),{'ROOT':self.project})
        self.assertEqual(self.state_path.read_bytes(),before)
        self.assertEqual((self.run/'report.json').read_bytes(),old_report)

    def test_byte_limit_keeps_pending_hash_and_cannot_replace_input(self):
        p = self.fixture.cfg / 'processing-files.json';settings = json.loads(p.read_text(encoding='utf-8'))
        settings['raw_byte_limit'] = 8;p.write_bytes(canonical(settings))
        one = self.save()
        with self.assertRaises(PipelineError): self.process(one)
        self.assertIsNotNone(self.state()['batches']['one']['input']['raw_sha256'])
        self.assertEqual(self.state()['batches']['one']['status'], 'pending')
        (self.project / one['raw_ref']).write_bytes(b'{}')
        with self.assertRaises(PipelineError): self.process(one)

    def test_raw_save_partial_write_flush_fsync_recovers_same_intake(self):
        for phase in ('write', 'flush', 'fsync'):
            bid = 'raw-' + phase
            raw = canonical({'batch_id': bid, 'pairs': [dict(en='SYNTHETIC '+phase, vi='GIẢ LẬP '+phase, group='general')]})
            parent = self.project / 'data/train/raw/official/general'
            with self.interrupted_temp(parent, phase), self.assertRaises(OSError):
                save_raw_response(self.project, 'official', GenerationRequest(bid, 'general', 50), raw, received_from=self.source, execute=True)
            self.assertFalse((parent / (bid + '.json')).exists())
            self.assertEqual(list(parent.glob('*.tmp')), [])
            path = save_raw_response(self.project, 'official', GenerationRequest(bid, 'general', 50), raw, received_from=self.source, execute=True)
            self.assertEqual(path.read_bytes(), raw)
            with self.assertRaises(PipelineError):
                save_raw_response(self.project, 'official', GenerationRequest(bid, 'general', 50), raw.replace(b'SYNTHETIC', b'CHANGED'), received_from=self.source, execute=True)
            self.assertEqual(path.read_bytes(), raw)

    def test_cli_and_notebook_helper_use_shared_apis(self):
        spec = importlib.util.spec_from_file_location('core9_official_script', ROOT / 'scripts/phase01/dataset.py')
        module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        one = self.save()
        args = ['--project-root', str(self.project), '--file', one['raw_ref'], '--received-from', self.source]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(['process', *args]), 2)
            self.assertEqual(module.main(['process', '--execute', *args]), 0)
        result = run_official_demo(ROOT)
        self.assertEqual(result['final_clean'], {g: 2 for g in GROUPS})
        self.assertEqual(result['glossary_reader_records'], 6)
        self.assertTrue(result['holdout_membership_credit_unchanged'])
        self.assertFalse(result['runtime_verified'])

    def test_api_path_aliases_pin_same_intake_entry_and_replay_one_job(self):
        one = self.save()
        ref = one['raw_ref']
        intake = checked_document(json.loads((self.project / 'data/train/raw/official/intake.json').read_text(encoding='utf-8')))
        expected_pin = digest(intake['batches']['general/one.json'])
        aliases = [ref.replace('/', '\\'), ref, './' + ref, ref.replace('/', '//')]
        before = None
        for alias in aliases:
            spec = {**deepcopy(one), 'raw_ref': alias}
            report = self.process(spec)
            self.assertEqual(spec['raw_ref'], alias)  # Không sửa input của caller.
            source = self.state()['batches']['one']['input']
            self.assertEqual((source['raw_ref'], source['intake_entry_sha256']), (ref, expected_pin))
            self.assertEqual((report['files_used'], report['clean_by_group']['general']), (1, 1))
            if before is not None: self.assertEqual(self.state_path.read_bytes(), before)
            before = self.state_path.read_bytes()

    def test_api_aliases_cannot_bypass_intake_source_target_or_hash(self):
        ref = 'data/train/raw/official/general/one.json'
        aliases = [ref, ref.replace('/', '\\'), './' + ref, ref.replace('/', '//')]
        for kind in ('source', 'target', 'hash'):
            for index, alias in enumerate(aliases):
                directory = self.ws.root / 'alias-cases' / f'{kind}-{index}'
                directory.mkdir(parents=True)
                fixture = setup_project(SyntheticWorkspace(directory), ROOT)
                raw = canonical({'batch_id': 'one', 'pairs': [dict(en='SYNTHETIC alias', vi='GIẢ LẬP alias', group='general')]})
                save_raw_response(fixture.project, 'official', GenerationRequest('one', 'general', 50), raw,
                                  received_from='SOURCE A', execute=True)
                spec = pipeline.input_spec(ref, received_from='SOURCE A')
                spec['raw_ref'] = alias
                if kind == 'source': spec['received_from'] = 'SOURCE B'
                if kind == 'target': spec['target']['requested_pairs'] = 49
                if kind == 'hash':
                    path = fixture.project / 'data/train/raw/official/intake.json'
                    intake = checked_document(json.loads(path.read_text(encoding='utf-8')))
                    intake['batches']['general/one.json']['raw_sha256'] = '0' * 64
                    atomic_document(path, intake)
                with self.subTest(kind=kind, alias=alias), self.assertRaisesRegex(PipelineError, 'intake entry/source/hash'):
                    pipeline.process_official(fixture.project, [spec], execute=True)
                state = checked_document(json.loads((fixture.project / fixture.settings['run_ref'] / 'state.json').read_text(encoding='utf-8')))
                self.assertEqual(state['accepted'], [])
                self.assertEqual(state['batches']['one']['status'], 'pending')
                self.assertEqual(state['batches']['one']['input']['raw_ref'], ref)
                self.assertIsNone(state['stop_reason'])

    def test_optional_notebook_false_does_not_call_data_apis_or_file_io(self):
        nb = json.loads((ROOT / 'notebooks/phase01/lam_sach.ipynb').read_text(encoding='utf-8'))
        source = ''.join(next(c for c in nb['cells'] if c.get('id') == 'official-file-manual-run')['source'])
        namespace = {'ROOT': ROOT, 'json': json, 'ket_qua_official': 'STALE RESULT'}
        output = io.StringIO()
        with patch.object(Path, 'open', side_effect=AssertionError('Default must not read/write files')), \
             patch.object(Path, 'mkdir', side_effect=AssertionError('Default must not create folders')), \
             patch.object(pipeline, 'official_status', side_effect=AssertionError('Default must not call data API')), \
             contextlib.redirect_stdout(output):
            exec(compile(source, 'optional-official-default', 'exec'), namespace)
        self.assertFalse(namespace['CHAY_OFFICIAL'])
        self.assertIsNone(namespace['ket_qua_official'])
        self.assertFalse(json.loads(output.getvalue())['CHAY_OFFICIAL'])
        self.assertFalse(self.state_path.exists())

    def test_optional_notebook_enabled_calls_only_selected_operation_on_fixture(self):
        nb = json.loads((ROOT / 'notebooks/phase01/lam_sach.ipynb').read_text(encoding='utf-8'))
        source = ''.join(next(c for c in nb['cells'] if c.get('id') == 'official-file-manual-run')['source'])
        one = self.save()

        def selected(operation):
            tree = ast.parse(source)
            parameters = {'CHAY_OFFICIAL': True, 'THAO_TAC_OFFICIAL': operation,
                          'RAW_REFS_OFFICIAL': [one['raw_ref']], 'NGUON_TIEP_NHAN': self.source}
            for node in tree.body:
                if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in parameters:
                    node.value = ast.parse(repr(parameters[node.targets[0].id]), mode='eval').body
            ast.fix_missing_locations(tree)
            namespace = {'ROOT': self.project, 'json': json}
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(tree, 'optional-official-fixture', 'exec'), namespace)
            return namespace['ket_qua_official']

        with patch.object(pipeline, 'finalize_official', side_effect=AssertionError('No automatic finalize')), \
             patch.object(pipeline, 'export_official', side_effect=AssertionError('No automatic export')):
            result = selected('process')
        self.assertEqual(result['clean_by_group']['general'], 1)
        self.assertFalse(self.finalized_path.exists())
        before = self.state_path.read_bytes()
        result = selected('status')
        self.assertEqual(self.state_path.read_bytes(), before)
        self.process(self.save('next'), *[self.save('fill-'+g, g, [(f'SYNTHETIC {g} {i}', f'GIẢ LẬP {g} {i}') for i in range(2)])
                                        for g in ('it_communication', 'it_technical')])
        self.fixture.actions(processing=True, export=True)
        with patch.object(pipeline, 'export_official', side_effect=AssertionError('Finalize must not export')):
            result = selected('finalize')
        self.assertEqual(result['train_ref'], self.fixture.settings['finalized_ref'])
        self.assertFalse((self.export / 'manifest.json').exists())
        with patch.object(pipeline, 'finalize_official', side_effect=AssertionError('Export must not refinalize')):
            result = selected('export')
        self.assertEqual(result['counts']['train'], {g: 2 for g in GROUPS})

    def test_display_reports_counts_without_deficit_or_internal_jobs(self):
        pair = ('SYNTHETIC counted', 'GIẢ LẬP đếm')
        view = pipeline.processing_summary(self.process(self.save(pairs=[pair, pair, ('', 'GIẢ LẬP rỗng')])))
        self.assertEqual(view['raw_by_group']['general'], 3)
        self.assertEqual(view['clean_by_group']['general'], 1)
        self.assertEqual(view['removed_by_group']['general'], dict(mechanical=1, holdout_overlap=0, duplicate_train=1, bare_url_email=0))
        self.assertNotIn('remaining_by_group', view)
        self.assertNotIn('batches', view)

    def test_display_pending_does_not_invent_raw_or_rejections(self):
        spec = self.save()
        with patch.object(pipeline, '_raw', side_effect=OSError('SYNTHETIC I/O')), self.assertRaises(OSError):
            self.process(spec)
        view = pipeline.processing_summary(pipeline.official_status(self.project, execute=True))
        self.assertIsNone(view['raw_by_group']['general'])
        self.assertEqual(view['clean_by_group']['general'], 0)
        self.assertEqual(view['pending_batches'], 1)
        self.assertEqual(sum(view['removed_by_group']['general'].values()), 0)

    def test_display_invalid_json_keeps_unknown_contract_count_separate(self):
        spec = self.save()
        (self.project/'data/train/raw/official/intake.json').unlink()
        (self.project/spec['raw_ref']).write_bytes(b'not JSON')
        view = pipeline.processing_summary(self.process(spec))
        self.assertIsNone(view['raw_by_group']['general'])
        self.assertIsNone(view['contract_unprocessed_by_group']['general'])
        self.assertEqual(sum(view['removed_by_group']['general'].values()), 0)

    def official_notebook_cell(self, cell_id):
        nb = json.loads((ROOT / 'notebooks/phase01/lam_sach.ipynb').read_text(encoding='utf-8'))
        return ''.join(next(c for c in nb['cells'] if c.get('id') == cell_id)['source'])

    def test_real_replay_cell_default_does_not_read_or_process(self):
        import os
        source = self.official_notebook_cell('official-replay-ver1')
        namespace = {'ROOT': self.project}
        with patch.dict(os.environ, {'CORE9_REPLAY_VER1': ''}), \
             patch.object(Path, 'open', side_effect=AssertionError('No default data I/O')), \
             patch.object(pipeline, 'process_official', side_effect=AssertionError('No default process')), \
             contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, 'replay-default', 'exec'), namespace)
        self.assertFalse(namespace['DUOC_REPLAY'])
        self.assertIsNone(namespace['KET_QUA_REPLAY'])
        self.assertFalse(self.state_path.exists())

    def test_real_replay_cell_fixture_preserves_existing_checkpoint_and_counts(self):
        import os
        from core9.phase01.raw_manifest import package_raw
        specs = self.fill()
        self.fixture.actions()
        package_raw(self.project, [v['raw_ref'] for v in specs], 'data/datasets/dataset_ver_1/manifest.json',
                    name='SYNTHETIC replay', received_from=self.source, execute=True)
        self.fixture.actions(processing=True)
        before = self.state_path.read_bytes()
        namespace = {'ROOT': self.project}
        with patch.dict(os.environ, {'CORE9_REPLAY_VER1': '1'}), contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.official_notebook_cell('official-replay-ver1'), 'replay-fixture', 'exec'), namespace)
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual(namespace['KET_QUA_REPLAY']['clean_by_group'], dict.fromkeys(GROUPS, 2))
        self.assertEqual(namespace['KET_QUA_REPLAY']['files_used'], 3)

    def test_real_replay_cell_refuses_to_create_new_run(self):
        import os
        source = self.official_notebook_cell('official-replay-ver1')
        with patch.dict(os.environ, {'CORE9_REPLAY_VER1': '1'}), self.assertRaisesRegex(RuntimeError, 'Chưa có checkpoint'):
            exec(compile(source, 'replay-no-run', 'exec'), {'ROOT': self.project})
        self.assertFalse(self.state_path.exists())

    def test_committed_report_cell_reads_fixture_with_all_actions_closed(self):
        self.fill()
        self.fixture.actions()
        before = self.state_path.read_bytes()
        config_before = (self.fixture.cfg / 'project.toml').read_bytes()
        namespace = {'ROOT': self.project}
        with patch.object(pipeline, 'process_official', side_effect=AssertionError('Read only')), \
             patch.object(pipeline, 'official_status', side_effect=AssertionError('No action-bound status')), \
             patch('IPython.display.display'), contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.official_notebook_cell('official-report-ver1'), 'report-fixture', 'exec'), namespace)
        self.assertEqual(namespace['BANG_KET_QUA_THAT']['clean_by_group'], dict.fromkeys(GROUPS, 2))
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual((self.fixture.cfg / 'project.toml').read_bytes(), config_before)

    def test_committed_report_cell_rejects_state_binding_mismatch(self):
        self.fill()
        self.fixture.actions()
        path = self.run / 'report.json'
        report = checked_document(json.loads(path.read_text(encoding='utf-8')))
        report['state_sha256'] = '0' * 64
        atomic_document(path, report)
        with self.assertRaisesRegex(RuntimeError, 'không khớp checkpoint'):
            exec(compile(self.official_notebook_cell('official-report-ver1'), 'report-bad-binding', 'exec'), {'ROOT': self.project})

    def test_report_viewer_does_not_open_checkpoint_while_writer_exists(self):
        self.fill()
        self.fixture.actions()
        before = self.state_path.read_bytes()
        lock = self.run / '.writer'
        lock.write_text('SYNTHETIC live writer', encoding='ascii')
        namespace = {'ROOT': self.project}
        with patch('core9.phase01.holdout_reader._read_json', side_effect=AssertionError('No live checkpoint read')), \
             contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.official_notebook_cell('official-report-ver1'), 'report-live-writer', 'exec'), namespace)
        self.assertIsNone(namespace['BANG_KET_QUA_THAT'])
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_real_replay_cell_rejects_uncommitted_manifest_suffix_before_api(self):
        import os
        from core9.phase01.raw_manifest import package_raw
        one = self.save('prefix')
        two = self.save('suffix', pairs=[('SYNTHETIC suffix', 'GIẢ LẬP tiếp')])
        self.process(one)
        self.fixture.actions()
        package_raw(self.project, [one['raw_ref'], two['raw_ref']], 'data/datasets/dataset_ver_1/manifest.json',
                    name='SYNTHETIC incomplete replay', received_from=self.source, execute=True)
        self.fixture.actions(processing=True)
        before = self.state_path.read_bytes()
        raw_before = {v['raw_ref']:(self.project/v['raw_ref']).read_bytes() for v in (one,two)}
        with patch.dict(os.environ, {'CORE9_REPLAY_VER1':'1'}), \
             patch.object(pipeline, 'process_official', side_effect=AssertionError('Do not process suffix')), \
             self.assertRaisesRegex(RuntimeError, 'chưa committed'):
            exec(compile(self.official_notebook_cell('official-replay-ver1'), 'replay-prefix-guard', 'exec'), {'ROOT':self.project})
        self.assertEqual(self.state_path.read_bytes(), before)
        self.assertEqual(len(self.state()['accepted']), 1)
        self.assertNotIn('suffix', self.state()['batches'])
        self.assertEqual({v['raw_ref']:(self.project/v['raw_ref']).read_bytes() for v in (one,two)},raw_before)

    def test_seen_cache_does_not_carry_rejected_url_between_batches_or_groups(self):
        url = ('https://a.example', 'https://b.example')
        one = self.save('urls-one', pairs=[url, ('SYNTHETIC first', 'GIẢ LẬP đầu')])
        two = self.save('urls-two', 'it_communication', [url, ('SYNTHETIC second', 'GIẢ LẬP hai')])
        result = self.process(one, two)
        for bid in ('urls-one', 'urls-two'):
            counts = result['batches'][bid]['counts']
            self.assertEqual((counts['screened_out'], counts['duplicate_train'], counts['accepted']), (1, 0, 1))
        self.assertEqual(result['clean_by_group'], dict(general=1, it_communication=1, it_technical=0))
        before = self.state_path.read_bytes()
        self.process(one, two)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_seen_cache_rebuild_after_failed_commit_preserves_prefix_and_cross_group_exact(self):
        first = self.save('prefix-cache')
        self.process(first)
        prefix = self.state()['accepted'][:]
        middle_pair = ('SYNTHETIC middle', 'GIẢ LẬP giữa')
        middle = self.save('middle-cache', 'it_communication', [middle_pair])
        original = pipeline._persist
        def fail_commit(ctx, state):
            if state['batches'].get('middle-cache', {}).get('status') == 'committed':
                raise OSError('SYNTHETIC cache commit failure')
            return original(ctx, state)
        with patch.object(pipeline, '_persist', side_effect=fail_commit), self.assertRaises(OSError):
            self.process(middle)
        state = self.state()
        self.assertEqual(state['accepted'], prefix)
        self.assertEqual(state['batches']['middle-cache']['status'], 'pending')
        self.assertIsNone(state['batches']['middle-cache']['counts'])
        last = self.save('last-cache', 'it_technical', [middle_pair, ('SYNTHETIC final', 'GIẢ LẬP cuối')])
        result = self.process(middle, last)
        self.assertEqual(result['batches']['middle-cache']['counts']['accepted'], 1)
        self.assertEqual(result['batches']['last-cache']['counts']['duplicate_train'], 1)
        self.assertEqual(result['batches']['last-cache']['counts']['accepted'], 1)
        self.assertEqual(self.state()['accepted'][:len(prefix)], prefix)

    def test_pause_boundary_progress_resume_matches_uninterrupted(self):
        one, two = self.save('pause-one'), self.save('pause-two', 'it_communication')
        events = []
        def progress(event):
            events.append(deepcopy(event))
            if event['event'] == 'committed' and event['completed_batches'] == 1:
                response = pipeline.request_pause(self.project, execute=True)
                self.assertFalse(response['paused'])
                self.assertTrue((self.run / '.writer').exists())
        paused = pipeline.process_official(self.project, [one, two], execute=True, progress=progress)
        self.assertEqual(paused['execution_status'], 'paused')
        self.assertFalse((self.run / '.writer').exists())
        self.assertEqual(events[-1]['event'], 'paused')
        self.assertTrue(events[-1]['writer_closed'])
        self.assertNotIn('pause-two', self.state()['batches'])
        first = deepcopy(self.state()['batches']['pause-one'])
        result = pipeline.process_official(self.project, [one, two], execute=True, resume=True, progress=events.append)
        self.assertEqual(result['clean_by_group'], dict(general=1, it_communication=1, it_technical=0))
        self.assertEqual(self.state()['batches']['pause-one'], first)
        self.assertFalse((self.run / 'pause-request.json').exists())
        self.assertEqual(events[-1]['completed_batches'], 2)
        self.assertEqual(events[-1]['last_completed_batch'], 'pause-two')
        self.assertEqual(events[-1]['last_completed_index'], 2)
        expected = self.state()
        # Cùng fixture/input từ đầu, chỉ đối chiếu accepted/counts/audit; không dữ liệu thật.
        self.state_path.unlink(); (self.run / 'report.json').unlink()
        self.process(one, two)
        self.assertEqual(self.state(), expected)

    def test_pause_idle_wrong_scope_and_stop_are_not_cleared(self):
        self.fixture.actions(processing=True)
        with self.assertRaisesRegex(PipelineError, 'Không có writer'):
            pipeline.request_pause(self.project, execute=True)
        one = self.save('wrong-pause')
        self.process(one)
        atomic_document(self.run / 'pause-request.json', {'schema_version':1, 'scope_sha256':'0'*64})
        before = self.state_path.read_bytes()
        with self.assertRaisesRegex(PipelineError, 'khác scope'):
            pipeline.process_official(self.project, [one], execute=True, resume=True)
        self.assertEqual(self.state_path.read_bytes(), before)
        (self.run / 'pause-request.json').unlink()
        stop = self.save('zero-pause', pairs=[('', 'GIẢ LẬP rỗng')])
        self.process(stop)
        before = self.state_path.read_bytes()
        with self.assertRaisesRegex(PipelineError, 'đã stop'):
            pipeline.process_official(self.project, [stop], execute=True, resume=True)
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_progress_does_not_claim_failed_commit(self):
        spec = self.save('progress-failure')
        original = pipeline._persist
        def fail(ctx, state):
            if state['batches']['progress-failure']['status'] == 'committed':
                raise OSError('SYNTHETIC failed commit')
            return original(ctx, state)
        events = []
        with patch.object(pipeline, '_persist', side_effect=fail), self.assertRaises(OSError):
            pipeline.process_official(self.project, [spec], execute=True, progress=events.append)
        self.assertFalse(any(e['event'] == 'committed' for e in events))
        self.assertEqual(self.state()['batches']['progress-failure']['status'], 'pending')
        self.assertEqual(len(self.state()['accepted']), 0)
        pipeline.process_official(self.project, [spec], execute=True, resume=True, progress=events.append)
        self.assertEqual(events[-1]['completed_batches'], 1)
        self.assertEqual(events[-1]['clean_by_group']['general'], 1)

    def test_status_and_pause_request_do_not_load_live_checkpoint(self):
        self.process(self.save('live-controls'))
        before = self.state_path.read_bytes()
        lock = self.run / '.writer'
        lock.write_text('SYNTHETIC writer', encoding='ascii')
        with patch.object(pipeline, '_load', side_effect=AssertionError('No live state read')):
            with self.assertRaisesRegex(PipelineError, 'Writer đang chạy'):
                pipeline.official_status(self.project, execute=True)
            result = pipeline.request_pause(self.project, execute=True)
        self.assertTrue(result['pause_requested'])
        self.assertFalse(result['paused'])
        self.assertEqual(self.state_path.read_bytes(), before)

    def test_pause_request_during_local_error_is_not_paused_acknowledgement(self):
        spec = self.save('local-pause-error')
        def fail(ctx, source):
            pipeline.request_pause(self.project, execute=True)
            raise OSError('SYNTHETIC input I/O after pause request')
        with patch.object(pipeline, '_raw', side_effect=fail), self.assertRaises(OSError):
            self.process(spec)
        result = pipeline.official_status(self.project, execute=True)
        self.assertEqual(result['execution_status'], 'pause_requested')
        self.assertEqual(result['pending_batches'], 1)
        self.assertEqual(result['clean_by_group']['general'], 0)
        self.assertIsNone(result['stop_reason'])
        self.assertIsNone(result['batches']['local-pause-error']['counts'])
        pipeline.process_official(self.project, [spec], execute=True, resume=True)
        self.assertEqual(len(self.state()['accepted']), 1)

    def test_abrupt_owned_child_recovers_same_pending_without_double_count(self):
        import subprocess, sys, time
        one, two = self.save('crash-one'), self.save('crash-two', 'it_technical')
        self.process(one)
        prefix = deepcopy(self.state()['accepted'])
        first = deepcopy(self.state()['batches']['crash-one'])
        ready = self.project / 'SYNTHETIC-ready'
        script = '''
import sys,json,time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import core9.phase01.official_files as p
root=Path(sys.argv[2]); spec=json.loads(sys.argv[3]); original=p._persist
def pause_pending(ctx,state):
 original(ctx,state)
 job=state['batches'].get(spec['target']['batch_id'])
 if job and job['status']=='pending' and job['input']['raw_sha256']:
  (root/'SYNTHETIC-ready').write_text('ready',encoding='ascii')
  time.sleep(60)
p._persist=pause_pending
p.process_official(root,[spec],execute=True)
'''
        command = [sys.executable, '-B', '-c', script, str(ROOT/'src'), str(self.project), json.dumps(two)]
        child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            until = time.monotonic() + 15
            while not ready.exists() and child.poll() is None and time.monotonic() < until:
                time.sleep(.05)
            self.assertTrue(ready.exists())
            self.assertIsNone(child.poll())
            child.terminate(); child.wait(timeout=10)
            self.assertIsNotNone(child.returncode)
            self.assertEqual(self.state()['accepted'], prefix)
            self.assertEqual(self.state()['batches']['crash-two']['status'], 'pending')
            self.assertTrue(self.state()['batches']['crash-two']['input']['raw_sha256'])
            # Chỉ marker của child fixture đã chết, không xóa checkpoint/pending.
            lock = self.run / '.writer'
            self.assertTrue(lock.exists()); self.assertEqual(len(lock.read_text(encoding='ascii')), 32)
            lock.unlink()
            events=[]
            result=pipeline.process_official(self.project,[one,two],execute=True,resume=True,progress=events.append)
            self.assertEqual(result['clean_by_group'],dict(general=1,it_communication=0,it_technical=1))
            self.assertEqual(self.state()['accepted'][:1],prefix)
            self.assertEqual(self.state()['batches']['crash-one'],first)
            self.assertEqual(events[-1]['completed_batches'],2)
        finally:
            if child.poll() is None:
                child.terminate();child.wait(timeout=10)
