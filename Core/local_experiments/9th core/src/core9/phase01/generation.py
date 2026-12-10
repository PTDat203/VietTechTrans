"""Bound local requests and finite supplement planning; no model dispatch."""

from dataclasses import asdict
import math
import re
import time

from .contracts import GROUPS, GenerationRequest, Group, HoldoutBinding
from .audit import validate_audit
from .holdout import group_counts, read_holdout, record_from_dict
from .storage import (PipelineError, canonical, digest, exact_shape, integer,
                      require_workspace)
from .text_checks import pair_key

RUBRIC = (
    "Sinh cặp EN–VI mới theo đúng group yêu cầu. Tự kiểm tương đương nghĩa, chất lượng, "
    "ngữ cảnh và group trong cùng lượt; chưa chắc thì không xuất, không đệm số lượng. "
    "general: giao tiếp cá nhân đời thường tự đủ nghĩa/ngữ cảnh; không office/HR/email "
    "công việc, họp/deadline/báo cáo, tin tức, quảng cáo hoặc văn xuôi xuất bản chung. "
    "it_communication: trao đổi/yêu cầu/phản hồi/thông báo IT đủ nghĩa/ngữ cảnh giao tiếp; "
    "keyword kỹ thuật chưa đủ. it_technical: giải thích/hướng dẫn kỹ thuật IT đủ nghĩa; "
    "không code/command trơ, nhãn UI rời hoặc fragment phải đoán ngữ cảnh. "
    "Trả JSON chỉ batch_id và pairs; mỗi pair chỉ en, vi, group đúng group yêu cầu; "
    "0..requested_pairs cặp. Không nhận xét, verdict hoặc hash."
)


def binding_data(binding, ws):
    return {"membership_ref": ws.binding_ref(binding.membership_ref),
            "membership_sha256": binding.membership_sha256,
            "normalization_version": binding.normalization_version}


def binding_from_data(value, ws):
    exact_shape(value, ("membership_ref", "membership_sha256", "normalization_version"), "holdout binding")
    return HoldoutBinding(ws.path(value["membership_ref"]), value["membership_sha256"], value["normalization_version"])


def plan_supplement(targets: dict, accepted_counts: dict) -> dict:
    group_counts(targets)
    group_counts(accepted_counts)
    if any(accepted_counts[g] > targets[g] for g in GROUPS):
        raise PipelineError("Accepted counts exceed the assigned train scope")
    return {g: targets[g] - accepted_counts[g] for g in GROUPS}


def accepted_counts(state):
    return {g: sum(p["group"] == g for p in state["accepted"]) for g in GROUPS}


def create_run(holdout: HoldoutBinding, targets: dict, *, max_batches: int,
               batch_pair_limit: int, request_byte_limit: int, active_seconds_limit=None, pilot_batches=None, workspace=None):
    ws = require_workspace(workspace)
    group_counts(targets)
    limits = dict(max_batches=integer(max_batches, "max_batches", 1),
                  batch_pair_limit=integer(batch_pair_limit, "batch_pair_limit", 1),
                  request_byte_limit=integer(request_byte_limit, "request_byte_limit", 1))
    extra = {}
    if active_seconds_limit is not None:
        limits["active_seconds_limit"] = integer(active_seconds_limit, "active_seconds_limit", 1)
        extra["clock"] = {"used_seconds": 0.0, "active_since": None}
    if pilot_batches is not None:
        limits["pilot_batches"] = integer(pilot_batches, "pilot_batches", 1)
        extra["pilot_review"] = {"approved": False, "note": None}
    with ws.writer():
        read_holdout(holdout, workspace=ws)
        return ws.write(ws.state_ref, {"schema_version": 2, "holdout": binding_data(holdout, ws),
                        "targets": targets, "limits": limits, "jobs": {}, "accepted": [],
                        "stop_reason": None, "finalized": None, **extra}, immutable=True)


def elapsed_seconds(state, *, now=None):
    clock = state.get("clock")
    if clock is None:
        return 0.0
    used, started = clock["used_seconds"], clock["active_since"]
    if started is not None:
        current = time.time() if now is None else now
        if current < started:
            raise PipelineError("Đồng hồ đi lùi; giữ pending, không reset budget")
        used += current - started
    return used


