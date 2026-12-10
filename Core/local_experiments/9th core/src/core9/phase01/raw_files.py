"""Lưu raw nguyên vẹn; xử lý thư mục trial riêng, không mở run chính thức."""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re

from .audit import audit_after, skipped_before, validate_audit
from .configuration import load_scaffold
from .contracts import GROUPS, GenerationRequest, HoldoutBinding
from .generation import load_run
from .holdout import validate_holdout
from .holdout_reader import _read_json, _safe_path
from .processing import AIContractError, clean_pairs, parse_response
from .storage import (PipelineError, atomic_document, checked_document, digest,
                      exclusive_writer, exact_shape, immutable_bytes, integer, text)
from .text_checks import NORMALIZATION_VERSION, pair_key
from .train_runtime import LOCK_SHA, TrainWorkspace


def _target(target):
    if (not isinstance(target, GenerationRequest) or target.group not in GROUPS or
            not isinstance(target.batch_id, str) or
            not re.fullmatch(r"[A-Za-z0-9_-]+", target.batch_id)):
        raise PipelineError("Target raw không hợp lệ")
    if integer(target.requested_pairs, "requested_pairs", 1) > 50:
        raise PipelineError("Raw vượt trần 50 cặp/batch")


def _scope(root, scope):
    if scope not in ("trial", "official"):
        raise PipelineError("Phải chọn riêng trial hoặc official")
    return _safe_path(root, f"data/train/raw/{scope}/intake.json", prefix=f"data/train/raw/{scope}").parent


def save_raw_response(project_root, scope, target, raw, *, received_from, execute=False):
    """Chỉ tiếp nhận/lưu; target và nguồn do caller giao, không tự tạo job sinh.

    Raw UTF-8 giữ đúng byte; file đã có chỉ được đối chiếu, không ghi đè.
    Hash và nguồn tiếp nhận ở intake.json local, không chèn vào response.
    """
    if execute is not True:
        raise PipelineError("Chưa giao lưu raw; chưa I/O")
    _target(target)
    text(received_from, "received_from")
    if not isinstance(raw, bytes):
        raise PipelineError("Raw phải là bytes UTF-8 nguyên response")
    batch = parse_response(raw, target)
    directory = _scope(project_root, scope)
    directory.mkdir(parents=True, exist_ok=True)
    relative = f"{target.group}/{target.batch_id}.json"
    path = _safe_path(directory, relative, prefix=target.group)
    entry = {"target": asdict(target), "raw_sha256": hashlib.sha256(raw).hexdigest(),
             "received_pairs": len(batch.pairs), "received_from": received_from,
             "generation_job_ref": None}
    with exclusive_writer(directory / ".writer"):
        manifest_path = directory / "intake.json"
        manifest = checked_document(_read_json(manifest_path)) if manifest_path.exists() else {
            "schema_version": 1, "scope": scope, "batches": {}}
        if manifest["scope"] != scope:
            raise PipelineError("Scope tiếp nhận thay đổi")
        previous = manifest["batches"].get(relative)
        if previous is not None and previous != entry:
            raise PipelineError("Metadata batch đã tồn tại khác nội dung; không ghi đè")
        immutable_bytes(path, raw)
        if path.read_bytes() != raw or len(parse_response(path.read_bytes(), target).pairs) != len(batch.pairs):
            raise PipelineError("Đọc lại raw không khớp; dừng tiếp nhận")
        manifest["batches"][relative] = entry
        atomic_document(manifest_path, manifest)
    return path


def _inputs(root, directory):
    manifest = checked_document(_read_json(directory / "intake.json"))
    exact_shape(manifest, ("schema_version", "scope", "batches"), "raw intake")
    if manifest["schema_version"] != 1 or manifest["scope"] != "trial" or not manifest["batches"]:
        raise PipelineError("Trial intake rỗng hoặc sai scope/version")
    paths, batch_ids = set(), set()
    for relative, entry in manifest["batches"].items():
        exact_shape(entry, ("target", "raw_sha256", "received_pairs", "received_from", "generation_job_ref"), "intake entry")
        exact_shape(entry["target"], ("batch_id", "group", "requested_pairs"), "intake target")
        target = GenerationRequest(**entry["target"])
        _target(target)
        expected = f"{target.group}/{target.batch_id}.json"
        if relative != expected or target.batch_id in batch_ids or entry["generation_job_ref"] is not None:
            raise PipelineError("Mapping raw/target sai hoặc giả job sinh")
        text(entry["received_from"], "received_from")
        integer(entry["received_pairs"], "received_pairs")
        if not re.fullmatch(r"[0-9a-f]{64}", entry["raw_sha256"]):
            raise PipelineError("Raw hash không hợp lệ")
        _safe_path(directory, relative, prefix=target.group)
        paths.add(relative)
        batch_ids.add(target.batch_id)
    actual = set()
    for group in GROUPS:
        folder = _safe_path(directory, group + "/placeholder.json", prefix=group).parent
        if folder.exists():
            for path in folder.iterdir():
                _safe_path(directory, path.relative_to(directory).as_posix(), prefix=group)
                if not path.is_file() or path.suffix != ".json":
                    raise PipelineError("Thư mục group có đầu vào ngoài contract")
                actual.add(path.relative_to(directory).as_posix())
    if paths != actual:
        raise PipelineError("Danh sách raw không khớp intake local")
    if any(p.name not in {*GROUPS, "intake.json"} for p in directory.iterdir()):
        raise PipelineError("Trial có file/thư mục ngoài scope")
    return manifest


