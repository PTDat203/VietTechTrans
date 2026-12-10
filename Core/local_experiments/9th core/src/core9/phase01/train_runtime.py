"""Train thật giới hạn local, reuse pipeline; native Codex phải được xác nhận.

Không mở rộng SyntheticWorkspace, không chọn holdout hoặc export/freeze.
"""

from contextlib import contextmanager
import json
import hashlib
from pathlib import Path
import threading

from .configuration import load_scaffold
from .contracts import GROUPS, HoldoutBinding
from .generation import (accepted_counts, approve_pilot, clock_active, create_run, elapsed_seconds,
                         load_run, prepare_batch, progress, request_payload)
from .holdout_reader import _read_json, _safe_path
from .holdout import validate_holdout
from .processing import process_batch
from .storage import PipelineError, atomic_document, canonical, checked_document, exclusive_writer
from .text_checks import NORMALIZATION_VERSION

LOCK_SHA = "245a7a7ba2aabf497e385477c4d0dd0d4f85efa325ab4b2515839a5e0a432190"
MODEL = {"model": "gpt-6-luna", "effort": "low", "route": "codex_native"}


class RuntimeUnavailable(PipelineError):
    """Chưa có runtime/quota/xác nhận; không giả là AI batch bị loại."""


class TrainWorkspace:
    real_train = True
    generation_evidence_ref = "codex-native-generation"

    def __init__(self, project_root, *, execute=False, read_only=False):
        if execute is not True and read_only is not True:
            raise PipelineError("Chưa giao thực thi train; chưa I/O")
        self.project = Path(project_root).resolve()
        self.read_only = read_only
        self._writer_thread = None
        self.check_actions()
        self.root = _safe_path(self.project, "jobs/phase01/train-run/state.json", prefix="jobs/phase01/train-run").parent
        active = self.config.active_holdout
        active_binding = {"membership_ref": active["membership_ref"], "membership_sha256": active["membership_sha256"], "normalization_version": NORMALIZATION_VERSION}
        historical = {"membership_ref": self.config.holdout["locked_membership_ref"], "membership_sha256": LOCK_SHA, "normalization_version": NORMALIZATION_VERSION}
        if self.read_only:
            if not self.root.is_dir():
                raise RuntimeUnavailable("Chưa có train-run")
            prior = checked_document(_read_json(self.root / "state.json"))["holdout"]
            if prior != historical and (active["status"] != "ready" or prior != active_binding):
                raise PipelineError("Historical run khác binding được giữ")
            self.historical_run = prior == historical
            chosen = prior
        else:
            if active["status"] != "ready":
                raise RuntimeUnavailable("Chưa có lock active đủ quota mới; lock cũ chỉ là lịch sử")
            self.historical_run, chosen = False, active_binding
        self.holdout_ref, self.holdout_sha = chosen["membership_ref"], chosen["membership_sha256"]
        self.holdout_path = _safe_path(self.project, self.holdout_ref, prefix="data/holdout")
        raw = _read_json(self.holdout_path)
        checked_document(raw)
        if raw["content_sha256"] != self.holdout_sha:
            raise PipelineError("Holdout lock khác pin; không chọn lại hoặc repin")
        membership = validate_holdout(checked_document(raw), HoldoutBinding(self.holdout_path, self.holdout_sha, NORMALIZATION_VERSION))
        if not self.historical_run and membership["quotas"] != {s: self.config.policy["targets"][s] for s in ("validation", "test")}:
            raise PipelineError("Active holdout chưa đủ quota policy hiện hành")
        if not self.read_only:
            self.root.mkdir(parents=True, exist_ok=True)
        elif not self.root.is_dir():
            raise RuntimeUnavailable("Chưa có train-run")

    def check_actions(self):
        config = load_scaffold(self.project, allow_train_actions=True)
        if not self.read_only and (config.project["actions"]["ai_generation"] is not True or
                config.project["actions"]["processing"] is not True or
                config.generation["dispatch_enabled"] is not True):
            raise PipelineError("Train generation/processing/dispatch chưa được mở cho lượt này")
        for group in GROUPS:
            if config.policy["targets"]["train"][group] is None:
                raise PipelineError("Quota train chưa chốt")
        if any(config.generation.get(k) is None for k in ("max_batches", "active_seconds_limit", "pilot_batches", "batch_pair_limit", "request_byte_limit")):
            raise PipelineError("Limits train chưa đủ")
        self.config = config

    def path(self, path):
        path = Path(path)
        if path == self.holdout_path or str(path).replace("\\", "/") == self.holdout_ref:
            return _safe_path(self.project, self.holdout_ref, prefix="data/holdout")
        if path == self.root or path == Path("."):
            return _safe_path(self.project, "jobs/phase01/train-run/state.json", prefix="jobs/phase01/train-run").parent
        if path.is_absolute():
            if not path.is_relative_to(self.root):
                raise PipelineError("Train path thoát run")
            path = path.relative_to(self.root)
        return _safe_path(self.project, "jobs/phase01/train-run/" + path.as_posix(), prefix="jobs/phase01/train-run")

    @property
    def state_ref(self):
        return self.root / "state.json"

    def binding_ref(self, path):
        if self.path(path) != self.holdout_path:
            raise PipelineError("Train chỉ nhận lock đã pin")
        return self.holdout_ref

    def validate_state(self, state):
        limits = {k: self.config.generation[k] for k in
                  ("max_batches", "batch_pair_limit", "request_byte_limit", "active_seconds_limit", "pilot_batches")}
        if not self.read_only and (state["targets"] != self.config.policy["targets"]["train"] or state["limits"] != limits):
            raise PipelineError("Scope/budget train khác checkpoint; không reset")
        if state["holdout"] != {"membership_ref": self.holdout_ref, "membership_sha256": self.holdout_sha,
                                "normalization_version": NORMALIZATION_VERSION}:
            raise PipelineError("Binding holdout train thay đổi")

    @contextmanager
    def writer(self):
        if self.read_only:
            raise PipelineError("Workspace chỉ đọc")
        with exclusive_writer(self.root / ".writer"):
            self._writer_thread = threading.get_ident()
            try:
                yield
            finally:
                self._writer_thread = None

    def read(self, path, *, checked=False):
        if (self.root / ".writer").exists() and self._writer_thread != threading.get_ident():
            raise PipelineError("Writer đang hoạt động")
        value = _read_json(self.path(path))
        return checked_document(value) if checked else value

    def write(self, path, value, *, immutable=False):
        if self._writer_thread != threading.get_ident():
            raise PipelineError("Write thiếu writer ownership")
        path = self.path(path)
        if not path.is_relative_to(self.root):
            raise PipelineError("Không được ghi holdout hoặc nguồn")
        return atomic_document(path, value, immutable=immutable)