def clock_active(active, *, workspace=None, now=None):
    ws = require_workspace(workspace)
    current = time.time() if now is None else now
    with ws.writer():
        state = load_run(ws)
        if "clock" not in state:
            raise PipelineError("Run không có clock đã pin")
        used = elapsed_seconds(state, now=current)
        if active and used >= state["limits"]["active_seconds_limit"]:
            raise PipelineError("Đã hết ngân sách thời gian")
        state["clock"] = {"used_seconds": used, "active_since": current if active else None}
        ws.write(ws.state_ref, state)
    return used


def approve_pilot(note, *, workspace=None):
    ws = require_workspace(workspace)
    if not isinstance(note, str) or not note.strip():
        raise PipelineError("Cần phản hồi kiểm độc lập đã được giao")
    with ws.writer():
        state = load_run(ws)
        if ("pilot_review" not in state or len(state["jobs"]) != state["limits"]["pilot_batches"] or
                any(j["status"] != "committed" for j in state["jobs"].values()) or state["stop_reason"]):
            raise PipelineError("Pilot chưa hoàn tất/đang lỗi")
        state["pilot_review"] = {"approved": True, "note": note}
        ws.write(ws.state_ref, state)


def load_run(ws):
    state = ws.read(ws.state_ref, checked=True)
    exact_shape({k: v for k, v in state.items() if k not in ("clock", "pilot_review")}, ("schema_version", "holdout", "targets", "limits", "jobs", "accepted",
                        "stop_reason", "finalized"), "run checkpoint")
    if type(state["schema_version"]) is not int or state["schema_version"] != 2:
        raise PipelineError("Unsupported checkpoint")
    group_counts(state["targets"])
    exact_shape({k: v for k, v in state["limits"].items() if k not in ("active_seconds_limit", "pilot_batches")}, ("max_batches", "batch_pair_limit", "request_byte_limit"), "limits")
    for key, value in state["limits"].items():
        integer(value, key, 1)
    if getattr(ws, "real_train", False):
        ws.validate_state(state)
    if ("clock" in state) != ("active_seconds_limit" in state["limits"]) or ("pilot_review" in state) != ("pilot_batches" in state["limits"]):
        raise PipelineError("Clock/review không khớp limits đã pin")
    if "clock" in state:
        exact_shape(state["clock"], ("used_seconds", "active_since"), "clock")
        for key, value in state["clock"].items():
            if key == "active_since" and value is None:
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise PipelineError("Clock không hợp lệ")
    if "pilot_review" in state:
        exact_shape(state["pilot_review"], ("approved", "note"), "pilot review")
        review = state["pilot_review"]
        if type(review["approved"]) is not bool or (review["approved"] and (not isinstance(review["note"], str) or not review["note"].strip())):
            raise PipelineError("Pilot review không hợp lệ")
    if not isinstance(state["jobs"], dict) or not isinstance(state["accepted"], list):
        raise PipelineError("Invalid jobs/accepted checkpoint")
    holdout = read_holdout(binding_from_data(state["holdout"], ws), workspace=ws)
    holdout_keys = {pair_key(p) for s in ("validation", "test") for p in holdout[s]}
    keys, ids = set(), set()
    for raw in state["accepted"]:
        pair = record_from_dict(raw)
        key = pair_key(raw)
        if (pair.data_type != "ai" or pair.permitted_uses != ("train",) or
                not pair.development_use or key in keys or key in holdout_keys or pair.pair_id in ids):
            raise PipelineError("Invalid accepted-train integrity")
        keys.add(key)
        ids.add(pair.pair_id)
    accepted_by_group = dict.fromkeys(GROUPS, 0)
    known_ids, ordinals, stop_reasons = set(), set(), []
    for batch_id, job in state["jobs"].items():
        exact_shape({k: v for k, v in job.items() if k != "runtime"}, ("ordinal", "request", "rubric", "request_sha256", "binding_sha256", "status", "counts", "audit"), "job")
        if "runtime" in job:
            runtime = job["runtime"]
            if (not isinstance(runtime, dict) or runtime.get("model") != "gpt-6-luna" or
                    runtime.get("effort") != "low" or runtime.get("route") != "codex_native"):
                raise PipelineError("Runtime model/effort/route sai; không fallback")
        ordinal = integer(job["ordinal"], "job ordinal")
        if ordinal in ordinals or ordinal >= len(state["jobs"]):
            raise PipelineError("Invalid job sequence")
        ordinals.add(ordinal)
        request = job["request"]
        exact_shape(request, ("batch_id", "group", "requested_pairs"), "pinned request")
        if request["batch_id"] != batch_id or not re.fullmatch(r"[A-Za-z0-9_-]+", batch_id):
            raise PipelineError("Invalid local batch identity")
        if request["group"] not in GROUPS:
            raise PipelineError("Invalid pinned group")
        integer(request["requested_pairs"], "requested_pairs", 1)
        if request["requested_pairs"] > state["limits"]["batch_pair_limit"] or job["rubric"] != RUBRIC:
            raise PipelineError("Request scope/rubric changed")
        if job["request_sha256"] != digest({**request, "rubric": job["rubric"]}):
            raise PipelineError("Request binding mismatch")
        if job["binding_sha256"] != digest({"holdout": state["holdout"], "targets": state["targets"],
                                            "limits": state["limits"]}):
            raise PipelineError("Job scope/holdout binding mismatch")
        if job["status"] == "pending":
            if job["counts"] is not None or job["audit"] is not None or ordinal != len(state["jobs"]) - 1:
                raise PipelineError("Pending job has final counts or is not last")
            continue
        if job["status"] not in ("committed", "discarded"):
            raise PipelineError("Invalid job status")
        counts = job["counts"]
        exact_shape(counts, ("generated", "mechanical", "holdout_overlap", "duplicate_train",
                             "screened_out", "accepted", "ai_unprocessed"), "batch counts")
        for name, count in counts.items():
            if name not in ("generated", "ai_unprocessed") or count is not None:
                integer(count, name)
        if job["status"] == "committed":
            if (counts["generated"] is None or counts["generated"] > request["requested_pairs"] or
                    counts["ai_unprocessed"] != 0 or counts["generated"] != sum(
                        counts[k] for k in ("mechanical", "holdout_overlap", "duplicate_train", "screened_out", "accepted"))):
                raise PipelineError("Invalid committed accounting")
        elif (counts["generated"] != counts["ai_unprocessed"] or
              any(counts[k] != 0 for k in ("mechanical", "holdout_overlap", "duplicate_train", "screened_out", "accepted"))):
            raise PipelineError("Invalid discarded accounting")
        reason = "ai_batch_error" if job["status"] == "discarded" else "zero_progress" if counts["accepted"] == 0 else None
        if reason:
            if ordinal != len(state["jobs"]) - 1:
                raise PipelineError("A batch was assigned after the stop condition")
            stop_reasons.append(reason)
        selected = [p for p in state["accepted"] if p["source"]["source_ref"] == batch_id]
        if len(selected) != counts["accepted"] or any(p["group"] != request["group"] for p in selected):
            raise PipelineError("Accepted records disagree with job counts")
        known_ids.update(p["pair_id"] for p in selected)
        accepted_by_group[request["group"]] += counts["accepted"]
    if known_ids != ids or accepted_by_group != accepted_counts(state):
        raise PipelineError("Accepted records have no committed job")
    clean_at_commit = dict.fromkeys(GROUPS, 0)
    for batch_id, job in sorted(state["jobs"].items(), key=lambda item: item[1]["ordinal"]):
        if job["status"] == "pending":
            continue
        for pair in state["accepted"]:
            if pair["source"]["source_ref"] == batch_id:
                clean_at_commit[pair["group"]] += 1
        validate_audit(job["audit"], job["counts"], job["status"], job["request"]["group"],
                       clean_at_commit, state["targets"])
    if sum(j["status"] == "pending" for j in state["jobs"].values()) > 1:
        raise PipelineError("Only one pending batch is supported")
    if len(state["jobs"]) > state["limits"]["max_batches"]:
        raise PipelineError("Batch scope exceeded")
    plan_supplement(state["targets"], accepted_by_group)
    if state["stop_reason"] != (stop_reasons[0] if len(stop_reasons) == 1 else None):
        raise PipelineError("Stop reason disagrees with terminal batch outcomes")
    if stop_reasons and any(j["status"] == "pending" for j in state["jobs"].values()):
        raise PipelineError("Stopped run has a pending batch")
    if state["finalized"] is not None:
        if (state["finalized"] != finalization_hash(state) or
                any(plan_supplement(state["targets"], accepted_by_group).values()) or
                any(j["status"] == "pending" for j in state["jobs"].values())):
            raise PipelineError("Finalized checkpoint changed or is incomplete")
    return state


