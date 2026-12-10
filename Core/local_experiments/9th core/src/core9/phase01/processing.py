"""Python kiểm tra và làm sạch dữ liệu theo 10 bước của WORKFLOW."""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from .audit import audit_after, audit_before, skipped_before
from .contracts import (BatchCounts, BatchOutcome, GeneratedBatch, GeneratedPair,
                        GenerationRequest, HoldoutBinding, PairRecord, SourceLocator)
from .generation import (accepted_counts, assigned_job, binding_data, binding_from_data,
                         elapsed_seconds, finalization_hash, load_run, plan_supplement)
from .holdout import read_holdout
from .storage import (PipelineError, digest, exact_shape, require_workspace,
                      unique_object)
from .text_checks import is_bare_url_or_email_pair, pair_key, validate_text


class AIContractError(PipelineError):
    def __init__(self, message, generated=None):
        super().__init__(message)
        self.generated = generated


def parse_response(raw: bytes, target: GenerationRequest) -> GeneratedBatch:
    """Đối chiếu response với target local đã giao; không chọn target từ response."""
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise AIContractError("Unreadable AI JSON; generated count unknown") from error
    generated = len(value["pairs"]) if isinstance(value, dict) and isinstance(value.get("pairs"), list) else None
    try:
        exact_shape(value, ("batch_id", "pairs"), "AI response")
        if not isinstance(value["batch_id"], str) or value["batch_id"] != target.batch_id:
            raise PipelineError("AI batch_id mismatch")
        if not isinstance(value["pairs"], list) or len(value["pairs"]) > target.requested_pairs:
            raise PipelineError("Invalid AI output quantity")
        pairs = []
        for pair in value["pairs"]:
            exact_shape(pair, ("en", "vi", "group"), "AI pair")
            if (any(not isinstance(pair[k], str) for k in ("en", "vi", "group")) or
                    pair["group"] != target.group):
                raise PipelineError("Invalid AI pair type/group")
            pairs.append(GeneratedPair(**pair))
    except PipelineError as error:
        raise AIContractError(str(error), generated) from error
    return GeneratedBatch(value["batch_id"], tuple(pairs))


def _state_ref(ws, ref):
    if ws.path(ref) != ws.state_ref:
        raise PipelineError("Accepted train must refer to this run's checkpoint")


def clean_pairs(batch, *, holdout_keys, seen, evidence_ref):
    """Bước 3–8 dùng chung; không I/O, không commit hoặc thay raw đầu vào."""
    before = audit_before(batch)
    accepted = []
    seen = set(seen)
    counts = dict(generated=len(batch.pairs), mechanical=0, holdout_overlap=0,
                  duplicate_train=0, screened_out=0, accepted=0, ai_unprocessed=0)
    for ordinal, pair in enumerate(batch.pairs):
        try:
            validate_text(pair.en)
            validate_text(pair.vi)
        except PipelineError:
            counts["mechanical"] += 1
            continue
        key = pair_key(asdict(pair))
        normalized = {"en": key[0], "vi": key[1]}
        if key in holdout_keys:
            counts["holdout_overlap"] += 1
        elif key in seen:
            counts["duplicate_train"] += 1
        else:
            seen.add(key)
            if is_bare_url_or_email_pair(normalized):
                counts["screened_out"] += 1
            else:
                source = SourceLocator("core9-phase01", batch.batch_id, ordinal, evidence_ref)
                record = PairRecord(f"train-{batch.batch_id}-{ordinal}", key[0], key[1],
                                    pair.group, "ai", True, ("train",), source)
                accepted.append(asdict(record))
                counts["accepted"] += 1
    return accepted, counts, before


def _outcome(request, job):
    return BatchOutcome(request.batch_id, job["status"], BatchCounts(**job["counts"]))


def _discard(request, job, state, generated, ws):
    if "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
        raise PipelineError("Hết giờ; không ép discard pending")
    job["status"] = "discarded"
    job["counts"] = asdict(BatchCounts(generated, 0, 0, 0, 0, 0, generated))
    job["audit"] = {"before": skipped_before(generated),
                    "after": audit_after(job["counts"], accepted_counts(state), state["targets"])}
    state["stop_reason"] = "ai_batch_error"
    ws.write(ws.state_ref, state)
    return _outcome(request, job)


def discard_failed_batch(request: GenerationRequest, *, workspace=None):
    """Explicit AI processing/delivery failure, never a catch for local I/O errors."""
    ws = require_workspace(workspace)
    with ws.writer():
        state = load_run(ws)
        job = assigned_job(request, state)
        if job["status"] != "pending":
            return _outcome(request, job)
        return _discard(request, job, state, None, ws)


