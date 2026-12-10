"""Kiểm đường dẫn sau tách phase, chỉ chạy notebook synthetic."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path

from .test_pipeline import FixtureCase, ROOT


class PhaseLayoutTests(FixtureCase):
    def test_entrypoints_find_project_root_outside_project_cwd(self):
        previous = Path.cwd()
        try:
            os.chdir(self.ws.root)
            for ref in ('scripts/phase01/dataset.py', 'scripts/phase01/raw.py',
                        'scripts/phase01/sources/collect_gnome_po.py'):
                with self.subTest(ref=ref):
                    spec = importlib.util.spec_from_file_location('layout_fixture_entrypoint', ROOT / ref)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    self.assertEqual(module.ROOT, ROOT)
        finally:
            os.chdir(previous)

    def test_notebook_finds_root_when_opened_in_its_phase_folder(self):
        path = ROOT / 'notebooks/phase01/lam_sach.ipynb'
        notebook = json.loads(path.read_text(encoding='utf-8'))
        source = ''.join(next(c for c in notebook['cells'] if c['cell_type'] == 'code')['source'])
        previous = Path.cwd()
        namespace = {}
        try:
            os.chdir(path.parent)
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(source, 'phase01-notebook-folder', 'exec'), namespace)
        finally:
            os.chdir(previous)
        self.assertEqual(namespace['ROOT'], ROOT)
        self.assertTrue(namespace['ket_qua']['synthetic'])
        self.assertEqual(len(namespace['ket_qua']['steps']), 10)