def finalization_hash(state):
    return digest({key: state[key] for key in ("holdout", "targets", "limits", "jobs", "accepted", "stop_reason")})


def prepare_batch(batch_id: str, group: Group, requested_pairs: int,
                  *, holdout: HoldoutBinding, runtime_ready=False, workspace=None) -> GenerationRequest:
    ws = require_workspace(workspace)
    if runtime_ready is not True:
        raise PipelineError("Runtime readiness is required before creating a request")
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", batch_id):
        raise PipelineError("Invalid batch_id")
    if group not in GROUPS:
        raise PipelineError("Invalid group")
    integer(requested_pairs, "requested_pairs", 1)
    request = GenerationRequest(batch_id, group, requested_pairs)
    with ws.writer():
        state = load_run(ws)
        if binding_data(holdout, ws) != state["holdout"]:
            raise PipelineError("Assigned holdout differs from the pinned run")
        if batch_id in state["jobs"]:
            raise PipelineError("Batch identity already assigned; resume it instead")
        if state["stop_reason"] or state["finalized"] or any(j["status"] == "pending" for j in state["jobs"].values()):
            raise PipelineError("Run stopped/finalized or has a pending batch")
        if len(state["jobs"]) >= state["limits"]["max_batches"]:
            raise PipelineError("Finite batch budget exhausted")
        if getattr(ws, "real_train", False) and state.get("clock", {}).get("active_since") is None:
            raise PipelineError("Train thật cần clock hoạt động trước giao batch")
        if "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
            raise PipelineError("Finite active time budget exhausted")
        if "pilot_review" in state and not state["pilot_review"]["approved"] and len(state["jobs"]) >= state["limits"]["pilot_batches"]:
            raise PipelineError("Dừng sau pilot để side chat kiểm độc lập")
        missing = plan_supplement(state["targets"], accepted_counts(state))
        if requested_pairs > min(missing[group], state["limits"]["batch_pair_limit"]):
            raise PipelineError("Request exceeds missing train quota or batch scope")
        payload = {**asdict(request), "rubric": RUBRIC}
        if len(canonical(payload)) > state["limits"]["request_byte_limit"]:
            raise PipelineError("Request byte limit exceeded")
        state["jobs"][batch_id] = {"ordinal": len(state["jobs"]), "request": asdict(request), "rubric": RUBRIC,
            "request_sha256": digest(payload), "binding_sha256": digest({"holdout": state["holdout"],
            "targets": state["targets"], "limits": state["limits"]}), "status": "pending", "counts": None, "audit": None}
        ws.write(ws.state_ref, state)
    return request


