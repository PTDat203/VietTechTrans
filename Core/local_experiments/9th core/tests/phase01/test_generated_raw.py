"""Draft helper: fixture giả độc lập, không đọc raw thật hoặc gọi model."""

from copy import deepcopy
import importlib.util
import contextlib
import io
import json
from unittest.mock import patch

from . import test_glossary_files as file_fixtures
from .test_pipeline import FixtureCase, ROOT
from .demo_dataset import setup_project
from core9.phase01.contracts import GenerationRequest
import core9.phase01.generated_raw as helper
from core9.phase01.storage import canonical


class GeneratedRawTests(FixtureCase):
    interrupted_temp = file_fixtures.GlossaryFileTests.interrupted_temp

    def setUp(self):
        super().setUp()
        self.f = setup_project(self.ws, ROOT)
        self.f.actions()
        self.project = self.f.project
        self.area = self.project / helper.AREA

    def target(self, number=1, group='general', requested=50):
        return GenerationRequest(helper.PREFIXES[group] + f'{number:04d}', group, requested)

    def payload(self, target, count=49, prefix='NEW'):
        return {'batch_id': target.batch_id, 'pairs': [dict(en=f'SYNTHETIC {prefix} EN {i}',
                vi=f'GIẢ LẬP {prefix} VI {i}', group=target.group) for i in range(count)]}

    def save(self, target, payload):
        raw = payload if isinstance(payload, bytes) else canonical(payload)
        return helper.save_generated_raw(self.project, target, raw, execute=True)

    def destination(self, target):
        return self.area / target.group / (target.batch_id + '.json')

    def test_valid_49_and_same_payload_reuse_preserves_original_bytes(self):
        target = self.target();value = self.payload(target)
        raw = json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8') + b'\n'
        report = self.save(target, raw)
        self.assertEqual((report['received_pairs'], report['saved_pairs']), (49, 49))
        self.assertEqual(self.destination(target).read_bytes(), raw)
        self.assertEqual(self.save(target, value)['status'], 'reused')
        self.assertEqual(self.destination(target).read_bytes(), raw)
        self.assertFalse((self.area / 'intake.json').exists())
        self.assertFalse((self.project / 'jobs').exists())

    def test_duplicates_with_other_file_are_kept_without_reading_other_payload(self):
        old = self.target(14);previous = self.payload(old, 50, 'STORED')
        self.save(old, previous)
        before = self.destination(old).read_bytes()
        target = self.target(45);draft = self.payload(target)
        draft['pairs'][2] = deepcopy(previous['pairs'][36])
        draft['pairs'][3]['en'] = 'SYNTHETIC e\u0301 `C:\\path`'
        draft['pairs'][3]['vi'] = 'GIẢ LẬP e\u0301'
        original_read = type(self.destination(old)).read_bytes
        original_open = type(self.destination(old)).open
        def reading(path):
            if path == self.destination(old): raise AssertionError('Do not read another raw payload')
            return original_read(path)
        def opening(path, *args, **kwargs):
            if path == self.destination(old): raise AssertionError('Do not open another raw payload')
            return original_open(path, *args, **kwargs)
        with patch.object(type(self.destination(old)), 'read_bytes', new=reading), \
             patch.object(type(self.destination(old)), 'open', new=opening):
            report = self.save(target, draft)
        self.assertEqual((report['received_pairs'], report['saved_pairs']), (49, 49))
        self.assertEqual(json.loads(self.destination(target).read_bytes()), draft)
        self.assertEqual(self.destination(old).read_bytes(), before)

    def test_internal_and_cross_group_duplicate_pairs_are_preserved(self):
        old = self.target(1, 'it_technical');previous = self.payload(old, 1, 'EXISTING')
        self.save(old, previous)
        target = self.target(2);draft = self.payload(target, 1)
        duplicate = {**previous['pairs'][0], 'group': 'general'}
        draft['pairs'] = [duplicate, deepcopy(duplicate), draft['pairs'][0]]
        report = self.save(target, draft)
        self.assertEqual(report['saved_pairs'], 3)
        self.assertEqual(json.loads(self.destination(target).read_bytes())['pairs'], draft['pairs'])

    def test_schema_group_id_count_and_utf8_errors_drop_whole_draft(self):
        target = self.target();base = self.payload(target, 1)
        values = []
        for kind, code in [('outer','SCHEMA_OUTER'),('pair','SCHEMA_PAIR'),('type','PAIR_TYPE'),
                           ('group','GROUP_MISMATCH'),('id','BATCH_ID_MISMATCH'),('zero','COUNT_OUT_OF_RANGE'),
                           ('over','COUNT_OUT_OF_RANGE'),('list','PAIRS_TYPE')]:
            value = deepcopy(base)
            if kind=='outer': value['metadata']=True
            if kind=='pair': value['pairs'][0]['extra']=True
            if kind=='type': value['pairs'][0]['en']=1
            if kind=='group': value['pairs'][0]['group']='it_technical'
            if kind=='id': value['batch_id']='other'
            if kind=='zero': value['pairs']=[]
            if kind=='over': value['pairs']*=51
            if kind=='list': value['pairs']=None
            values.append((canonical(value), code))
        values.extend([(b'\xff','UTF8_INVALID'),(b'{"batch_id":"a","batch_id":"b","pairs":[]}', 'JSON_INVALID')])
        for raw, code in values:
            with self.subTest(code=code), self.assertRaises(helper.DraftError) as error:
                self.save(target, raw)
            self.assertEqual(error.exception.code, code)
            self.assertFalse(self.destination(target).exists())
        for bad in (self.target(0), GenerationRequest('../escape','general',50), self.target(requested=51)):
            with self.assertRaises(helper.DraftError): self.save(bad, base)

    def test_existing_file_id_conflict_stops_without_overwrite(self):
        one = self.target();old = self.payload(one,1,'OLD');self.save(one,old)
        before = self.destination(one).read_bytes()
        changed = self.payload(one,1,'CHANGED')
        with self.assertRaises(helper.DraftError) as error:self.save(one,changed)
        self.assertEqual(error.exception.code,'TARGET_EXISTS_DIFFERENT')
        self.assertEqual(self.destination(one).read_bytes(),before)

    def test_partial_write_flush_fsync_is_io_error_and_same_draft_can_recover(self):
        for number,phase in enumerate(('write','flush','fsync'),1):
            target=self.target(number);value=self.payload(target,1,phase)
            parent=self.area/target.group
            with self.interrupted_temp(parent,phase),self.assertRaises(helper.DraftError) as error:
                self.save(target,value)
            self.assertEqual(error.exception.code,'IO_ERROR')
            self.assertFalse(self.destination(target).exists())
            self.assertEqual(list(parent.glob('*.tmp')),[])
            self.assertEqual(self.save(target,value)['status'],'saved')

    def test_cap_guard_closed_actions_and_scan_only_owned_prefixes(self):
        target=self.target();self.save(target,self.payload(target,1))
        irrelevant=self.area/'general/raw-general-003.json';irrelevant.write_bytes(b'NOT A TASK FILE')
        with patch.object(helper,'MAX_FILES',1),self.assertRaises(helper.DraftError) as error:
            self.save(self.target(2),self.payload(self.target(2),1,'NEXT'))
        self.assertEqual(error.exception.code,'FILE_LIMIT')
        with self.assertRaises(helper.DraftError) as error:self.save(self.target(2),b' '*(helper.MAX_BYTES+1))
        self.assertEqual(error.exception.code,'BYTE_LIMIT')
        self.f.actions(processing=True)
        with self.assertRaises(helper.DraftError):self.save(self.target(2),self.payload(self.target(2),1))
        self.f.actions()
        with patch('core9.phase01.processing.clean_pairs',side_effect=AssertionError('No cleaner')), \
             patch('core9.phase01.text_checks.normalize_text',side_effect=AssertionError('No normalization')):
            result=self.save(self.target(2),self.payload(self.target(2),1,'NEXT'))
        self.assertEqual(result['status'],'saved')
        self.assertEqual(irrelevant.read_bytes(),b'NOT A TASK FILE')

    def test_cli_stdin_and_execute_false_does_not_consume_input(self):
        spec=importlib.util.spec_from_file_location('core9_save_draft_script',ROOT/'scripts/phase01/raw.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        target=self.target();args=['--project-root',str(self.project),'--batch-id',target.batch_id,
                                  '--group',target.group,'--requested-pairs','50']
        out=io.StringIO();stdin=io.BytesIO(canonical(self.payload(target)))
        with contextlib.redirect_stdout(out):self.assertEqual(module.main(args,stdin=stdin),2)
        self.assertEqual(stdin.tell(),0)
        self.assertEqual(json.loads(out.getvalue())['error_code'],'EXECUTE_REQUIRED')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(module.main([*args,'--execute'],stdin=stdin),0)
        self.assertEqual(json.loads(out.getvalue())['saved_pairs'],49)
        self.assertFalse((self.area/'intake.json').exists())

    def test_shared_writer_is_not_stolen_or_removed(self):
        self.area.mkdir(parents=True,exist_ok=True)
        lock=self.area/'.writer';lock.write_text('OTHER WRITER',encoding='utf-8')
        target=self.target()
        with self.assertRaises(helper.DraftError) as error:self.save(target,self.payload(target,1))
        self.assertEqual(error.exception.code,'IO_ERROR')
        self.assertEqual(lock.read_text(encoding='utf-8'),'OTHER WRITER')
        self.assertFalse(self.destination(target).exists())

    def test_pack_51_into50_plus1_preserves_unicode_quotes_backslash_and_duplicates(self):
        target=self.target();value=self.payload(target,51)
        value['pairs'][1]['en']='SYNTHETIC "quote" \'single\' é e\u0301 C:\\temp\\file\nline'
        value['pairs'][1]['vi']='GIẢ LẬP nháy " và \' và \\ không sửa'
        value['pairs'][50]=deepcopy(value['pairs'][0])
        with self.assertRaises(helper.DraftError) as error:self.save(target,value)
        self.assertEqual(error.exception.code,'COUNT_OUT_OF_RANGE')
        self.assertFalse(self.destination(target).exists())
        raw=json.dumps(value['pairs'],ensure_ascii=False).encode('utf-8')
        result=helper.save_generated_pairs(self.project,target,raw,remaining_pairs=51,execute=True)
        self.assertEqual([f['saved_pairs'] for f in result['files']],[50,1])
        self.assertEqual((result['saved_pairs'],result['new_pairs']),(51,51))
        combined=[];original={}
        for number in (1,2):
            path=self.destination(self.target(number));original[number]=path.read_bytes()
            data=json.loads(original[number]);self.assertEqual(set(data),{'batch_id','pairs'})
            combined.extend(data['pairs'])
        self.assertEqual(combined,value['pairs'])
        result=helper.save_generated_pairs(self.project,target,raw,remaining_pairs=51,execute=True)
        self.assertEqual((result['status'],result['new_pairs']),('reused',0))
        self.assertEqual([f['status'] for f in result['files']],['reused','reused'])
        self.assertEqual({n:self.destination(self.target(n)).read_bytes() for n in (1,2)},original)

    def test_pack_checks_last_pair_remaining_and_id_overflow_before_any_publish(self):
        target=self.target();pairs=self.payload(target,51)['pairs']
        bad=deepcopy(pairs);bad[50]['group']='it_technical'
        with self.assertRaises(helper.DraftError) as error:
            helper.save_generated_pairs(self.project,target,canonical(bad),remaining_pairs=51,execute=True)
        self.assertEqual((error.exception.code,error.exception.details['input_index']),('GROUP_MISMATCH',50))
        self.assertFalse(self.destination(target).exists())
        for first,remaining,code in ((target,50,'REMAINING_LIMIT'),(self.target(9999),51,'BATCH_ID_OVERFLOW')):
            with self.assertRaises(helper.DraftError) as error:
                helper.save_generated_pairs(self.project,first,canonical(pairs),remaining_pairs=remaining,execute=True)
            self.assertEqual(error.exception.code,code)
            self.assertFalse(self.destination(first).exists())

    def test_pack_preflights_later_target_conflict_and_total_file_cap(self):
        existing=self.target(2);self.save(existing,self.payload(existing,1,'PREVIOUS'))
        before=self.destination(existing).read_bytes();target=self.target()
        pairs=self.payload(target,51)['pairs']
        with self.assertRaises(helper.DraftError) as error:
            helper.save_generated_pairs(self.project,target,canonical(pairs),remaining_pairs=51,execute=True)
        self.assertEqual(error.exception.code,'TARGET_EXISTS_DIFFERENT')
        self.assertFalse(self.destination(target).exists())
        self.assertEqual(self.destination(existing).read_bytes(),before)
        with patch.object(helper,'MAX_FILES',2),self.assertRaises(helper.DraftError) as error:
            helper.save_generated_pairs(self.project,self.target(3),canonical(pairs),remaining_pairs=51,execute=True)
        self.assertEqual(error.exception.code,'FILE_LIMIT')
        self.assertFalse(self.destination(self.target(3)).exists())

    def test_pack_partial_local_io_reports_published_and_recall_reuses_without_double_count(self):
        target=self.target();raw=canonical(self.payload(target,51)['pairs'])
        publish=helper.immutable_bytes
        def writing(path,data):
            if path==self.destination(self.target(2)):
                with self.interrupted_temp(path.parent,'write'):return publish(path,data)
            return publish(path,data)
        with patch.object(helper,'immutable_bytes',side_effect=writing),self.assertRaises(helper.DraftError) as error:
            helper.save_generated_pairs(self.project,target,raw,remaining_pairs=51,execute=True)
        report=error.exception.report()
        self.assertEqual(report['error_code'],'IO_ERROR')
        self.assertEqual([f['status'] for f in report['files']],['saved','io_unconfirmed'])
        self.assertEqual(report['confirmed_new_pairs'],50)
        self.assertIsNone(report['files'][1]['saved_pairs'])
        first=self.destination(target).read_bytes()
        self.assertFalse(self.destination(self.target(2)).exists())
        result=helper.save_generated_pairs(self.project,target,raw,remaining_pairs=51,execute=True)
        self.assertEqual((result['saved_pairs'],result['new_pairs']),(51,1))
        self.assertEqual([f['status'] for f in result['files']],['reused','saved'])
        self.assertEqual(self.destination(target).read_bytes(),first)

    def test_cli_pack_mode_requires_array_and_explicit_remaining(self):
        spec=importlib.util.spec_from_file_location('core9_pack_draft_script',ROOT/'scripts/phase01/raw.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        target=self.target();args=['--project-root',str(self.project),'--batch-id',target.batch_id,
            '--group',target.group,'--requested-pairs','50','--execute','--pack-pairs']
        stdin=io.BytesIO(canonical(self.payload(target,51)['pairs']));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(module.main(args,stdin=stdin),2)
        self.assertEqual(stdin.tell(),0)
        self.assertEqual(json.loads(out.getvalue())['error_code'],'REMAINING_REQUIRED')
        bad=io.BytesIO(canonical(self.payload(target,51)));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(module.main([*args,'--remaining-pairs','51'],stdin=bad),2)
        self.assertEqual(json.loads(out.getvalue())['error_code'],'SCHEMA_ARRAY')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(module.main([*args,'--remaining-pairs','51'],stdin=stdin),0)
        self.assertEqual(json.loads(out.getvalue())['new_pairs'],51)

    def test_cli_nonfinite_array_is_structured_error_before_publish(self):
        spec=importlib.util.spec_from_file_location('core9_nonfinite_draft_script',ROOT/'scripts/phase01/raw.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        target=self.target();args=['--project-root',str(self.project),'--batch-id',target.batch_id,
            '--group',target.group,'--requested-pairs','50','--execute','--pack-pairs','--remaining-pairs','1']
        for number in (float('nan'),float('inf'),float('-inf')):
            raw=json.dumps([dict(en=number,vi='SYNTHETIC fixture',group='general')]).encode('utf-8')
            out=io.StringIO()
            with contextlib.redirect_stdout(out):self.assertEqual(module.main(args,stdin=io.BytesIO(raw)),2)
            self.assertEqual(json.loads(out.getvalue())['error_code'],'JSON_INVALID')
            self.assertFalse(self.destination(target).exists())
