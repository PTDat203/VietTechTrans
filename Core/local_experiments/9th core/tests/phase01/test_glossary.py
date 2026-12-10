"""Fixture viết tay cho glossary IT; không gọi model, không đọc câu thật."""

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT, ai_pair, groups
from core9.phase01.generation import load_run
from core9.phase01.glossary import (collect_candidates, export_glossary, glossary_report,
    load_settings, prepare_glossary_batch, process_glossary_response,
    receive_glossary_response, validate_settings)
from core9.phase01.processing import finalize_train
from core9.phase01.storage import PipelineError, canonical, digest


class GlossaryTests(FixtureCase):
    def settings(self, **changes):
        settings = load_settings(ROOT)
        settings.update(max_candidates_per_language=60, identify_batch_size=100,
                        define_batch_size=100, max_batches=20)
        settings.update(changes)
        return settings

    def build(self, **changes):
        self.boot(groups(it_technical=3))
        self.process(self.request(count=3, group='it_technical'), [
            ai_pair('SYNTHETIC cache window alpha `private_key`', 'GIẢ LẬP bộ nhớ đệm alpha', 'it_technical'),
            ai_pair('SYNTHETIC cache window beta `private_key`', 'GIẢ LẬP bộ nhớ đệm beta', 'it_technical'),
            ai_pair('SYNTHETIC wall window gamma', 'GIẢ LẬP tường gamma', 'it_technical')])
        finalize_train(self.ref, self.targets, workspace=self.ws)
        self.train_before = self.ref.read_bytes()
        return collect_candidates(self.ref, destination=Path('glossary'),
                                  settings=self.settings(**changes), workspace=self.ws)

    def identify(self, request, *, pending=None):
        decisions = []
        for c in request['items']:
            selected = c['term'] in ('cache', 'bộ nhớ đệm')
            status = 'pending' if c['term'] == pending else 'it' if selected else 'not_it'
            decisions.append({'candidate_id': c['candidate_id'], 'status': status,
                              'reason': 'SYNTHETIC decision, không là kết quả AI'})
        return {'batch_id': request['batch_id'], 'decisions': decisions}

    def definitions(self, request, *, missing=False):
        return {'batch_id': request['batch_id'], 'definitions': [
            {'entry_id': e['entry_id'], 'definition_en': 'SYNTHETIC authored definition.',
             'definition_vi': None if missing else 'GIẢ LẬP định nghĩa riêng.'} for e in request['items']]}

    def accept(self, ref, request, response):
        source = self.write('inbox/' + request['batch_id'] + '.json', response)
        saved = receive_glossary_response(ref, request['batch_id'], source, workspace=self.ws)
        self.assertEqual(saved.read_bytes(), source.read_bytes())
        report = glossary_report(ref, workspace=self.ws)
        self.assertEqual(report['pending_batches'], 1)
        return process_glossary_response(ref, request['batch_id'], workspace=self.ws)

    def identify_all(self, ref, **options):
        while True:
            req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
            if req is None:
                return
            self.accept(ref, req, self.identify(req, **options))

    def test_only_it_groups_supply_candidates_frequency_and_refs(self):
        self.boot(groups(2, 1, 1))
        rows = {
            'general': [('cache generalonly boundary alpha', 'bộ nhớ đệm ngoài alpha'),
                        ('cache generalonly beta', 'bộ nhớ đệm ngoài beta')],
            'it_communication': [('cache boundary communication', 'bộ nhớ đệm trao đổi')],
            'it_technical': [('cache technical', 'bộ nhớ đệm kỹ thuật')],
        }
        for group, pairs in rows.items():
            self.process(self.request(name='scope-' + group, count=len(pairs), group=group),
                         [ai_pair('SYNTHETIC ' + en, 'GIẢ LẬP ' + vi, group) for en, vi in pairs])
        finalize_train(self.ref, self.targets, workspace=self.ws)
        before = self.ref.read_bytes()
        ref = collect_candidates(self.ref, destination=Path('glossary'),
                                 settings=self.settings(), workspace=self.ws)
        state = self.ws.read(ref, checked=True)
        groups_by_ref = {p['pair_id']: p['group'] for p in load_run(self.ws)['accepted']}
        cache = next(c for c in state['candidates'] if c['language'] == 'en' and c['term'] == 'cache')
        self.assertEqual(cache['frequency'], 2)
        self.assertEqual(len(cache['source_refs']), 2)
        self.assertEqual(cache['groups'], ['it_communication', 'it_technical'])
        self.assertFalse({'generalonly', 'boundary'} & {c['term'] for c in state['candidates']})
        self.assertTrue(all(groups_by_ref[r] != 'general' for c in state['candidates'] for r in c['source_refs']))
        self.identify_all(ref)
        request = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        self.accept(ref, request, self.definitions(request))
        output = self.ws.read(export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws), checked=True)
        self.assertEqual({(e['language'], e['term']) for e in output['entries']},
                         {('en', 'cache'), ('vi', 'bộ nhớ đệm')})
        self.assertTrue(all(groups_by_ref[r] != 'general' for e in output['entries'] for r in e['source_refs']))
        self.assertEqual(self.ref.read_bytes(), before)
        # Ref General dù chứa đúng term cũng không được nhập vào checkpoint.
        cache = next(c for c in state['candidates'] if c['language'] == 'en' and c['term'] == 'cache')
        outside = next(r for r, group in groups_by_ref.items() if group == 'general')
        cache['source_refs'].append(outside)
        cache['occurrences'][outside] = 1
        with self.ws.writer():
            self.ws.write(ref, state)
        with self.assertRaisesRegex(PipelineError, 'Candidate/ref/language binding'):
            glossary_report(ref, workspace=self.ws)

    def test_general_only_train_produces_no_glossary_candidates(self):
        self.boot(groups(2))
        self.process(self.request(count=2), [
            ai_pair('SYNTHETIC cache alpha', 'GIẢ LẬP bộ nhớ đệm alpha'),
            ai_pair('SYNTHETIC cache beta', 'GIẢ LẬP bộ nhớ đệm beta')])
        finalize_train(self.ref, self.targets, workspace=self.ws)
        ref = collect_candidates(self.ref, destination=Path('glossary'),
                                 settings=self.settings(), workspace=self.ws)
        state = self.ws.read(ref, checked=True)
        self.assertEqual(state['candidates'], [])
        self.assertTrue(all(stats['before_frequency_filter'] == 0 for stats in state['candidate_stats'].values()))
        self.assertIsNone(prepare_glossary_batch(ref, 'identify', workspace=self.ws))

    def test_source_group_config_cannot_include_general_or_omit_it_group(self):
        for source_groups in (['general', 'it_technical'], ['it_technical'],
                              ['it_communication', 'it_technical', 'general'],
                              ['it_communication', 'it_communication'], 'it_technical'):
            with self.subTest(source_groups=source_groups), self.assertRaises(PipelineError):
                validate_settings(self.settings(source_groups=source_groups))
        legacy = self.settings()
        del legacy['source_groups']
        legacy['schema_version'] = 1
        with self.assertRaises(PipelineError):
            validate_settings(legacy)

    def test_full_flow_two_independent_languages_and_train_unchanged(self):
        ref = self.build()
        initial = self.ws.read(ref, checked=True)
        self.assertEqual(initial['schema_version'], 3)
        self.identify_all(ref)
        state = self.ws.read(ref, checked=True)
        self.assertEqual({(e['language'], e['term']) for e in state['entries']},
                         {('en', 'cache'), ('vi', 'bộ nhớ đệm')})
        self.assertTrue(all(e['status'] == 'unprocessed' for e in state['entries']))
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        self.assertTrue(all(set(item) == {'entry_id', 'language', 'term', 'groups'} for item in req['items']))
        report = self.accept(ref, req, self.definitions(req))
        self.assertEqual(report['entries']['complete'], 2)
        self.assertFalse(report['runtime_verified'])
        output = export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws)
        result = self.ws.read(output, checked=True)
        self.assertTrue(result['complete'])
        self.assertEqual(len(result['entries']), 2)
        self.assertEqual(result['schema_version'], 3)
        self.assertTrue(all(set(e) == {'entry_id', 'language', 'term', 'groups', 'definition_en',
                                      'definition_vi', 'frequency', 'source_refs'} for e in result['entries']))
        self.assertTrue(all(e['groups'] == ['it_technical'] and e['frequency'] == 2
                            and len(e['source_refs']) == 2 for e in result['entries']))
        self.assertEqual(self.train_before, self.ref.read_bytes())

    def test_replay_resume_completed_entries_and_raw_are_immutable(self):
        ref = self.build()
        self.identify_all(ref)
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        response = self.definitions(req)
        self.accept(ref, req, response)
        before = ref.read_bytes()
        source = self.write('inbox/replay.json', response)
        receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        process_glossary_response(ref, req['batch_id'], workspace=self.ws)
        self.assertEqual(before, ref.read_bytes())
        self.assertIsNone(prepare_glossary_batch(ref, 'define', workspace=self.ws))
        self.assertEqual(ref, collect_candidates(self.ref, destination=Path('glossary'), settings=self.settings(), workspace=self.ws))
        bad = self.write('inbox/changed.json', {**response, 'extra': 1})
        with self.assertRaises(PipelineError):
            receive_glossary_response(ref, req['batch_id'], bad, workspace=self.ws)
        self.assertEqual(before, ref.read_bytes())

    def test_uncertain_term_or_missing_definition_is_pending_and_not_exported(self):
        ref = self.build()
        self.identify_all(ref, pending='window')
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        report = self.accept(ref, req, self.definitions(req, missing=True))
        self.assertEqual(report['entries']['pending'], 2)
        self.assertGreaterEqual(report['candidates']['pending'], 1)
        self.assertIsNone(prepare_glossary_batch(ref, 'define', workspace=self.ws))
        out = self.ws.read(export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws), checked=True)
        self.assertFalse(out['complete'])
        self.assertEqual(out['entries'], [])

    def test_candidate_caps_frequency_literal_and_determinism(self):
        ref = self.build(max_candidates_per_language=4)
        state = self.ws.read(ref, checked=True)
        candidates = state['candidates']
        self.assertEqual(len(candidates), 8)
        self.assertTrue(all(len(c['source_refs']) >= 2 and c['groups'] == ['it_technical'] for c in candidates))
        self.assertTrue(all('contexts' not in c for c in candidates))
        self.assertFalse(any('private' in c['term'] or 'alpha' in c['term'] for c in candidates))
        second = collect_candidates(self.ref, destination=Path('second'), settings=self.settings(max_candidates_per_language=4), workspace=self.ws)
        self.assertEqual(candidates, self.ws.read(second, checked=True)['candidates'])
        self.assertGreater(state['candidate_stats']['en']['outside_candidate_limit'], 0)

    def test_batch_failure_is_atomic_no_retry_or_definition_stage(self):
        ref = self.build()
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        response = self.identify(req)
        response['decisions'][-1]['candidate_id'] = response['decisions'][0]['candidate_id']
        source = self.write('bad.json', response)
        raw = receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        with self.assertRaises(PipelineError):
            process_glossary_response(ref, req['batch_id'], workspace=self.ws)
        state = self.ws.read(ref, checked=True)
        self.assertEqual(state['entries'], [])
        self.assertTrue(all(c['status'] == 'unprocessed' for c in state['candidates']))
        self.assertEqual(state['stop_reason'], 'ai_contract')
        self.assertEqual(raw.read_bytes(), source.read_bytes())
        for stage in ('identify', 'define'):
            with self.assertRaises(PipelineError):
                prepare_glossary_batch(ref, stage, workspace=self.ws)
        with self.assertRaises(PipelineError):
            process_glossary_response(ref, req['batch_id'], workspace=self.ws)

    def test_wrong_batch_refs_missing_extra_or_duplicate_json_stop_whole_target(self):
        ref = self.build()
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        base = self.identify(req)
        variants = []
        for kind in ('batch', 'refs', 'count', 'extra', 'senses'):
            value = deepcopy(base)
            if kind == 'batch': value['batch_id'] = 'other'
            if kind == 'count': value['decisions'].pop()
            if kind == 'extra': value['extra'] = True
            it = next(d for d in value['decisions'] if d['status'] == 'it')
            if kind == 'refs': it['source_refs'] = ['holdout-t']
            if kind == 'senses': it['senses'] = [{'sense': 'legacy'}]
            variants.append((kind, canonical(value)))
        variants.append(('duplicate-json', b'{"batch_id":"a","batch_id":"b","decisions":[]}'))
        original = ref.read_bytes()
        for kind, raw in variants:
            # Mỗi biến thể có checkpoint synthetic độc lập, không retry batch thật.
            other = Path('cases') / kind / 'state.json'
            with self.ws.writer(): self.ws.write(other, self.ws.read(ref, checked=True))
            inbox = self.ws.path('inbox/' + kind + '.json')
            inbox.parent.mkdir(parents=True, exist_ok=True)
            inbox.write_bytes(raw)
            receive_glossary_response(other, req['batch_id'], inbox, workspace=self.ws)
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                process_glossary_response(other, req['batch_id'], workspace=self.ws)
            self.assertEqual(self.ws.read(other, checked=True)['entries'], [])
        self.assertEqual(ref.read_bytes(), original)

    def test_local_io_receive_commit_failure_retains_pending_and_recovers_without_ai_retry(self):
        ref = self.build()
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        source = self.write('inbox.json', self.identify(req))
        before = ref.read_bytes()
        with patch.object(self.ws, 'write', side_effect=PermissionError('SYNTHETIC denied')):
            with self.assertRaises(PermissionError):
                receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        self.assertEqual(ref.read_bytes(), before)
        self.assertEqual(glossary_report(ref, workspace=self.ws)['pending_batches'], 1)
        receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        received = ref.read_bytes()
        with patch.object(self.ws, 'write', side_effect=OSError('SYNTHETIC commit failed')):
            with self.assertRaises(OSError):
                process_glossary_response(ref, req['batch_id'], workspace=self.ws)
        self.assertEqual(ref.read_bytes(), received)
        self.assertIsNone(glossary_report(ref, workspace=self.ws)['stop_reason'])
        process_glossary_response(ref, req['batch_id'], workspace=self.ws)

    def test_binding_raw_job_and_train_changes_are_local_errors(self):
        ref = self.build()
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        source = self.write('inbox.json', self.identify(req))
        raw = receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        saved = raw.read_bytes()
        raw.write_bytes(b'{}')
        with self.assertRaisesRegex(PipelineError, 'Raw binding'):
            process_glossary_response(ref, req['batch_id'], workspace=self.ws)
        self.assertIsNone(self.ws.read(ref, checked=True)['stop_reason'])
        raw.write_bytes(saved)
        value = self.ws.read(ref, checked=True)
        original = ref.read_bytes()
        value['jobs'][req['batch_id']]['request']['rubric'] += 'changed'
        with self.ws.writer(): self.ws.write(ref, value)
        with self.assertRaisesRegex(PipelineError, 'request/job binding'):
            glossary_report(ref, workspace=self.ws)
        ref.write_bytes(original)
        changed = self.settings(min_source_pairs=1)
        with self.assertRaisesRegex(PipelineError, 'Settings'):
            collect_candidates(self.ref, destination=Path('glossary'), settings=changed, workspace=self.ws)
        train = self.ws.read(self.ref, checked=True)
        train['finalized'] = '0' * 64
        with self.ws.writer(): self.ws.write(self.ref, train)
        with self.assertRaises(PipelineError): glossary_report(ref, workspace=self.ws)

    def test_budget_persists_across_resume_and_definition_is_separate(self):
        ref = self.build(max_batches=1)
        with self.assertRaises(PipelineError): prepare_glossary_batch(ref, 'define', workspace=self.ws)
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        with self.assertRaises(PipelineError): prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        self.accept(ref, req, self.identify(req))
        self.assertIsNone(prepare_glossary_batch(ref, 'define', workspace=self.ws))
        report = glossary_report(ref, workspace=self.ws)
        self.assertEqual((report['batches_used'], report['batches_remaining'], report['stop_reason']), (1, 0, 'batch_limit'))
        collect_candidates(self.ref, destination=Path('glossary'), settings=self.settings(max_batches=1), workspace=self.ws)
        with self.assertRaises(PipelineError): prepare_glossary_batch(ref, 'define', workspace=self.ws)
        out = self.ws.read(export_glossary(ref, destination=Path('glossary/partial.json'), workspace=self.ws), checked=True)
        self.assertFalse(out['complete'])

    def test_prompt_only_train_and_model_config_does_not_prove_runtime(self):
        ref = self.build()
        req = prepare_glossary_batch(ref, 'identify', workspace=self.ws)
        self.assertEqual(set(req), {'batch_id', 'stage', 'items', 'rubric'})
        self.assertTrue(all(set(item) == {'candidate_id', 'language', 'term', 'groups'} for item in req['items']))
        payload = canonical(req)
        self.assertNotIn(b'holdout', payload)
        self.assertNotIn(b'private_key', b' '.join(c['term'].encode() for c in req['items']))
        self.assertNotIn(b'train_sha256', payload)
        for effort in ('high', 'light'):
            with self.assertRaises(PipelineError): validate_settings(self.settings(effort=effort))
        self.assertFalse(glossary_report(ref, workspace=self.ws)['runtime_verified'])

    def test_legacy_schema_is_rejected_without_rewriting_checkpoint(self):
        ref = self.build()
        value = self.ws.read(ref, checked=True)
        value['schema_version'] = 2
        with self.ws.writer():
            self.ws.write(ref, value)
        before = ref.read_bytes()
        with self.assertRaisesRegex(PipelineError, 'version/scope'):
            glossary_report(ref, workspace=self.ws)
        self.assertEqual(ref.read_bytes(), before)
        with self.assertRaises(PipelineError):
            validate_settings(self.settings(schema_version=2, max_senses_per_candidate=2))

    def test_one_entry_per_language_term_and_wrong_language_blocked_at_export(self):
        ref = self.build()
        self.identify_all(ref)
        state = self.ws.read(ref, checked=True)
        self.assertEqual(len(state['entries']), 2)
        self.assertEqual(len({e['entry_id'] for e in state['entries']}), 2)
        self.assertTrue(all('sense' not in e for e in state['entries']))
        state['entries'][0]['language'] = 'vi'
        with self.ws.writer(): self.ws.write(ref, state)
        with self.assertRaises(PipelineError):
            export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws)

    def test_request_and_response_byte_limits_no_partial_or_replay_mutation(self):
        ref = self.build(request_byte_limit=10)
        self.assertIsNone(prepare_glossary_batch(ref, 'identify', workspace=self.ws))
        self.assertEqual(glossary_report(ref, workspace=self.ws)['stop_reason'], 'request_byte_limit')
        other = collect_candidates(self.ref, destination=Path('other'), settings=self.settings(response_byte_limit=8), workspace=self.ws)
        req = prepare_glossary_batch(other, 'identify', workspace=self.ws)
        source = self.write('large.json', self.identify(req))
        original = source.read_bytes()
        with self.assertRaises(PipelineError): receive_glossary_response(other, req['batch_id'], source, workspace=self.ws)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(glossary_report(other, workspace=self.ws)['stop_reason'], 'ai_contract')

    def test_no_real_workspace_no_io_and_unfinalized_train_refuses(self):
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('before guard')):
            with self.assertRaises(NotImplementedError):
                collect_candidates(Path('real'), destination=Path('x'), settings={})
        self.boot()
        with self.assertRaises(PipelineError):
            collect_candidates(self.ref, destination=Path('glossary'), settings=self.settings(), workspace=self.ws)
        self.assertFalse(self.ws.path('glossary').exists())
        with self.assertRaises(PipelineError):
            collect_candidates(self.ws.root / 'source.json', destination=Path('../escape'), settings=self.settings(), workspace=self.ws)

    def test_no_it_terms_exports_empty_and_export_is_immutable(self):
        ref = self.build()
        while (req := prepare_glossary_batch(ref, 'identify', workspace=self.ws)) is not None:
            response = self.identify(req)
            for decision in response['decisions']:
                decision['status'] = 'not_it'
            self.accept(ref, req, response)
        self.assertIsNone(prepare_glossary_batch(ref, 'define', workspace=self.ws))
        out = export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws)
        before = out.read_bytes()
        export_glossary(ref, destination=out, workspace=self.ws)
        self.assertEqual(out.read_bytes(), before)
        result = self.ws.read(out, checked=True)
        self.assertTrue(result['complete'])
        self.assertEqual(result['entries'], [])

    def test_short_definition_limits_apply_to_both_languages_without_partial_commit(self):
        ref = self.build()
        self.identify_all(ref)
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        base = self.definitions(req)
        self.assertEqual(self.settings()['definition_char_limit'], 64)
        with self.assertRaises(PipelineError):
            validate_settings(self.settings(definition_char_limit=65))
        for field in ('definition_en', 'definition_vi'):
            for kind, invalid in (('chars', 'x' * 65), ('words', 'a b c d e f g h i'),
                                  ('lines', 'short\nphrase')):
                with self.subTest(field=field, kind=kind):
                    other = Path('short-cases') / (field + '-' + kind) / 'state.json'
                    with self.ws.writer():
                        self.ws.write(other, self.ws.read(ref, checked=True))
                    response = deepcopy(base)
                    response['definitions'][-1][field] = invalid
                    source = self.write('inbox/' + field + '-' + kind + '.json', response)
                    raw = receive_glossary_response(other, req['batch_id'], source, workspace=self.ws)
                    with self.assertRaisesRegex(PipelineError, 'cụm ngắn'):
                        process_glossary_response(other, req['batch_id'], workspace=self.ws)
                    state = self.ws.read(other, checked=True)
                    self.assertTrue(all(e['status'] == 'unprocessed' for e in state['entries']))
                    self.assertEqual(state['stop_reason'], 'ai_contract')
                    self.assertEqual(raw.read_bytes(), source.read_bytes())
        base['definitions'][0]['definition_en'] = 'x' * 64
        base['definitions'][0]['definition_vi'] = 'a b c d e f g h'
        report = self.accept(ref, req, base)
        self.assertEqual(report['entries']['complete'], 2)
        result = self.ws.read(export_glossary(ref, destination=Path('glossary/export.json'), workspace=self.ws), checked=True)
        self.assertEqual(result['entries'][0]['definition_en'], 'x' * 64)
        self.assertEqual(result['entries'][0]['definition_vi'], 'a b c d e f g h')

    def test_definition_batch_invalid_whole_batch_and_pending_not_complete(self):
        ref = self.build()
        self.identify_all(ref)
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        response = self.definitions(req)
        response['definitions'][-1]['definition_vi'] = 7
        source = self.write('bad-definition.json', response)
        receive_glossary_response(ref, req['batch_id'], source, workspace=self.ws)
        with self.assertRaises(PipelineError): process_glossary_response(ref, req['batch_id'], workspace=self.ws)
        report = glossary_report(ref, workspace=self.ws)
        self.assertEqual(report['entries']['complete'], 0)
        self.assertEqual(report['entries']['unprocessed'], 2)
        self.assertEqual(report['stop_reason'], 'ai_contract')

    def test_oversized_terminal_replay_does_not_reopen_or_change_counts(self):
        ref = self.build()
        self.identify_all(ref)
        req = prepare_glossary_batch(ref, 'define', workspace=self.ws)
        self.accept(ref, req, self.definitions(req))
        before = ref.read_bytes()
        large = self.ws.path('large.json')
        large.write_bytes(b' ' * (self.settings()['response_byte_limit'] + 1))
        with self.assertRaises(PipelineError): receive_glossary_response(ref, req['batch_id'], large, workspace=self.ws)
        self.assertEqual(before, ref.read_bytes())

    def test_notebook_helper_uses_pipeline_and_does_not_leave_artifacts(self):
        from .demo_glossary import run_glossary_demo
        result = run_glossary_demo(ROOT)
        self.assertEqual((result['entries_exported'], result['languages']), (2, ['en', 'vi']))
        self.assertTrue(result['complete'])
        self.assertFalse(result['runtime_verified'])
        self.assertEqual(list((ROOT / 'tests/.synthetic_runs').iterdir()), [self.ws.root])

    def test_alphanumeric_tokens_do_not_create_fragments_or_invalid_checkpoint(self):
        from core9.phase01.glossary import _occurs
        self.boot(groups(it_technical=2))
        self.process(self.request(count=2, group='it_technical'), [
            ai_pair(f'SYNTHETIC HTTP2 IPv6 2FA cache {suffix}',
                    f'GIẢ LẬP HTTP2 IPv6 2FA bộ nhớ đệm {suffix}', 'it_technical')
            for suffix in ('alpha', 'beta')])
        finalize_train(self.ref, self.targets, workspace=self.ws)
        settings = load_settings(ROOT)
        self.assertEqual(settings['max_phrase_tokens'], 4)
        ref = collect_candidates(self.ref, destination=Path('glossary'), settings=settings, workspace=self.ws)
        state = self.ws.read(ref, checked=True)
        forms = {c['term'] for c in state['candidates']}
        self.assertTrue({'cache', 'bộ nhớ đệm'} <= forms)
        self.assertFalse({'HTTP', 'IPv', 'FA', 'HTTP2', 'IPv6', '2FA'} & forms)
        accepted = {p['pair_id']: p for p in load_run(self.ws)['accepted']}
        for candidate in state['candidates']:
            self.assertTrue(all(_occurs(candidate['term'], accepted[r][candidate['language']])
                                for r in candidate['source_refs']))
        report = glossary_report(ref, workspace=self.ws)
        self.assertIsNone(report['stop_reason'])
        self.assertGreater(report['candidates']['unprocessed'], 0)
        self.assertIsNotNone(prepare_glossary_batch(ref, 'identify', workspace=self.ws))