def assigned_job(request, state):
    job = state["jobs"].get(request.batch_id)
    if job is None or job["request"] != asdict(request):
        raise PipelineError("Caller request differs from assigned target")
    return job


def request_payload(request: GenerationRequest, *, workspace=None):
    ws = require_workspace(workspace)
    state = load_run(ws)
    job = assigned_job(request, state)
    if job["status"] != "pending" or state["stop_reason"] or state["finalized"]:
        raise PipelineError("Only a pending assigned request may be dispatched")
    if "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
        raise PipelineError("Hết giờ; pending không được dispatch lại")
    return {**job["request"], "rubric": job["rubric"]}


def progress(*, workspace=None):
    ws = require_workspace(workspace)
    state = load_run(ws)
    remaining = plan_supplement(state["targets"], accepted_counts(state))
    pending = [key for key, job in state["jobs"].items() if job["status"] == "pending"]
    reason = state["stop_reason"] or ("batch_budget" if len(state["jobs"]) >= state["limits"]["max_batches"]
                                     and any(remaining.values()) else None)
    if state["stop_reason"] is None and any(remaining.values()):
        if "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
            reason = "time_budget"
        elif reason is None and "pilot_review" in state and not state["pilot_review"]["approved"] and len(state["jobs"]) >= state["limits"]["pilot_batches"] and not pending:
            reason = "pilot_review"
    return {"remaining": remaining, "pending": pending, "stop_reason": reason,
            "complete": not any(remaining.values()) and not pending}
