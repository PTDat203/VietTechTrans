"""Giao nhận glossary bằng file; không điều khiển UI hoặc gọi model.

Chỉ đọc finalized-train được chỉ định/pin và ghi một folder phiên riêng.
Không tạo finalized-train, approval hoặc bằng chứng runtime từ config.
"""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import threading

from .configuration import load_scaffold, local_ref
from .contracts import GROUPS
from .glossary import (_load, collect_candidates, export_glossary, glossary_report,
                       load_settings, prepare_glossary_batch, process_glossary_response,
                       receive_glossary_response)
from .holdout import record_from_dict
from .holdout_reader import _safe_path
from .storage import (PipelineError, atomic_document, canonical, checked_document,
                      digest, exact_shape, exclusive_writer, immutable_bytes, integer, unique_object)
from .text_checks import pair_key


def read_finalized_train(state_ref, train_sha256, targets):
    """Đọc train đã pin theo counts thực tế; kế hoạch không là ngưỡng nhận.

    Schema1 cũ tự đối soát targets đã khai báo; schema2 tách planned_counts
    và counts. Tham số targets giữ tương thích lời gọi cũ, không áp quota mới.
    """
    value = checked_document(json.loads(state_ref.read_text(encoding="utf-8"), object_pairs_hook=unique_object))
    if digest(value) != train_sha256:
        raise PipelineError("Finalized-train checksum không khớp; không repin")
    version = value.get("schema_version")
    fields = ("targets",) if version == 1 else ("planned_counts", "counts")
    exact_shape(value, ("schema_version", "project", "kind", "synthetic", "status", "accepted", *fields), "finalized train")
    if (type(version) is not int or version not in (1, 2) or
            value["project"] != "core9-phase01" or value["kind"] != "finalized-accepted-train" or
            value["synthetic"] is not False or value["status"] != "finalized"):
        raise PipelineError("Cần finalized accepted-train chính thức; không raw/trial/synthetic")
    for key in fields:
        exact_shape(value[key], GROUPS, "finalized train " + key)
        for group in GROUPS:
            integer(value[key][group], group)
    if not isinstance(value["accepted"], list) or not value["accepted"]:
        raise PipelineError("Finalized train cần danh sách accepted không rỗng")
    counts, ids, pairs = dict.fromkeys(GROUPS, 0), set(), set()
    for raw in value["accepted"]:
        pair = record_from_dict(raw)
        if pair.data_type != "ai" or "train" not in pair.permitted_uses or pair.source.project_ref != "core9-phase01":
            raise PipelineError("Chỉ đọc accepted train AI của đúng project, có quyền train")
        key = pair_key(raw)
        if key != (raw["en"], raw["vi"]) or pair.pair_id in ids or key in pairs:
            raise PipelineError("Finalized train không clean/unique; không làm sạch lại tại glossary")
        ids.add(pair.pair_id)
        pairs.add(key)
        counts[pair.group] += 1
    if counts != value["targets" if version == 1 else "counts"]:
        raise PipelineError("Finalized train counts không khớp records thực tế")
    return {"accepted": value["accepted"], "finalized": train_sha256}