def _observation(value):
    """Caller truyền quan sát app thực; không dùng config hoặc lời tự nhận của AI."""
    if not isinstance(value, dict) or any(value.get(k) != v for k, v in MODEL.items()):
        raise RuntimeUnavailable("Chưa quan sát đúng Luna/Low/native")
    if (value.get("source") != "codex_app_ui" or not isinstance(value.get("session"), str)
            or not value["session"].strip() or value.get("model_label") != "GPT-6 Luna Light"
            or value.get("effort_position") != 1):
        raise RuntimeUnavailable("Thiếu bằng chứng UI đúng phiên Luna Light/Low")
    return dict(value)


def _set_actions(project_root, enabled):
    root = Path(project_root)
    config = load_scaffold(root, allow_train_actions=True)
    project = root / "configs/phase01/project.toml"
    text = project.read_text(encoding="utf-8")
    for action in ("ai_generation", "processing"):
        text = text.replace(f"{action} = {'true' if not enabled else 'false'}",
                            f"{action} = {'true' if enabled else 'false'}")
    generation = dict(config.generation, dispatch_enabled=enabled)
    project.write_text(text, encoding="utf-8")
    (root / "configs/phase01/generation.json").write_text(json.dumps(generation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _open_run(project_root, observation, *, execute, create=False):
    if execute is not True:
        raise PipelineError("Chưa giao thực thi; chưa I/O")
    identity = _observation(observation)  # Phải có trước khi mở action hoặc tạo job.
    if load_scaffold(project_root, allow_train_actions=True).active_holdout["status"] != "ready":
        raise RuntimeUnavailable("Chưa có lock active đủ quota mới; không mở train")
    _set_actions(project_root, True)
    try:
        ws = TrainWorkspace(project_root, execute=True)
        limits = {k: ws.config.generation[k] for k in
                  ("max_batches", "batch_pair_limit", "request_byte_limit", "active_seconds_limit", "pilot_batches")}
        binding = HoldoutBinding(ws.holdout_path, ws.holdout_sha, NORMALIZATION_VERSION)
        if not ws.state_ref.exists():
            if not create:
                raise PipelineError("Chưa có run/request đã giao; không nhận response tự chọn target")
            create_run(binding, ws.config.policy["targets"]["train"], **limits, workspace=ws)
        state = load_run(ws)
        if any(j.get("runtime", {}).get("session") != identity["session"] for j in state["jobs"].values()):
            raise RuntimeUnavailable("Không đổi chat sinh hoặc reset run/budget")
        return ws, binding, identity
    except Exception:
        _set_actions(project_root, False)
        raise


def train_report(project_root):
    ws = TrainWorkspace(project_root, read_only=True)
    state = load_run(ws)
    used = elapsed_seconds(state)
    return {**progress(workspace=ws), "used_seconds": used,
        "historical_run": ws.historical_run, "active_holdout_status": ws.config.active_holdout["status"],
        "remaining_seconds": max(0, state["limits"]["active_seconds_limit"] - used),
        "clock_active": state["clock"]["active_since"] is not None,
        "batches_used": len(state["jobs"]),
        "batches_remaining": state["limits"]["max_batches"] - len(state["jobs"]),
        "clean_by_group": accepted_counts(state), "jobs": {key: {k: j.get(k) for k in
            ("request", "status", "counts", "audit", "runtime", "request_sha256", "binding_sha256")}
            for key, j in state["jobs"].items()}}


def pause_chat(project_root):
    """Review không tính giờ. Pending chưa rõ call xong vẫn giữ clock bảo thủ."""
    try:
        ws = TrainWorkspace(project_root, read_only=True)
        state = load_run(ws)
        unknown_call = any(j["status"] == "pending" and j.get("runtime", {}).get("outcome") != "returned"
                           for j in state["jobs"].values())
        if not unknown_call:
            _set_actions(project_root, True)
            ws = TrainWorkspace(project_root, execute=True)
            clock_active(False, workspace=ws)
    finally:
        _set_actions(project_root, False)
    return train_report(project_root)


def prepare_chat_batch(project_root, observation, *, execute=False, review_note=None):
    ws, binding, identity = _open_run(project_root, observation, execute=execute, create=True)
    try:
        if review_note is not None:
            approve_pilot(review_note, workspace=ws)
        state = load_run(ws)
        if any(j["status"] == "pending" for j in state["jobs"].values()):
            raise RuntimeUnavailable("Đã có pending; đọc/nhận response cũ, không gửi lại")
        status = progress(workspace=ws)
        if status["complete"] or status["stop_reason"]:
            return {"ready": False, "report": pause_chat(project_root)}
        clock_active(True, workspace=ws)
        state = load_run(ws)
        ordinal = len(state["jobs"])
        candidates = GROUPS[ordinal % len(GROUPS):] + GROUPS[:ordinal % len(GROUPS)]
        group = next(g for g in candidates if status["remaining"][g])
        request = prepare_batch(f"train-{ordinal + 1:04d}", group,
            min(state["limits"]["batch_pair_limit"], status["remaining"][group]),
            holdout=binding, runtime_ready=True, workspace=ws)
        payload = request_payload(request, workspace=ws)
        with ws.writer():
            state = load_run(ws)
            state["jobs"][request.batch_id]["runtime"] = {**identity, "confirmed": False, "outcome": "prepared"}
            ws.write(ws.state_ref, state)
        return {"ready": True, "payload": payload, "batch_id": request.batch_id,
                "response_path": str(ws.path(f"responses/{request.batch_id}.json")),
                "remaining_seconds": state["limits"]["active_seconds_limit"] - elapsed_seconds(state)}
    except Exception:
        pause_chat(project_root)
        raise


def mark_chat_sent(project_root, target_batch_id, observation, *, execute=False):
    ws, _, identity = _open_run(project_root, observation, execute=execute)
    with ws.writer():
        state = load_run(ws)
        job = state["jobs"].get(target_batch_id)
        if job is None or job["status"] != "pending" or job["runtime"]["outcome"] != "prepared":
            raise PipelineError("Target không ở mốc được gửi; không gửi lại")
        if elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
            raise PipelineError("Hết giờ; không gửi batch")
        job["runtime"] = {**identity, "confirmed": False, "outcome": "in_flight"}
        ws.write(ws.state_ref, state)


def accept_chat_response(project_root, target_batch_id, observation, *, response_sha256, execute=False):
    """Target do Python giao trước; raw nguyên từ app được caller ghi đúng path."""
    from .contracts import GenerationRequest
    # Không chọn job theo batch_id nằm trong response.
    if execute is not True:
        raise PipelineError("Chưa giao nhận response; chưa I/O")
    identity = _observation(observation)
    reader = TrainWorkspace(project_root, read_only=True)
    existing = load_run(reader)
    assigned = existing["jobs"].get(target_batch_id)
    if assigned is None or assigned.get("runtime", {}).get("session") != identity["session"]:
        raise PipelineError("Target/session chưa được giao")
    if assigned["status"] != "pending":
        return train_report(project_root)  # Replay terminal chỉ đọc, không mở cờ/clock.
    ws, binding, identity = _open_run(project_root, observation, execute=execute)
    try:
        state = load_run(ws)
        job = state["jobs"].get(target_batch_id)
        if job is None:
            raise PipelineError("Target chưa được giao")
        if job["status"] != "pending":
            return pause_chat(project_root)
        request = GenerationRequest(**job["request"])
        raw_path = ws.path(f"responses/{target_batch_id}.json")
        raw = raw_path.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if actual != response_sha256 or job.get("runtime", {}).get("response_sha256", actual) != actual:
            raise PipelineError("Raw giao nhận không khớp; giữ pending, không giả AI contract lỗi")
        if state["clock"]["active_since"] is None:
            clock_active(True, workspace=ws)
        with ws.writer():
            state = load_run(ws)
            state["jobs"][target_batch_id]["runtime"] = {**identity, "confirmed": True,
                "outcome": "returned", "response_sha256": actual}
            ws.write(ws.state_ref, state)
        # Tiếp nhận dừng tại raw; clean/counts chỉ được tính ở thao tác riêng.
        return pause_chat(project_root)
    except Exception:
        pause_chat(project_root)
        raise


def process_received_response(project_root, target_batch_id, observation, *, execute=False):
    """Xử lý riêng response đã lưu của job pin trước; không sinh hoặc nhận lại."""
    from .contracts import GenerationRequest
    if execute is not True:
        raise PipelineError("Chưa giao xử lý response; chưa I/O")
    identity = _observation(observation)
    reader = TrainWorkspace(project_root, read_only=True)
    state = load_run(reader)
    job = state["jobs"].get(target_batch_id)
    if job is None or job.get("runtime", {}).get("session") != identity["session"]:
        raise PipelineError("Target/session chưa được giao")
    if job["status"] != "pending":
        return train_report(project_root)
    if job.get("runtime", {}).get("outcome") != "returned":
        raise PipelineError("Chưa lưu response hoàn chỉnh")
    ws, binding, _ = _open_run(project_root, observation, execute=execute)
    try:
        clock_active(True, workspace=ws)
        request = GenerationRequest(**job["request"])
        process_batch(request, ws.path(f"responses/{target_batch_id}.json"),
                      holdout=binding, accepted_train_ref=ws.state_ref, workspace=ws)
        status = progress(workspace=ws)
        if status["complete"] or status["stop_reason"]:
            return pause_chat(project_root)
        return train_report(project_root)
    except Exception:
        pause_chat(project_root)
        raise