def process_trial(project_root, input_directory, output_directory, *, execute=False):
    """Chỉ xử lý trial đã chỉ định; config/run chính thức và raw luôn chỉ đọc.

    result.json là checkpoint atomic gồm clean/counts/audit. clean.json và
    report.json là bản đọc từ checkpoint, có thể phục hồi sau lỗi ghi output.
    """
    if execute is not True:
        raise PipelineError("Chưa giao xử lý trial; chưa I/O")
    root = Path(project_root).absolute()
    expected_input = _scope(root, "trial")
    directory = Path(input_directory).absolute()
    output = _safe_path(root, "data/train/processed/trial/result.json", prefix="data/train/processed/trial").parent
    if directory != expected_input or Path(output_directory).absolute() != output:
        raise PipelineError("Chỉ nhận đúng raw/trial và processed/trial; không trộn official")
    config = load_scaffold(root)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Trial yêu cầu actions/dispatch chính thức đóng")
    active = config.active_holdout
    if active["status"] != "ready":
        raise PipelineError("Chưa có lock active đủ quota mới; trial cũ chỉ đọc như lịch sử")
    manifest = _inputs(root, directory)
    holdout_ref = _safe_path(root, active["membership_ref"], prefix="data/holdout")
    binding = HoldoutBinding(holdout_ref, active["membership_sha256"], NORMALIZATION_VERSION)
    membership = validate_holdout(checked_document(_read_json(holdout_ref)), binding)
    holdout_keys = {pair_key(p) for split in ("validation", "test") for p in membership[split]}
    official = load_run(TrainWorkspace(root, read_only=True))
    official_keys = {pair_key(p) for p in official["accepted"]}
    previous_path = output / "result.json"
    previous = checked_document(_read_json(previous_path)) if previous_path.exists() else None
    # Báo cáo trial cũ giữ đúng quota tại lần chạy; không viết lại lịch sử theo policy mới.
    targets = previous["scope"]["targets"] if previous else config.policy["targets"]["train"]
    scope = {"input_directory": "data/train/raw/trial", "intake_sha256": digest(manifest),
             "holdout_sha256": active["membership_sha256"], "official_train_sha256": digest(official),
             "targets": targets}
    output.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(output / ".writer"):
        state_path = output / "result.json"
        state = checked_document(_read_json(state_path)) if state_path.exists() else {
            "schema_version": 1, "scope": scope, "accepted": [], "batches": {}, "stop_reason": None}
        if state["scope"] != scope:
            raise PipelineError("Binding trial đã đổi; không reset hoặc repin")
        # Một commit chứa cả clean/counts/audit; replay không cộng lại.
        clean_counts = dict.fromkeys(GROUPS, 0)
        for relative, entry in manifest["batches"].items():
            prior = state["batches"].get(relative)
            if prior and prior["status"] in ("committed", "discarded"):
                for p in state["accepted"]:
                    if p["source"]["source_ref"] == entry["target"]["batch_id"]:
                        clean_counts[p["group"]] += 1
                validate_audit(prior["audit"], prior["counts"], prior["status"],
                               entry["target"]["group"], clean_counts, targets)
        for relative, entry in manifest["batches"].items():
            # Luôn đối chiếu raw, kể cả replay terminal, không chạy lại clean.
            path = _safe_path(directory, relative, prefix=entry["target"]["group"])
            prior = state["batches"].get(relative)
            if not prior and state["stop_reason"]:
                break
            if not prior:
                state["batches"][relative] = {"status": "pending", "counts": None, "audit": None}
                atomic_document(state_path, state)
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != entry["raw_sha256"]:
                raise PipelineError("Raw binding thay đổi; giữ pending, không giả reject")
            if prior and prior["status"] != "pending":
                continue
            target = GenerationRequest(**entry["target"])
            try:
                batch = parse_response(raw, target)
            except AIContractError as error:
                counts = dict(generated=error.generated, accepted=0, mechanical=0,
                              holdout_overlap=0, duplicate_train=0, screened_out=0, ai_unprocessed=error.generated)
                audit = {"before": skipped_before(error.generated), "after": audit_after(counts, clean_counts, targets)}
                state["batches"][relative] = {"status": "discarded", "counts": counts,
                                               "audit": audit, "contract_error": str(error)}
                state["stop_reason"] = "ai_batch_error"
            else:
                if len(batch.pairs) != entry["received_pairs"]:
                    raise PipelineError("Số nhận không khớp intake local; giữ pending")
                accepted, counts, before = clean_pairs(batch, holdout_keys=holdout_keys,
                    seen=official_keys | {pair_key(p) for p in state["accepted"]},
                    evidence_ref="data/train/raw/trial/intake.json")
                if clean_counts[target.group] + counts["accepted"] > targets[target.group]:
                    raise PipelineError("Vượt quota clean; không tự cắt raw")
                state["accepted"].extend(accepted)
                clean_counts[target.group] += counts["accepted"]
                state["batches"][relative] = {"status": "committed", "counts": counts,
                    "audit": {"before": before, "after": audit_after(counts, clean_counts, targets)}}
                if counts["accepted"] == 0:
                    state["stop_reason"] = "zero_progress"
            atomic_document(state_path, state)
            if state["stop_reason"]:
                break
        report = {"scope": scope, "official_counts_updated": False, "stop_reason": state["stop_reason"],
                  "clean_by_group": clean_counts,
                  "remaining_by_group": {g: targets[g] - clean_counts[g] for g in GROUPS},
                  "batches": state["batches"], "result_sha256": digest(state)}
        atomic_document(output / "clean.json", {"trial_only": True, "pairs": state["accepted"], "result_sha256": digest(state)})
        atomic_document(output / "report.json", report)
        return report
