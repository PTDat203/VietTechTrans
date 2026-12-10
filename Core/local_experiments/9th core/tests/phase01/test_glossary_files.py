"""Đường file chính thức trong project giả dưới .synthetic_runs; không đọc train thật."""

from copy import deepcopy
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT
from core9.phase01.glossary_files import GlossaryFileWorkspace, file_command
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest


class GlossaryFileTests(FixtureCase):
    @contextlib.contextmanager
    def interrupted_temp(self, parent, phase):
        """Lỗi sau I/O thật vào temp, không mock trước khi tạo/ghi file."""
        real_open, real_fsync = Path.open, os.fsync
        descriptors = set()

        class FaultHandle:
            def __init__(self, handle): self.handle = handle
            def __enter__(self):
                self.handle.__enter__()
                descriptors.add(self.handle.fileno())
                return self
            def __exit__(self, *args):
                descriptors.discard(self.handle.fileno())
                return self.handle.__exit__(*args)
            def write(self, raw):
                if phase == 'write':
                    self.handle.write(raw[:7])
                    self.handle.flush()
                    raise OSError('SYNTHETIC after partial write')
                return self.handle.write(raw)
            def flush(self):
                self.handle.flush()
                if phase == 'flush': raise OSError('SYNTHETIC after flush')
            def fileno(self): return self.handle.fileno()

        def opening(path, mode='r', *args, **kwargs):
            handle = real_open(path, mode, *args, **kwargs)
            if mode == 'xb' and path.parent == parent and path.name.endswith('.tmp'):
                return FaultHandle(handle)
            return handle

        def syncing(fd):
            real_fsync(fd)
            if phase == 'fsync' and fd in descriptors:
                raise OSError('SYNTHETIC after fsync')

        with patch.object(Path, 'open', new=opening), patch('core9.phase01.storage.os.fsync', new=syncing):
            yield

    def setUp(self):
        super().setUp()
        self.project = self.ws.root / 'file-project'
        config = self.project / 'configs/phase01'
        config.mkdir(parents=True)
        for name in ('project.toml', 'policy.json', 'generation.json', 'holdout.json', 'active_holdout.json', 'glossary.json'):
            (config / name).write_bytes((ROOT / 'configs/phase01' / name).read_bytes())
        path = config / 'project.toml'
        path.write_text(path.read_text(encoding='utf-8').replace('glossary = false', 'glossary = true'), encoding='utf-8')
        policy = json.loads((config / 'policy.json').read_text(encoding='utf-8'))
        policy['targets']['train'] = {g: 2 for g in policy['targets']['train']}
        (config / 'policy.json').write_bytes(canonical(policy))
        self.train_ref = 'data/train/finalized/fixture.json'
        self.session_ref = 'data/glossary/file-fixture'
        rows = []
        for group in policy['targets']['train']:
            for i in range(2):
                rows.append({'pair_id': f'fixture-{group}-{i}', 'en': f'SYNTHETIC cache {group} {i}',
                    'vi': f'GIẢ LẬP bộ nhớ đệm {group} {i}', 'group': group, 'data_type': 'ai',
                    'development_use': True, 'permitted_uses': ['train'], 'source': {
                        'project_ref': 'core9-phase01', 'source_ref': 'fixture-only', 'ordinal': i,
                        'rights_evidence_ref': 'fixture-not-runtime', 'attribution_ref': None}})
        # Cờ protocol chính thức được giả lập CHỈ trong project fixture, không ở data thật.
        self.payload = {'schema_version': 1, 'project': 'core9-phase01', 'kind': 'finalized-accepted-train',
                        'synthetic': False, 'status': 'finalized', 'targets': policy['targets']['train'], 'accepted': rows}
        self.pin_train(self.payload)
        self.original_train = (self.project / self.train_ref).read_bytes()

    def pin_train(self, value):
        atomic_document(self.project / self.train_ref, value)
        self.pin = digest(value)

    def open(self, **changes):
        args = dict(session_ref=self.session_ref, train_ref=self.train_ref, train_sha256=self.pin, execute=True)
        args.update(changes)
        return GlossaryFileWorkspace(self.project, **args)

    def init(self):
        ws = self.open()
        file_command('init', ws)
        return ws

    def response(self, ws, request):
        batch_id = request['batch_id']
        payload = json.loads((self.project / request['request_ref']).read_text(encoding='utf-8'))
        if payload['stage'] == 'identify':
            decisions = []
            for c in payload['items']:
                selected = c['term'] in ('cache', 'bộ nhớ đệm')
                decisions.append({'candidate_id': c['candidate_id'], 'status': 'it' if selected else 'not_it',
                                  'reason': 'SYNTHETIC fixture only'})
            value = {'batch_id': batch_id, 'decisions': decisions}
        else:
            template = self.project / request['response_template_ref']
            original = template.read_bytes()
            value = json.loads(original)
            self.assertEqual(set(value), {'batch_id', 'definitions'})
            self.assertTrue(all(e['definition_en'] is None and e['definition_vi'] is None for e in value['definitions']))
            for e in value['definitions']:
                e.update(definition_en='SYNTHETIC definition.', definition_vi='GIẢ LẬP định nghĩa.')
            self.assertEqual(template.read_bytes(), original)
        relative = ws.session_ref + '/inbox/' + batch_id + '.json'
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        # Giữ whitespace/Unicode bytes để kiểm capture nguyên vẹn, không canonical lại.
        path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8') + b'\n')
        return relative

    def drive(self, ws, stages=('identify', 'define')):
        for stage in stages:
            while True:
                result = file_command('request', self.open(session_ref=ws.session_ref), stage=stage)
                if 'batch_id' not in result:
                    break
                inbox = self.response(ws, result)
                before = file_command('receive', self.open(session_ref=ws.session_ref), batch_id=result['batch_id'], response_ref=inbox)
                self.assertEqual(before['pending_batches'], 1)
                raw = self.project / ws.session_ref / 'responses' / (result['batch_id'] + '.json')
                self.assertEqual(raw.read_bytes(), (self.project / inbox).read_bytes())
                file_command('process', self.open(session_ref=ws.session_ref), batch_id=result['batch_id'])

    def test_file_roundtrip_resume_export_and_train_immutable(self):
        ws = self.init()
        state = ws.read(ws.glossary_ref, checked=True)
        cache = next(c for c in state['candidates'] if c['language'] == 'en' and c['term'] == 'cache')
        self.assertEqual(cache['frequency'], 4)
        groups_by_ref = {p['pair_id']: p['group'] for p in self.payload['accepted']}
        self.assertEqual({groups_by_ref[r] for r in cache['source_refs']},
                         {'it_communication', 'it_technical'})
        self.assertTrue(all(groups_by_ref[r] != 'general' for c in state['candidates'] for r in c['source_refs']))
        self.drive(ws)
        out = file_command('export', self.open())
        result = checked_document(json.loads((self.project / out['export_ref']).read_text(encoding='utf-8')))
        self.assertEqual(len(result['entries']), 2)
        self.assertTrue(result['complete'])
        self.assertFalse(result['synthetic'])
        self.assertFalse(result['report']['runtime_verified'])
        self.assertEqual(result['report']['handoff'], 'manual_file_unverified')
        self.assertEqual(self.original_train, (self.project / self.train_ref).read_bytes())
        self.assertEqual(file_command('init', self.open())['entries']['complete'], 2)

    def test_execute_action_closed_and_missing_train_no_data_io_or_outputs(self):
        with patch.object(GlossaryFileWorkspace, '_read_finalized_train', side_effect=AssertionError('data I/O before guard')):
            with self.assertRaises(PipelineError): self.open(execute=False)
            p = self.project / 'configs/phase01/project.toml'
            p.write_text(p.read_text(encoding='utf-8').replace('glossary = true', 'glossary = false'), encoding='utf-8')
            with self.assertRaises(PipelineError): self.open()
        self.assertFalse((self.project / self.session_ref).exists())

    def test_missing_input_bad_hash_and_unfinalized_never_create_session(self):
        for kind in ('missing', 'hash', 'status', 'synthetic', 'kind', 'project'):
            with self.subTest(kind=kind):
                if kind == 'missing':
                    with self.assertRaises(FileNotFoundError): self.open(train_ref='data/train/finalized/missing.json')
                elif kind == 'hash':
                    with self.assertRaises(PipelineError): self.open(train_sha256='0' * 64)
                else:
                    value = deepcopy(self.payload)
                    value[kind] = {'status': 'pending', 'synthetic': True, 'kind': 'raw', 'project': 'other'}[kind]
                    self.pin_train(value)
                    with self.assertRaises(PipelineError): self.open()
                self.assertFalse((self.project / self.session_ref).exists())

    def test_reader_rejects_quota_duplicates_wrong_rights_type_and_not_normalized(self):
        for kind in ('quota', 'duplicate_id', 'duplicate_pair', 'rights', 'type', 'normalization', 'holdout_field'):
            value = deepcopy(self.payload)
            if kind == 'quota': value['accepted'].pop()
            if kind == 'duplicate_id': value['accepted'][1]['pair_id'] = value['accepted'][0]['pair_id']
            if kind == 'duplicate_pair':
                for lang in ('en', 'vi'): value['accepted'][1][lang] = value['accepted'][0][lang]
            if kind == 'rights': value['accepted'][0]['permitted_uses'] = ['test']
            if kind == 'type': value['accepted'][0]['data_type'] = 'real'
            if kind == 'normalization': value['accepted'][0]['vi'] = 'a\u0301 fixture'
            if kind == 'holdout_field': value['holdout'] = {'test': []}
            self.pin_train(value)
            with self.subTest(kind=kind), self.assertRaises(PipelineError): self.open()

    def test_path_scope_no_trial_holdout_other_project_or_escape(self):
        for name in ('../8th core/data.json', 'data/holdout/lock.json', 'data/train/raw/official/a.json', 'data/_thu_nghiem_co_the_xoa/raw.json'):
            with self.subTest(name=name), self.assertRaises(ValueError): self.open(train_ref=name)
        for name in ('data/glossary/../escape', 'data/glossary/a/b', 'data/train/finalized'):
            with self.assertRaises(PipelineError): self.open(session_ref=name)
        ws = self.init()
        for path in ('data/holdout/lock.json', '../escape', 'data/glossary/other/state.json'):
            with self.assertRaises(ValueError): ws.path(path)
        with ws.writer(), self.assertRaises(PipelineError): ws.write(ws.state_ref, {})

    def test_source_settings_hash_changed_and_scope_cannot_rebind(self):
        ws = self.init()
        value = deepcopy(self.payload)
        value['accepted'][0]['en'] += ' changed'
        self.pin_train(value)
        # Hash được chốt cũ vẫn lỗi dù artifact tự checksum mới.
        with self.assertRaises(PipelineError): ws.check_ready()
        fresh = self.open()
        with self.assertRaises(PipelineError): file_command('init', fresh)

    def test_request_file_local_failure_recovers_same_job_without_new_batch(self):
        ws = self.init()
        with patch('core9.phase01.glossary_files.export_request', side_effect=PermissionError('fixture denied')):
            with self.assertRaises(PermissionError): file_command('request', ws, stage='identify')
        state = ws.read(ws.glossary_ref, checked=True)
        self.assertEqual(len(state['jobs']), 1)
        batch_id = next(iter(state['jobs']))
        recovered = file_command('request', self.open(), batch_id=batch_id)
        self.assertEqual(recovered['batch_id'], batch_id)
        self.assertEqual(file_command('status', self.open())['batches_used'], 1)
        path = self.project / recovered['request_ref']
        path.write_bytes(b'{}')
        with self.assertRaises(PipelineError): file_command('request', self.open(), batch_id=batch_id)

    def test_file_receive_requires_pinned_target_request_and_correct_inbox(self):
        ws = self.init()
        with self.assertRaises(PipelineError): file_command('receive', ws, batch_id='unknown', response_ref='x')
        req = file_command('request', ws, stage='identify')
        inbox = self.response(ws, req)
        with self.assertRaises(ValueError): file_command('receive', ws, batch_id=req['batch_id'], response_ref=self.train_ref)
        self.assertEqual(file_command('status', ws)['pending_batches'], 1)
        file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        with self.assertRaises(PipelineError): file_command('request', ws, batch_id=req['batch_id'])

    def test_cli_file_flow_with_project_arguments_and_failure_guard(self):
        from core9.phase01.cli import main as config_main
        spec = importlib.util.spec_from_file_location('core9_glossary_script', ROOT / 'scripts/phase01/legacy_glossary.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        common = ['--project-root', str(self.project), '--train-ref', self.train_ref,
                  '--train-sha256', self.pin, '--session-ref', self.session_ref]
        with patch.object(GlossaryFileWorkspace, '_read_finalized_train', side_effect=AssertionError('config inspection read data')):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(config_main(['--project-root', str(self.project), 'check-config']), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(module.main(['init', *common]), 2)
        self.assertFalse((self.project / self.session_ref).exists())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(['init', '--execute', *common]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(module.main(['request', '--stage', 'identify', '--execute', *common]), 0)
        request = json.loads(out.getvalue())
        inbox = self.response(self.open(), request)
        for command in ('receive', 'process', 'status'):
            args = [command, '--execute', *common]
            if command != 'status': args += ['--batch-id', request['batch_id']]
            if command == 'receive': args += ['--response-ref', inbox]
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(module.main(args), 0)

    def test_file_budget_byte_limits_and_failed_batch_cannot_be_reissued(self):
        config = self.project / 'configs/phase01/glossary.json'
        settings = json.loads(config.read_text(encoding='utf-8'))
        settings.update(max_batches=1, identify_batch_size=100, request_byte_limit=131072)
        config.write_bytes(canonical(settings))
        ws = self.init()
        req = file_command('request', ws, stage='identify')
        inbox = self.response(ws, req)
        value = json.loads((self.project / inbox).read_text(encoding='utf-8'))
        value['batch_id'] = 'wrong'
        (self.project / inbox).write_bytes(canonical(value))
        file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        with self.assertRaises(PipelineError): file_command('process', ws, batch_id=req['batch_id'])
        for command in ('request', 'process'):
            with self.assertRaises(PipelineError): file_command(command, self.open(), batch_id=req['batch_id'])
        self.assertEqual(file_command('status', self.open())['batches_remaining'], 0)
        self.assertEqual((self.project / self.train_ref).read_bytes(), self.original_train)

    def test_successful_batch_still_consumes_budget_after_reopen(self):
        p = self.project / 'configs/phase01/glossary.json'
        settings = json.loads(p.read_text(encoding='utf-8'))
        settings.update(max_batches=1, identify_batch_size=100, request_byte_limit=131072)
        p.write_bytes(canonical(settings))
        ws = self.init()
        req = file_command('request', ws, stage='identify')
        inbox = self.response(ws, req)
        file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        file_command('process', ws, batch_id=req['batch_id'])
        result = file_command('request', self.open(), stage='define')
        self.assertEqual((result['batches_used'], result['batches_remaining'], result['stop_reason']), (1, 0, 'batch_limit'))
        before = ws.glossary_ref.read_bytes()
        file_command('process', self.open(), batch_id=req['batch_id'])
        self.assertEqual(ws.glossary_ref.read_bytes(), before)

    def test_config_settings_dispatch_and_other_actions_cannot_change_scope(self):
        ws = self.init()
        p = self.project / 'configs/phase01/glossary.json'
        settings = json.loads(p.read_text(encoding='utf-8'))
        settings['max_batches'] += 1
        p.write_bytes(canonical(settings))
        with self.assertRaises(PipelineError): file_command('status', self.open())
        p = self.project / 'configs/phase01/generation.json'
        settings = json.loads(p.read_text(encoding='utf-8'))
        settings['dispatch_enabled'] = True
        p.write_bytes(canonical(settings))
        with self.assertRaises(ValueError): self.open()

    def test_file_atomic_local_commit_failure_and_single_writer(self):
        ws = self.init()
        req = file_command('request', ws, stage='identify')
        inbox = self.response(ws, req)
        file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        before = ws.glossary_ref.read_bytes()
        with patch('core9.phase01.glossary_files.atomic_document', side_effect=OSError('fixture local failed')):
            with self.assertRaises(OSError): file_command('process', ws, batch_id=req['batch_id'])
        self.assertEqual(ws.glossary_ref.read_bytes(), before)
        self.assertEqual(file_command('status', self.open())['pending_batches'], 1)
        with ws.writer(), self.assertRaises(FileExistsError):
            with self.open().writer(): pass
        file_command('process', self.open(), batch_id=req['batch_id'])

    def test_file_byte_caps_keep_original_input_and_stop_no_fake_rejection(self):
        p = self.project / 'configs/phase01/glossary.json'
        settings = json.loads(p.read_text(encoding='utf-8'))
        settings['response_byte_limit'] = 8
        p.write_bytes(canonical(settings))
        ws = self.init()
        req = file_command('request', ws, stage='identify')
        inbox = self.response(ws, req)
        original = (self.project / inbox).read_bytes()
        with self.assertRaises(PipelineError): file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        state = ws.read(ws.glossary_ref, checked=True)
        self.assertEqual(state['stop_reason'], 'ai_contract')
        self.assertEqual(state['jobs'][req['batch_id']]['response_ref'], inbox)
        self.assertEqual(original, (self.project / inbox).read_bytes())

    def test_definition_template_wrong_id_extra_missing_or_renamed_field_stops_batch(self):
        for kind in ('id', 'extra', 'missing', 'field'):
            ws = self.open(session_ref='data/glossary/template-' + kind)
            file_command('init', ws)
            self.drive(ws, stages=('identify',))
            req = file_command('request', ws, stage='define')
            template = self.project / req['response_template_ref']
            original = template.read_bytes()
            inbox = self.response(ws, req)
            value = json.loads((self.project / inbox).read_text(encoding='utf-8'))
            if kind == 'id': value['definitions'][0]['entry_id'] = 'unknown'
            if kind == 'extra': value['definitions'].append(deepcopy(value['definitions'][0]))
            if kind == 'missing': value['definitions'].pop()
            if kind == 'field': value['definitions'][0]['english'] = value['definitions'][0].pop('definition_en')
            (self.project / inbox).write_bytes(canonical(value))
            file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                file_command('process', ws, batch_id=req['batch_id'])
            self.assertEqual(template.read_bytes(), original)
            self.assertEqual(file_command('status', ws)['entries']['complete'], 0)

    def test_original_template_modified_is_local_error_before_receive(self):
        ws = self.init()
        self.drive(ws, stages=('identify',))
        req = file_command('request', ws, stage='define')
        inbox = self.response(ws, req)
        template = self.project / req['response_template_ref']
        template.write_bytes(b'{}')
        before = ws.glossary_ref.read_bytes()
        with self.assertRaises(PipelineError): file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
        self.assertEqual(ws.glossary_ref.read_bytes(), before)

    def test_request_interrupted_write_flush_fsync_recovers_same_pinned_job(self):
        for phase in ('write', 'flush', 'fsync'):
            ws = self.open(session_ref='data/glossary/request-' + phase)
            file_command('init', ws)
            parent = ws.session_dir / 'requests'
            with self.interrupted_temp(parent, phase), self.assertRaises(OSError):
                file_command('request', ws, stage='identify')
            state = ws.read(ws.glossary_ref, checked=True)
            self.assertEqual(len(state['jobs']), 1)
            bid = next(iter(state['jobs']))
            target = parent / (bid + '.json')
            self.assertFalse(target.exists())
            self.assertEqual(list(parent.glob('*.tmp')), [])
            self.assertEqual(state['jobs'][bid]['status'], 'prepared')
            self.assertIsNone(state['stop_reason'])
            result = file_command('request', ws, batch_id=bid)
            self.assertEqual(target.read_bytes(), canonical(state['jobs'][bid]['request']))
            self.assertEqual(result['batch_id'], bid)
            report = file_command('status', ws)
            self.assertEqual((report['batches_used'], report['pending_batches']), (1, 1))
            target.write_bytes(b'EXISTING DIFFERENT')
            with self.assertRaises(PipelineError): file_command('request', ws, batch_id=bid)
            self.assertEqual(target.read_bytes(), b'EXISTING DIFFERENT')

    def test_template_interrupted_write_flush_fsync_keeps_request_and_recovers(self):
        for phase in ('write', 'flush', 'fsync'):
            ws = self.open(session_ref='data/glossary/template-io-' + phase)
            file_command('init', ws)
            self.drive(ws, stages=('identify',))
            parent = ws.session_dir / 'templates'
            with self.interrupted_temp(parent, phase), self.assertRaises(OSError):
                file_command('request', ws, stage='define')
            state = ws.read(ws.glossary_ref, checked=True)
            bid = next(b for b, j in state['jobs'].items() if j['status'] == 'prepared')
            target = parent / (bid + '.json')
            count = len(state['jobs'])
            request = ws.session_dir / 'requests' / (bid + '.json')
            before = request.read_bytes()
            self.assertFalse(target.exists())
            self.assertEqual(list(parent.glob('*.tmp')), [])
            result = file_command('request', ws, batch_id=bid)
            self.assertEqual(request.read_bytes(), before)
            self.assertEqual(result['response_template_ref'], ws.binding_ref(target))
            self.assertTrue(all(e['definition_vi'] is None for e in json.loads(target.read_bytes())['definitions']))
            report = file_command('status', ws)
            self.assertEqual((report['batches_used'], report['pending_batches']), (count, 1))

    def test_raw_interrupted_write_flush_fsync_keeps_pending_and_same_input_recovers(self):
        for phase in ('write', 'flush', 'fsync'):
            ws = self.open(session_ref='data/glossary/raw-' + phase)
            file_command('init', ws)
            req = file_command('request', ws, stage='identify')
            inbox = self.response(ws, req)
            original = (self.project / inbox).read_bytes()
            before = ws.glossary_ref.read_bytes()
            parent = ws.session_dir / 'responses'
            with self.interrupted_temp(parent, phase), self.assertRaises(OSError):
                file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
            self.assertFalse((parent / (req['batch_id'] + '.json')).exists())
            self.assertEqual(list(parent.glob('*.tmp')), [])
            self.assertEqual(ws.glossary_ref.read_bytes(), before)
            self.assertEqual((self.project / inbox).read_bytes(), original)
            report = file_command('receive', ws, batch_id=req['batch_id'], response_ref=inbox)
            self.assertEqual((report['batches_used'], report['pending_batches']), (1, 1))
            self.assertEqual((parent / (req['batch_id'] + '.json')).read_bytes(), original)
            file_command('process', ws, batch_id=req['batch_id'])
