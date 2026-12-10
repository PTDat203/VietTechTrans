"""Paths, immutable publication and one writer for official Phase3 runs."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import re
import uuid

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import (PipelineError, atomic_document, canonical, checked_document, digest,
                                   exclusive_writer, immutable_bytes, unique_object)


def need(condition, message):
    if not condition:
        raise PipelineError(message)


def safe_path(root, ref):
    need(isinstance(ref, str) and ref and '\\' not in ref and ':' not in ref
         and not ref.startswith('/') and all(p not in ('', '.', '..') for p in ref.split('/')), 'Ref không canonical')
    return _safe_path(Path(root), ref, prefix=ref.split('/')[0])


def file_hash(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def json_file(path, *, checked=True):
    value = json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique_object)
    return checked_document(value) if checked else value


def publish(path, payload):
    return immutable_bytes(Path(path), canonical({**payload, 'content_sha256': digest(payload)}))


class Phase3Workspace:
    def __init__(self, root, run_id):
        need(isinstance(run_id, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', run_id), 'Run ID không hợp lệ')
        self.project_root = Path(root).absolute()
        self.run_id = run_id
        self.root = safe_path(self.project_root, 'jobs/phase03/' + run_id)
        fixture_base = Path(__file__).resolve().parents[3] / 'tests/.synthetic_runs'
        self.synthetic = self.project_root.resolve().is_relative_to(fixture_base.resolve())

    def path(self, ref):
        return safe_path(self.project_root, 'jobs/phase03/' + self.run_id + '/' + ref)

    def pin(self, ref):
        return {'ref': ref, 'sha256': file_hash(self.path(ref))}

    def pinned(self, record):
        need(set(record) == {'ref', 'sha256'}, 'Sai pin Phase3')
        path = self.path(record['ref'])
        need(file_hash(path) == record['sha256'], 'Artifact Phase3 đổi hash: ' + record['ref'])
        return json_file(path)

    @contextmanager
    def writer(self, stage):
        self.root.mkdir(parents=True, exist_ok=True)
        with exclusive_writer(self.path('.writer')):
            atomic_document(self.path('status.json'), {'stage': stage, 'status': 'running'})
            try:
                yield
            except BaseException as error:
                from .checkpoint import StagePaused
                if isinstance(error,StagePaused):
                    atomic_document(self.path('status.json'),{'stage':stage,'status':'paused','checkpoint':error.receipt})
                    raise
                state = 'interrupted' if isinstance(error, KeyboardInterrupt) else 'failed'
                atomic_document(self.path('status.json'), {'stage': stage, 'status': state,
                                                          'error': type(error).__name__, 'message': str(error)})
                raise
            else:
                atomic_document(self.path('status.json'), {'stage': stage, 'status': 'completed'})

    @contextmanager
    def folder(self, ref):
        target = self.path(ref)
        need(not target.exists(), 'Đích đã tồn tại, không ghi đè: ' + ref)
        target.parent.mkdir(parents=True, exist_ok=True)
        tag=ref.replace('/','-')
        name=('.pending-'+tag+'-' if len(tag)<=16 else '.pending-')+uuid.uuid4().hex
        pending = self.path(name)
        pending.mkdir()
        yield pending
        need(not target.exists(), 'Đích xuất hiện khi đang ghi')
        os.rename(pending, target)

