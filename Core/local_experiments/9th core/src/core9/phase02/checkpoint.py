"""Checkpoint transaction shared by the CPU fixture and the authorized teacher runner."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import uuid
import threading

from core9.phase01.storage import PipelineError, canonical, exact_shape, unique_object
from .contracts import validate_resume_manifest


def decode(raw):
    def invalid(value):
        raise PipelineError(f"Invalid JSON constant {value}")
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid)


def byte_hash(raw):
    return hashlib.sha256(raw).hexdigest()


def write_checked(path, raw):
    with path.open("xb") as handle:
        if handle.write(raw) != len(raw):
            raise OSError("Short checkpoint write")
        handle.flush()
        os.fsync(handle.fileno())
    if path.read_bytes() != raw:
        raise OSError("Checkpoint readback mismatch")


def atomic_bytes(path, raw):
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        write_checked(temporary, raw)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


@contextmanager
def writer_lock(workspace):
    """OS lock is released on process death; keep the lock inode/file for reuse."""
    owner=threading.get_ident()
    if getattr(workspace,'_phase2_writer_thread',None)==owner:
        yield
        return
    path = workspace.path("writer.lock")
    with path.open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise PipelineError("Another writer owns this run") from error
        try:
            workspace._phase2_writer_thread=owner
            yield
        finally:
            workspace._phase2_writer_thread=None
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class CheckpointStore:
    def __init__(self, workspace, binding, fault=None):
        self.workspace = workspace
        self.binding = binding
        self.fault = fault or (lambda stage: None)

    def _read(self, folder, expected_hash=None):
        folder = self.workspace.path(folder)
        raw = self.workspace.path(folder / "manifest.json").read_bytes()
        if expected_hash is not None and byte_hash(raw) != expected_hash:
            raise PipelineError("Checkpoint manifest hash mismatch")
        manifest = decode(raw)
        validate_resume_manifest(manifest, self.binding)
        files = {}
        for role, record in manifest["files"].items():
            path = self.workspace.path(folder / record["ref"])
            if not path.is_relative_to(folder) or path.stat().st_size > getattr(self.workspace,'checkpoint_file_limit',32*1024*1024):
                raise PipelineError("Checkpoint file escapes scope or exceeds fixture limit")
            content = path.read_bytes()
            if byte_hash(content) != record["sha256"]:
                raise PipelineError(f"Checkpoint file hash mismatch: {role}")
            files[role] = content
        return manifest, files

    def load_latest(self):
        pointer = decode(self.workspace.path("latest.json").read_bytes())
        exact_shape(pointer, ("ref", "sha256"), "latest pointer")
        if (not isinstance(pointer["ref"], str)
                or not re.fullmatch(r"checkpoints/step-[0-9]{8,}-[0-9a-f]{32}", pointer["ref"])):
            raise PipelineError("Latest must reference a published checkpoint")
        manifest, files = self._read(pointer["ref"], pointer["sha256"])
        return pointer, manifest, files

    def save(self, files, cursor):
        parent = self.workspace.path("checkpoints")
        parent.mkdir(exist_ok=True)
        token = uuid.uuid4().hex
        temporary = self.workspace.path(parent / (".pending-" + token))
        temporary.mkdir()
        records = {}
        for role, content in files.items():
            name = role + ".state"
            write_checked(self.workspace.path(temporary / name), content)
            records[role] = {"ref": name, "sha256": byte_hash(content)}
            self.fault("after_file:" + role)
        manifest = {"schema_version": 1, "kind": "training_resume", "completed": True,
                    "binding": self.binding, "cursor": cursor, "files": records}
        validate_resume_manifest(manifest, self.binding)
        raw = canonical(manifest)
        write_checked(self.workspace.path(temporary / "manifest.json"), raw)
        self._read(temporary, byte_hash(raw))
        self.fault("before_publish")
        target = self.workspace.path(parent / f"step-{cursor['optimizer_step']:08d}-{token}")
        os.rename(temporary, target)
        self._read(target, byte_hash(raw))
        pointer = {"ref": target.relative_to(self.workspace.root).as_posix(), "sha256": byte_hash(raw)}
        self.fault("before_latest")
        atomic_bytes(self.workspace.path("latest.json"), canonical(pointer))
        # No retention/deletion: all completed snapshots and interrupted folders stay inspectable.
        return pointer
