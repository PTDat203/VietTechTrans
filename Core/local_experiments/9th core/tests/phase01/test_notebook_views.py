"""Notebook mặc định chỉ đọc, kiểm bằng project giả; không dùng corpus thật."""

import ast
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from . import test_official_files as fixtures
from . import test_glossary_reader as glossary_fixtures
from .test_pipeline import ROOT
from core9.phase01 import notebook_views as views
from core9.phase01 import official_files, processing, holdout, glossary_batches, glossary_package, raw_manifest, storage
from core9.phase01.storage import atomic_document, checked_document, digest, PipelineError


BOOKS = ['01_khoa_validation_test.ipynb', '02_tiep_nhan_raw.ipynb', '03_lam_sach_va_audit.ipynb',
         '04_chot_train.ipynb', '05_xuat_va_kiem_split.ipynb', '06_glossary.ipynb']


class NotebookViewTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.OfficialFileTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        b = self.base
        self.project = b.project
        same = ('SYNTHETIC shared cache', 'GIẢ LẬP bộ nhớ đệm')
        specs = [b.save('view-general', pairs=[same, same, ('SYNTHETIC other', 'GIẢ LẬP khác')]),
                 b.save('view-com', 'it_communication', [same, ('SYNTHETIC request', 'GIẢ LẬP yêu cầu')]),
                 b.save('view-tech', 'it_technical', [('SYNTHETIC e\u0301', 'GIẢ LẬP e\u0301'),
                                                   ('SYNTHETIC code `a_b`', 'GIẢ LẬP mã `a_b`')])]
        b.process(*specs)
        b.fixture.actions()
        raw_manifest.package_raw(self.project, [s['raw_ref'] for s in specs], views.RAW_MANIFEST,
            name='SYNTHETIC view input', received_from=b.source, execute=True)
        state = b.state()
        atomic_document(b.run/'export-preflight.json', {'state_payload_sha256':digest(state),
            **{k+'_sha256':digest(state[k]) for k in ('accepted','batches','order','scope')}})
        b.fixture.actions(processing=True, export=True)
        final = official_files.finalize_official(self.project, execute=True)
        official_files.export_official(self.project, execute=True)
        held = b.fixture.membership
        atomic_document(b.fixture.lock.with_name('eligibility.json'),
            {k:held[k] for k in ('quotas','seed','source_checkpoint_sha256')})
        cfg = self.project/'configs/phase01/glossary-batches.json'
        cfg.write_bytes((ROOT/'configs/phase01/glossary-batches.json').read_bytes())
        b.fixture.actions(glossary=True)
        glossary_batches.prepare_clean_batches(self.project, train_ref=final['train_ref'],
            train_sha256=final['train_sha256'], session_ref=views.GLOSSARY_SESSION, execute=True)
        b.fixture.actions()
        # Bootstrap phải chọn project giả, không rơi về ancestor ROOT thật.
        (self.project/'src/core9').mkdir(parents=True)

    def deny_writes(self):
        stack = ExitStack()
        for module, names in [(storage, ['atomic_document','immutable_bytes','exclusive_writer']),
            (official_files, ['_context','_ready','process_official','finalize_official','export_official']),
            (processing, ['clean_pairs','process_batch']), (holdout, ['choose_holdout','lock_holdout']),
            (glossary_batches, ['prepare_clean_batches']), (glossary_package, ['update_glossary_package']),
            (raw_manifest, ['package_raw'])]:
            for name in names:
                stack.enter_context(patch.object(module,name,side_effect=AssertionError('Không gọi writer/pipeline: '+name)))
        original = Path.open
        def opening(path, mode='r', *args, **kwargs):
            if any(c in mode for c in 'wax+'):
                raise AssertionError('Không ghi file trong viewer')
            return original(path,mode,*args,**kwargs)
        stack.enter_context(patch.object(Path,'open',new=opening))
        return stack

    def test_stable_notebooks_run_on_fixture_without_writer_or_pipeline(self):
        before = {p:p.read_bytes() for p in self.project.rglob('*') if p.is_file()}
        old_cwd = Path.cwd()
        try:
            os.chdir(self.project)
            with self.deny_writes(), patch('IPython.display.display'), redirect_stdout(io.StringIO()):
                for filename in BOOKS[:-1]:
                    nb = json.loads((ROOT/'notebooks/phase01'/filename).read_text(encoding='utf-8'))
                    namespace = {}
                    for cell in nb['cells']:
                        if cell['cell_type']=='code':
                            exec(compile(cell['source'] if isinstance(cell['source'],str) else ''.join(cell['source']),filename,'exec'),namespace)
                    self.assertEqual(namespace['ROOT'],self.project)
                    self.assertFalse(any(ok is False for _,ok,_ in namespace['du_lieu']['checks']))
        finally:
            os.chdir(old_cwd)
        self.assertEqual(before,{p:p.read_bytes() for p in self.project.rglob('*') if p.is_file()})

    def test_audit_uses_zero_based_ordinals_and_real_duplicate_locations(self):
        with self.deny_writes():
            view = views.kiem_audit(self.project)
        self.assertEqual(view['clean_total'],5)
        self.assertEqual(view['normalization_changes'],1)
        self.assertEqual(len(view['duplicates']),2)
        self.assertEqual(view['duplicates'][0][2],0)
        self.assertEqual(view['duplicates'][0][4],1)

    def test_live_writer_guard_precedes_checkpoint_read(self):
        lock = self.base.run/'.writer'
        lock.write_text('SYNTHETIC live writer',encoding='ascii')
        state_path = self.base.state_path
        original = views._read_json
        def reading(path):
            if path==state_path or path==state_path.with_name('report.json'):
                raise AssertionError('Không đọc checkpoint live')
            return original(path)
        with patch.object(views,'_read_json',side_effect=reading), self.assertRaisesRegex(PipelineError,'Writer đang chạy'):
            views.kiem_audit(self.project)

    def test_accepted_ordinal_outside_raw_cannot_be_silently_skipped(self):
        state=self.base.state()
        state['finalized']=None
        row=state['accepted'][0]
        row['source']['ordinal']=999
        row['pair_id']='train-'+row['source']['source_ref']+'-999'
        atomic_document(self.base.state_path,state)
        with self.assertRaisesRegex(PipelineError,'không ghép được'):
            views.kiem_audit(self.project)

    def test_missing_hash_or_audit_errors_do_not_fall_back_to_sample_counts(self):
        template=next((self.project/views.GLOSSARY_SESSION/'templates').glob('*.json'))
        original=template.read_bytes()
        template.write_bytes(original+b'\n')
        with self.assertRaises(PipelineError):views.kiem_batch_glossary(self.project)
        template.write_bytes(original)
        manifest = self.project/views.RAW_MANIFEST
        manifest.unlink()
        with self.assertRaises(FileNotFoundError):views.kiem_raw(self.project)
        state = self.base.state()
        state['batches']['view-general']['audit']['after']['kept'] += 1
        atomic_document(self.base.state_path,state)
        with self.assertRaises(PipelineError):views.kiem_train_da_chot(self.project)

    def test_glossary_pending_inbox_and_package_are_not_opened_or_counted_valid(self):
        session=self.project/views.GLOSSARY_SESSION
        inbox=session/'inbox';inbox.mkdir()
        (inbox/'glossary-v000001.json').write_bytes(b'PARTIAL SYNTHETIC JSON')
        (session/'package.json').write_bytes(b'UNVALIDATED SYNTHETIC PACKAGE')
        (session/'.writer').write_text('SYNTHETIC external writer',encoding='ascii')
        original=Path.open
        def reading(path,*args,**kwargs):
            if path.parent==inbox or path==session/'package.json':
                raise AssertionError('Không mở output mutable')
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',new=reading):view=views.kiem_batch_glossary(self.project)
        self.assertIsNone(view['checks'][-1][1])
        self.assertIn(('Package','Có file; chờ kiểm nội dung','—'),view['output_status'])

    def test_notebook_sources_have_no_executable_write_actions(self):
        forbidden={'process_official','finalize_official','export_official','choose_holdout','clean_pairs',
                   'prepare_clean_batches','update_glossary_package','write_text','write_bytes','mkdir','unlink'}
        for filename in BOOKS:
            nb=json.loads((ROOT/'notebooks/phase01'/filename).read_text(encoding='utf-8'))
            for cell in nb['cells']:
                if cell['cell_type']=='code':
                    tree=ast.parse(''.join(cell['source']))
                    names={n.func.id if isinstance(n.func,ast.Name) else n.func.attr if isinstance(n.func,ast.Attribute) else ''
                           for n in ast.walk(tree) if isinstance(n,ast.Call)}
                    self.assertFalse(names&forbidden,(filename,names&forbidden))


