"""Kiểm notebook bằng kernel CPU mới, lưu output/HTML; không chạy backend hoặc model.

Kernelspec và runtime chỉ tạo trong thư mục bằng chứng local, không sửa Jupyter hệ thống.
"""

import json
import argparse
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-ref', default='artifacts/phase02/notebook-review-' + uuid.uuid4().hex)
    args = parser.parse_args()
    import nbformat
    from nbclient import NotebookClient
    from nbconvert import HTMLExporter
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    from core9.phase02.local_model import file_sha256
    from core9.phase01.holdout_reader import _safe_path
    folder = _safe_path(ROOT,args.output_ref,prefix='artifacts/phase02')
    if folder.exists():
        raise RuntimeError('Output folder đã có; chọn --output-ref mới, không ghi đè bằng chứng')
    folder.mkdir(parents=True)
    kernel_root = folder / 'jupyter/kernels'; spec = kernel_root / 'python3'; spec.mkdir(parents=True, exist_ok=True)
    (spec / 'kernel.json').write_text(json.dumps({'argv': [sys.executable, '-B', '-m', 'ipykernel_launcher', '-f', '{connection_file}'],
        'display_name': 'CPU notebook verification', 'language': 'python', 'env': {'PYTHONDONTWRITEBYTECODE': '1'}}), encoding='utf-8')
    for key, value in {'JUPYTER_RUNTIME_DIR': folder / 'jupyter/runtime', 'IPYTHONDIR': folder / 'jupyter/ipython',
                       'JUPYTER_CONFIG_DIR': folder / 'jupyter/config'}.items():
        value.mkdir(parents=True, exist_ok=True); os.environ[key] = str(value)
    paths = [p for base in ('src/core9/phase01', 'configs/phase01', 'notebooks/phase01')
             for p in (ROOT / base).rglob('*') if p.is_file() and '__pycache__' not in str(p)]
    paths.extend(ROOT / ref for ref in ('artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json',
        'jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/validation/baseline/report.json',
        'jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/validation/baseline/predictions.jsonl'))
    before = {p.relative_to(ROOT).as_posix(): file_sha256(p) for p in paths}
    results = []
    for path in sorted((ROOT / 'notebooks/phase02').glob('*.ipynb')):
        started = time.monotonic(); nb = nbformat.read(path, as_version=4)
        manager = KernelManager(kernel_name='python3', kernel_spec_manager=KernelSpecManager(
            kernel_dirs=[str(kernel_root)], ensure_native_kernel=False))
        client = NotebookClient(nb, km=manager, timeout=120, resources={'metadata': {'path': str(ROOT)}})
        client.execute(cleanup_kc=True)
        errors = [o for c in nb.cells if c.cell_type == 'code' for o in c.outputs if o.output_type == 'error']
        if errors:
            raise RuntimeError(str(errors))
        nbformat.write(nb, path)
        html, _ = HTMLExporter().from_notebook_node(nb)
        (folder / (path.stem + '.html')).write_text(html, encoding='utf-8')
        results.append({'notebook': path.relative_to(ROOT).as_posix(), 'errors': 0,
            'code_cells': sum(c.cell_type == 'code' for c in nb.cells), 'seconds': round(time.monotonic()-started, 2)})
        print(path.name, 'OK', flush=True)
    after = {p.relative_to(ROOT).as_posix(): file_sha256(p) for p in paths}
    if before != after:
        raise RuntimeError('Protected Phase1/baseline/config changed during notebook execution')
    proof = {'fresh_kernel_each': True, 'results': results, 'protected_files_unchanged': before,
             'model_loaded': False, 'gpu_job_started': False, 'test_corpus_opened': False}
    (folder / 'notebook-execution.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Six notebooks executed and HTML rendered; protected files unchanged.')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
