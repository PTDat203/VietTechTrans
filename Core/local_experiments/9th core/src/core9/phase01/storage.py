"""Primitive JSON atomic/một writer; SyntheticWorkspace vẫn chỉ dành cho fixture."""

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import stat
import threading
import uuid


class PipelineError(ValueError):
    """Stop the current operation without repairing or repinning local state."""


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def exact_shape(value, fields, label):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise PipelineError(f"{label}: unexpected shape")


def integer(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise PipelineError(f"{label}: expected integer >= {minimum}")
    return value


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise PipelineError(f"{label}: expected nonblank text")
    return value


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def checked_document(value):
    if not isinstance(value, dict) or "content_sha256" not in value:
        raise PipelineError("Missing local content binding")
    payload = dict(value)
    expected = payload.pop("content_sha256")
    if expected != digest(payload):
        raise PipelineError("Local content binding mismatch; no repin")
    return payload


@contextmanager
def exclusive_writer(lock: Path):
    """Một lock cụ thể do caller đã kiểm đường dẫn; không tự phục hồi stale lock."""
    token = uuid.uuid4().hex
    with lock.open("x", encoding="ascii") as handle:
        handle.write(token)
    try:
        yield
    finally:
        if lock.read_text(encoding="ascii") != token:
            raise PipelineError("Writer ownership changed; no lock cleanup")
        lock.unlink()


def check_existing_document(path: Path, payload):
    if path.exists():
        current = checked_document(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object))
        if canonical(current) != canonical(payload):
            raise PipelineError("Immutable output already exists with different content")


def atomic_document(path: Path, payload, *, immutable=False):
    """Atomic một file; caller chịu trách nhiệm giới hạn path và giữ writer."""
    if immutable and path.exists():
        check_existing_document(path, payload)
        return path
    value = deepcopy(payload)
    value["content_sha256"] = digest(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write(canonical(value))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


def immutable_bytes(path: Path, raw: bytes):
    """Ghi temp đầy đủ rồi công bố atomic không ghi đè; caller giữ path/writer.

    Hard link cùng thư mục công bố nguyên file hoặc báo lỗi, không thay đích đã
    có. Filesystem không hỗ trợ thao tác này phải dừng I/O, không fallback.
    """
    if path.exists():
        if path.read_bytes() != raw:
            raise PipelineError("Immutable bytes khác nội dung đã có; không ghi đè")
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("xb") as handle:
            if handle.write(raw) != len(raw):
                raise OSError("Incomplete temporary write")
            handle.flush()
            os.fsync(handle.fileno())
        if temporary.read_bytes() != raw:
            raise OSError("Temporary bytes readback không khớp")
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != raw:
                raise PipelineError("Immutable destination đã xuất hiện khác bytes")
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


class SyntheticWorkspace:
    """I/O is confined to tests/.synthetic_runs/<run>; config actions stay closed."""

    def __init__(self, root: Path):
        base = Path(__file__).resolve().parents[3] / "tests" / ".synthetic_runs"
        self.root = Path(root).absolute()
        self._writer_thread = None
        if self.root == base or not self.root.is_relative_to(base):
            raise PipelineError("Only an isolated synthetic run below tests/.synthetic_runs is allowed")
        self.path(self.root)
        if not self.root.is_dir():
            raise PipelineError("Synthetic run directory must already exist")

    def path(self, path: Path) -> Path:
        path = Path(path)
        path = path if path.is_absolute() else self.root / path
        # Reject reparse points before resolution, including junctions on Windows.
        for part in (path, *path.parents):
            if part.exists() and getattr(part.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise PipelineError("Reparse paths are not allowed in synthetic I/O")
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise PipelineError("Path escapes the synthetic workspace")
        return resolved

    @property
    def state_ref(self):
        return self.root / "state.json"

    def binding_ref(self, path):
        return str(self.path(path).relative_to(self.root))

    @contextmanager
    def writer(self):
        lock = self.path(".writer")
        with exclusive_writer(lock):
            self._writer_thread = threading.get_ident()
            try:
                yield
            finally:
                self._writer_thread = None

    def read(self, path: Path, *, checked=False):
        if (self.root / ".writer").exists() and self._writer_thread != threading.get_ident():
            raise PipelineError("A writer is active; checkpoint readers must wait")
        value = json.loads(self.path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        if checked:
            value = checked_document(value)
        return value

    def write(self, path: Path, value: dict, *, immutable=False):
        if self._writer_thread != threading.get_ident():
            raise PipelineError("Write requires writer ownership")
        path = self.path(path)
        return atomic_document(path, value, immutable=immutable)


def require_workspace(workspace):
    if not isinstance(workspace, SyntheticWorkspace):
        from .train_runtime import TrainWorkspace
        if not isinstance(workspace, TrainWorkspace):
            raise NotImplementedError("Cần workspace synthetic hoặc train thật được giao rõ ràng")
        workspace.check_actions()
    workspace.path(workspace.root)
    return workspace