class GlossaryFileWorkspace:
    """I/O giới hạn vào một train file chỉ đọc và một folder glossary được giao."""

    def __init__(self, project_root, *, session_ref, train_ref, train_sha256, execute=False):
        if execute is not True:
            raise PipelineError("Cần --execute và action glossary; chưa I/O dữ liệu")
        self.root = Path(project_root).absolute()
        if not isinstance(session_ref, str) or not re.fullmatch(r"data/glossary/[A-Za-z0-9][A-Za-z0-9_-]{0,63}", session_ref):
            raise PipelineError("Phiên phải là data/glossary/<run_id> riêng")
        self.session_ref = session_ref
        self.train_ref = local_ref(train_ref, "finalized train", prefix="data/train/finalized")
        if not self.train_ref.endswith(".json") or not isinstance(train_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", train_sha256):
            raise PipelineError("Cần ref JSON và payload hash finalized-train thật đã pin")
        self.train_sha256 = train_sha256
        self._writer_thread = None
        self.check_actions()
        self.session_dir = _safe_path(self.root, session_ref + "/state.json", prefix="data/glossary").parent
        self.state_ref = _safe_path(self.root, self.train_ref, prefix="data/train/finalized")
        self.check_ready()

    @property
    def glossary_ref(self):
        return self.session_dir / "state.json"

    def check_actions(self):
        config = load_scaffold(self.root, allow_glossary_action=True)
        if not config.project["actions"]["glossary"] or config.generation["dispatch_enabled"]:
            raise PipelineError("Action glossary đang đóng hoặc dispatch không đóng; chưa I/O dữ liệu")
        self.targets = config.policy["targets"]["train"]
        self.settings = load_settings(self.root)

    def check_ready(self):
        """Guards/config trước train I/O; không sửa train hoặc tạo output để vượt guard."""
        self.check_actions()
        self.train = self._read_finalized_train()

    def _read_finalized_train(self):
        return read_finalized_train(self.state_ref, self.train_sha256, self.targets)

    def path(self, path):
        path = Path(path)
        if path.is_absolute():
            try:
                ref = path.relative_to(self.root).as_posix()
            except ValueError as error:
                raise PipelineError("Path thoát project") from error
        else:
            ref = path.as_posix()
        if ref == self.train_ref:
            return _safe_path(self.root, ref, prefix="data/train/finalized")
        if ref == self.session_ref:
            return _safe_path(self.root, ref + "/state.json", prefix=self.session_ref).parent
        return _safe_path(self.root, ref, prefix=self.session_ref)

    def binding_ref(self, path):
        return self.path(path).relative_to(self.root).as_posix()

    @contextmanager
    def writer(self):
        self.check_actions()
        self.session_dir.mkdir(parents=True, exist_ok=True)
        with exclusive_writer(self.path(self.session_dir / ".writer")):
            self._writer_thread = threading.get_ident()
            try:
                yield
            finally:
                self._writer_thread = None

    def read(self, path, *, checked=False):
        if (self.session_dir / ".writer").exists() and self._writer_thread != threading.get_ident():
            raise PipelineError("Phiên glossary đang có writer")
        value = json.loads(self.path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        return checked_document(value) if checked else value

    def write(self, path, value, *, immutable=False):
        if self._writer_thread != threading.get_ident():
            raise PipelineError("Write cần quyền writer của phiên")
        target = self.path(path)
        if not target.is_relative_to(self.session_dir):
            raise PipelineError("Không ghi vào nguồn train")
        return atomic_document(target, value, immutable=immutable)


def _write_handoff_json(target, value, *, verify_only=False):
    """Request/template nguyên bản bất biến, không thêm envelope/content hash."""
    raw = canonical(value)
    if verify_only and not target.exists():
        raise PipelineError("Request/template chưa được xuất; không giả lịch sử giao nhận")
    immutable_bytes(target, raw)
    if target.read_bytes() != raw:
        raise PipelineError("Request/template readback không khớp")


def export_request(workspace, batch_id, *, verify_only=False):
    """Ghi whitelist JSON, không thêm content hash; lỗi local có thể xuất lại cùng job."""
    workspace.check_ready()
    with workspace.writer():
        state = _load(workspace, workspace.glossary_ref)
        if batch_id not in state["jobs"]:
            raise PipelineError("Chưa có target request được pin")
        if not verify_only and state["jobs"][batch_id]["status"] != "prepared":
            raise PipelineError("Không giao lại target đã nhận/commit/lỗi")
        request = state["jobs"][batch_id]["request"]
        target = workspace.path(workspace.session_dir / "requests" / (batch_id + ".json"))
        _write_handoff_json(target, request, verify_only=verify_only)
        if request["stage"] == "define":
            template = {"batch_id": batch_id, "definitions": [{"entry_id": item["entry_id"],
                        "definition_en": None, "definition_vi": None} for item in request["items"]]}
            path = workspace.path(workspace.session_dir / "templates" / (batch_id + ".json"))
            _write_handoff_json(path, template, verify_only=verify_only)
        return target


def file_command(command, workspace, *, stage=None, batch_id=None, response_ref=None):
    """Một thao tác file mỗi lần; không có vòng dispatch/model/UI tự động."""
    ref = workspace.glossary_ref
    if command == "init":
        collect_candidates(workspace.state_ref, destination=workspace.session_dir,
                           settings=workspace.settings, workspace=workspace)
    elif command == "request":
        if batch_id is None:
            request = prepare_glossary_batch(ref, stage, workspace=workspace)
            if request is None:
                return glossary_report(ref, workspace=workspace)
            batch_id = request["batch_id"]
        path = export_request(workspace, batch_id)
        result = {"batch_id": batch_id, "request_ref": workspace.binding_ref(path),
                  "handoff": "manual_file_unverified", "runtime_verified": False}
        if batch_id.startswith("define-"):
            result["response_template_ref"] = workspace.binding_ref(workspace.session_dir / "templates" / (batch_id + ".json"))
        return result
    elif command == "receive":
        # File request phải được xuất đúng job trước khi tiếp nhận; không giả lịch sử dispatch.
        export_request(workspace, batch_id, verify_only=True)
        if response_ref is None or not workspace.path(response_ref).is_relative_to(workspace.session_dir / "inbox"):
            raise PipelineError("Raw input phải được chỉ định trong inbox của đúng phiên")
        receive_glossary_response(ref, batch_id, response_ref, workspace=workspace)
    elif command == "process":
        process_glossary_response(ref, batch_id, workspace=workspace)
    elif command == "export":
        path = export_glossary(ref, destination=workspace.session_dir / "export.json", workspace=workspace)
        return {"export_ref": workspace.binding_ref(path), "report": glossary_report(ref, workspace=workspace)}
    elif command != "status":
        raise PipelineError("Lệnh glossary không hỗ trợ")
    return glossary_report(ref, workspace=workspace)