def process_batch(request: GenerationRequest, response_ref: Path,
                  *, holdout: HoldoutBinding, accepted_train_ref: Path, workspace=None) -> BatchOutcome:
    ws = require_workspace(workspace)
    _state_ref(ws, accepted_train_ref)
    expected_response = ws.path(Path("responses") / f"{request.batch_id}.json")
    if ws.path(response_ref) != expected_response:
        raise PipelineError("Response ref is not the assigned job's local output")
    with ws.writer():
        # 1–2. Target/binding local trước khi đọc và kiểm contract của raw.
        state = load_run(ws)
        if binding_data(holdout, ws) != state["holdout"]:
            raise PipelineError("Assigned holdout binding changed")
        job = assigned_job(request, state)
        if job["status"] != "pending":
            return _outcome(request, job)
        if getattr(ws, "real_train", False) and (not job.get("runtime", {}).get("confirmed") or
                job["runtime"].get("outcome") != "returned" or state.get("clock", {}).get("active_since") is None):
            raise PipelineError("Chưa có runtime xác nhận/clock hoạt động; giữ pending")
        membership = read_holdout(holdout, workspace=ws)
        if job["status"] == "pending" and "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
            raise PipelineError("Hết giờ; giữ raw/pending, không ép commit hoặc discard")
        # Missing/denied/unreadable local files propagate, leaving the job pending.
        raw = expected_response.read_bytes()
        if getattr(ws, "real_train", False) and job["runtime"].get("response_sha256") != hashlib.sha256(raw).hexdigest():
            raise PipelineError("Raw response thay đổi sau giao nhận; giữ pending")
        try:
            batch = parse_response(raw, request)
        except AIContractError as error:
            return _discard(request, job, state, error.generated, ws)
        # 3. Audit chỉ ghi nhận raw, không quyết định giữ/loại.
        holdout_keys = {pair_key(p) for split in ("validation", "test") for p in membership[split]}
        seen = {pair_key(p) for p in state["accepted"]}
        accepted, counts, before = clean_pairs(batch, holdout_keys=holdout_keys, seen=seen,
            evidence_ref=getattr(ws, "generation_evidence_ref", "synthetic-generation"))
        state["accepted"].extend(accepted)
        job["status"], job["counts"] = "committed", counts
        # 9–10. Accepted/counts/audits cùng checkpoint; lỗi ghi giữ pending.
        job["audit"] = {"before": before,
                        "after": audit_after(counts, accepted_counts(state), state["targets"])}
        if counts["accepted"] == 0:
            state["stop_reason"] = "zero_progress"
        if "clock" in state and elapsed_seconds(state) >= state["limits"]["active_seconds_limit"]:
            raise PipelineError("Hết giờ trong xử lý; giữ raw/pending, chưa commit")
        # Accepted data, terminal status and counts share a single atomic replace.
        ws.write(ws.state_ref, state)
        return _outcome(request, job)


def batch_report(request: GenerationRequest, *, workspace=None):
    """Đọc audit đã lưu, không đọc lại raw hoặc chạy lại các bước làm sạch."""
    ws = require_workspace(workspace)
    job = assigned_job(request, load_run(ws))
    return {"batch_id": request.batch_id, "status": job["status"], "audit": job["audit"]}


def finalize_train(accepted_train_ref: Path, targets: dict, *, workspace=None) -> Path:
    ws = require_workspace(workspace)
    if getattr(ws, "real_train", False):
        raise PipelineError("Chưa mở finalize/freeze train thật")
    _state_ref(ws, accepted_train_ref)
    with ws.writer():
        state = load_run(ws)
        if targets != state["targets"]:
            raise PipelineError("Train targets differ from the pinned scope")
        if (any(plan_supplement(targets, accepted_counts(state)).values()) or
                any(j["status"] == "pending" for j in state["jobs"].values()) or state["stop_reason"]):
            raise PipelineError("Train incomplete, pending or stopped")
        state["finalized"] = finalization_hash(state)
        ws.write(ws.state_ref, state)
    return ws.state_ref


def _dataset(state, ws):
    if getattr(ws, "real_train", False):
        raise PipelineError("Chưa mở export dataset thật")
    if not state["finalized"]:
        raise PipelineError("Dataset export requires finalized train")
    return {"schema_version": 1, "synthetic": True, "finalized_sha256": state["finalized"],
            "holdout": read_holdout(binding_from_data(state["holdout"], ws), workspace=ws),
            "train": state["accepted"], "train_counts": accepted_counts(state),
            "train_evidence": {"synthetic-generation": "Synthetic generated-output fixtures; no real-data license asserted"},
            "batches": {key: {"status": job["status"], "counts": job["counts"],
                              "audit": job["audit"],
                              "request_sha256": job["request_sha256"], "binding_sha256": job["binding_sha256"]}
                        for key, job in state["jobs"].items()}}


def export_dataset(accepted_train_ref: Path, destination: Path, *, workspace=None):
    ws = require_workspace(workspace)
    _state_ref(ws, accepted_train_ref)
    with ws.writer():
        return ws.write(destination, _dataset(load_run(ws), ws), immutable=True)


def cleanup_response(request: GenerationRequest, dataset_ref: Path | None = None, *, workspace=None):
    """Delete only a terminal job's raw output after verifying its safe checkpoint.

    A stopped/incomplete run can clean terminal output without claiming dataset
    completion. If an export is supplied, verify that output before cleanup too.
    """
    ws = require_workspace(workspace)
    with ws.writer():
        state = load_run(ws)
        job = assigned_job(request, state)
        if job["status"] == "pending":
            raise PipelineError("Pending batch input is still needed for resume")
        if dataset_ref is not None and digest(ws.read(dataset_ref, checked=True)) != digest(_dataset(state, ws)):
            raise PipelineError("Export does not match the safe finalized checkpoint")
        response = ws.path(Path("responses") / f"{request.batch_id}.json")
        if response.exists():
            response.unlink()