class NotebookGlossaryCurrentTests(unittest.TestCase):
    def setUp(self):
        self.g=glossary_fixtures.GlossaryReaderTests()
        self.g.session_override=views.GLOSSARY_SESSION
        self.g.setUp();self.addCleanup(self.g.doCleanups)
        self.project=self.g.root
        path=self.project/'configs/phase01/project.toml'
        path.write_text(path.read_text(encoding='utf-8').replace('glossary = true','glossary = false'),encoding='utf-8')
        (self.project/'src/core9').mkdir(parents=True)

    def test_notebook06_current_source_runs_readonly_on_real_fixture_reader(self):
        before={p:p.read_bytes() for p in self.project.rglob('*') if p.is_file()}
        old_cwd=Path.cwd()
        try:
            os.chdir(self.project)
            with NotebookViewTests().deny_writes(),patch('IPython.display.display'),redirect_stdout(io.StringIO()):
                nb=json.loads((ROOT/'notebooks/phase01/06_glossary.ipynb').read_bytes());ns={}
                for cell in nb['cells']:
                    if cell['cell_type']=='code':exec(''.join(cell['source']),ns)
        finally:os.chdir(old_cwd)
        self.assertEqual(ns['ROOT'],self.project)
        self.assertEqual((ns['glossary']['version'],ns['glossary']['batch_count'],ns['glossary']['entries']),(2,4,4))
        self.assertEqual(len(ns['glossary']['removed']),4)
        self.assertFalse(any(ok is False for _,ok,_ in ns['glossary']['checks']))
        self.assertEqual(before,{p:p.read_bytes() for p in before})
        self.assertFalse((self.g.output/'updates').exists())

    def test_current_view_missing_binding_or_live_writer_never_reports_sample_counts(self):
        path=self.g.binding_path;raw=path.read_bytes();path.unlink()
        with self.assertRaises(FileNotFoundError):views.kiem_glossary_hien_hanh(self.project)
        path.write_bytes(raw)
        (self.g.output/'.writer').write_text('SYNTHETIC live',encoding='ascii')
        with patch.object(Path,'open',side_effect=AssertionError('No source I/O')):
            with self.assertRaises(PipelineError):views.kiem_glossary_hien_hanh(self.project)
