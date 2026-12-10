"""Xử lý file raw official được giao thủ công, finalize và bàn giao các split.

Không gọi AI, quét file mới hoặc dùng train runtime cũ. Một file
được pin khi tiếp nhận, không nhận là request đã pin trước khi sinh.
"""

from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import asdict
import hashlib
from pathlib import Path
import re
from types import SimpleNamespace

from .audit import audit_after, skipped_before, validate_audit
from .configuration import load_scaffold, local_ref
from .contracts import GROUPS, GenerationRequest, HoldoutBinding
from .holdout import group_counts, record_from_dict, validate_holdout
from .holdout_reader import _read_json, _safe_path
from .processing import AIContractError, clean_pairs, parse_response
from .raw_files import _target
from .storage import (PipelineError, atomic_document, canonical, checked_document,
                      digest, exact_shape, exclusive_writer, integer, text)
from .text_checks import NORMALIZATION_VERSION, pair_key

COUNT_FIELDS = ("generated", "mechanical", "holdout_overlap", "duplicate_train",
                "screened_out", "accepted", "ai_unprocessed")


def _context(project_root, execute, *, exporting=False):
    if execute is not True:
        raise PipelineError("Cần --execute; chưa I/O dữ liệu official")
    root = Path(project_root).absolute()
    config = load_scaffold(root, allow_processing_action=True, allow_export_action=True)
    actions = config.project["actions"]
    if not actions["processing"] or (exporting and not actions["export"]) or config.generation["dispatch_enabled"]:
        raise PipelineError("Cần action processing (và export khi finalize/export), dispatch đóng; chưa I/O dữ liệu")
    active = config.active_holdout
    if active["status"] != "ready":
        raise PipelineError("Chưa có active holdout đủ quota; chưa I/O dữ liệu")
    settings = _read_json(root / "configs/phase01/processing-files.json")
    exact_shape(settings, ("schema_version", "run_ref", "finalized_ref", "export_ref", "max_files", "raw_byte_limit"), "file processing config")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise PipelineError("File processing schema không hỗ trợ")
    integer(settings["max_files"], "max_files", 1)
    integer(settings["raw_byte_limit"], "raw_byte_limit", 1)
    for key, prefix in (("run_ref", "data/train/processed/official"), ("finalized_ref", "data/train/finalized"),
                        ("export_ref", "exports/phase01")):
        local_ref(settings[key], key, prefix=prefix)
    if not settings["finalized_ref"].endswith(".json"):
        raise PipelineError("Finalized train phải là file JSON riêng")
    targets = group_counts(config.policy["targets"]["train"])
    if not all(targets.values()):
        raise PipelineError("Quota official phải đủ ba group")
    binding = HoldoutBinding(_safe_path(root, active["membership_ref"], prefix="data/holdout"),
                             active["membership_sha256"], NORMALIZATION_VERSION)
    membership = validate_holdout(checked_document(_read_json(binding.membership_ref)), binding)
    run = _safe_path(root, settings["run_ref"] + "/state.json", prefix="data/train/processed/official").parent
    finalized = _safe_path(root, settings["finalized_ref"], prefix="data/train/finalized")
    export = _safe_path(root, settings["export_ref"] + "/manifest.json", prefix="exports/phase01").parent
    scope = {"targets": targets, "settings": settings, "holdout": {**active, "normalization_version": NORMALIZATION_VERSION}}
    return SimpleNamespace(root=root, config=config, settings=settings, scope=scope, run=run,
        state_ref=run / "state.json", finalized_ref=finalized, export=export, membership=membership,
        holdout_keys={pair_key(p) for s in ("validation", "test") for p in membership[s]})


def _counts(state):
    counts = Counter(p["group"] for p in state["accepted"])
    return {g: counts[g] for g in GROUPS}


def _report(state):
    counts = _counts(state)
    return {"counts_scope": "official_manual_files", "clean_by_group": counts,
            "remaining_by_group": {g: state["scope"]["targets"][g] - counts[g] for g in GROUPS},
            "files_used": len(state["batches"]), "files_remaining": state["scope"]["settings"]["max_files"] - len(state["batches"]),
            "pending_batches": sum(j["status"] == "pending" for j in state["batches"].values()),
            "stop_reason": state["stop_reason"], "finalized": state["finalized"],
            "batches": deepcopy(state["batches"]), "runtime_verified": False,
            "handoff": "manual_file_unverified", "state_sha256": digest(state)}


def processing_summary(report):
    """Bảng số lượng để hiển thị; không đưa quyết định bổ sung vào quy trình.

    Audit/checkpoint giữ nguyên contract nội bộ. Số raw không đếm được là
    None; pending và lỗi contract không được giả thành cặp bị cleaner loại.
    """
    raw = dict.fromkeys(GROUPS, 0)
    removed = {g: dict.fromkeys(("mechanical", "holdout_overlap", "duplicate_train", "bare_url_email"), 0) for g in GROUPS}
    unprocessed = dict.fromkeys(GROUPS, 0)
    for job in report["batches"].values():
        group, counts = job["input"]["target"]["group"], job["counts"]
        if counts is None:
            raw[group] = None
            continue
        for totals, key in ((raw, "generated"), (unprocessed, "ai_unprocessed")):
            totals[group] = None if totals[group] is None or counts[key] is None else totals[group] + counts[key]
        for key, source in (("mechanical", "mechanical"), ("holdout_overlap", "holdout_overlap"),
                            ("duplicate_train", "duplicate_train"), ("bare_url_email", "screened_out")):
            removed[group][key] += counts[source]
    result = {key: deepcopy(report[key]) for key in ("counts_scope", "clean_by_group", "files_used",
              "pending_batches", "stop_reason", "finalized", "runtime_verified", "state_sha256")}
    result.update(raw_by_group=raw, removed_by_group=removed, contract_unprocessed_by_group=unprocessed)
    if "selected_manifest" in report:
        result["selected_manifest"] = deepcopy(report["selected_manifest"])
    if 'execution_status' in report:
        result['execution_status'] = report['execution_status']
    return result


def _load(ctx):
    state = checked_document(_read_json(ctx.state_ref)) if ctx.state_ref.exists() else {
        "schema_version": 1, "scope": ctx.scope, "order": [], "accepted": [], "batches": {},
        "stop_reason": None, "finalized": None}
    exact_shape(state, ("schema_version", "scope", "order", "accepted", "batches", "stop_reason", "finalized"), "official file state")
    if type(state["schema_version"]) is not int or state["schema_version"] != 1 or state["scope"] != ctx.scope:
        raise PipelineError("Scope/config/holdout đã đổi; không reset/repin")
    if (not isinstance(state["accepted"], list) or not isinstance(state["batches"], dict) or
            not isinstance(state["order"], list) or any(not isinstance(b, str) for b in state["order"]) or
            len(set(state["order"])) != len(state["order"]) or
            set(state["order"]) != set(state["batches"]) or len(state["order"]) > ctx.settings["max_files"]):
        raise PipelineError("Batch order/limit không hợp lệ")
    keys, ids, by_batch = set(), set(), {b: [] for b in state["order"]}
    for raw in state["accepted"]:
        pair = record_from_dict(raw)
        key = pair_key(raw)
        bid = pair.source.source_ref
        if (key in keys or key in ctx.holdout_keys or pair.pair_id in ids or key != (pair.en, pair.vi) or
                bid not in by_batch or pair.data_type != "ai" or pair.source.project_ref != "core9-phase01" or
                pair.permitted_uses != ("train",) or not pair.development_use or
                pair.pair_id != f"train-{bid}-{pair.source.ordinal}" or pair.source.rights_evidence_ref != "manual:" + bid):
            raise PipelineError("Accepted record/provenance/exact integrity lỗi")
        keys.add(key)
        ids.add(pair.pair_id)
        by_batch[bid].append(raw)
    cumulative, stops, pending = dict.fromkeys(GROUPS, 0), set(), 0
    for bid in state["order"]:
        job = state["batches"][bid]
        exact_shape(job, ("input", "binding_sha256", "status", "counts", "audit", "error"), "official batch")
        source = job["input"]
        exact_shape(source, ("raw_ref", "target", "received_from", "raw_sha256", "intake_entry_sha256", "generation_job_ref"), "manual input binding")
        if source["raw_ref"] != _spec(source["raw_ref"], source["target"], source["received_from"]):
            raise PipelineError("Stored raw ref không canonical; không sửa/repin binding lịch sử")
        if source["target"]["batch_id"] != bid or source["generation_job_ref"] is not None or digest(source) != job["binding_sha256"]:
            raise PipelineError("Input binding/job không hợp lệ hoặc giả job sinh")
        for key in ("raw_sha256", "intake_entry_sha256"):
            if source[key] is not None and (not isinstance(source[key], str) or not re.fullmatch(r"[0-9a-f]{64}", source[key])):
                raise PipelineError("Input checksum không hợp lệ")
        if job["status"] == "pending":
            pending += 1
            if bid != state["order"][-1] or job["counts"] is not None or job["audit"] is not None or by_batch[bid]:
                raise PipelineError("Pending không được có counts/audit/accepted giả")
            continue
        if job["status"] not in ("committed", "discarded") or source["raw_sha256"] is None:
            raise PipelineError("Batch status/raw pin không hợp lệ")
        counts = job["counts"]
        exact_shape(counts, COUNT_FIELDS, "batch counts")
        for name, value in counts.items():
            if value is None and job["status"] == "discarded" and name in ("generated", "ai_unprocessed"):
                continue
            integer(value, name)
        group = source["target"]["group"]
        if counts["accepted"] != len(by_batch[bid]) or any(p["group"] != group for p in by_batch[bid]):
            raise PipelineError("Accepted không khớp batch counts/group")
        if job["status"] == "discarded":
            if any(counts[k] != 0 for k in COUNT_FIELDS if k not in ("generated", "ai_unprocessed")) or counts["ai_unprocessed"] != counts["generated"]:
                raise PipelineError("Contract discard counts không hợp lệ")
            stops.add("ai_batch_error")
        else:
            if counts["generated"] > source["target"]["requested_pairs"] or counts["ai_unprocessed"] != 0 or sum(counts[k] for k in COUNT_FIELDS if k != "generated") != counts["generated"]:
                raise PipelineError("Committed counts không cân bằng")
            if counts["accepted"] == 0:
                stops.add("zero_progress")
        cumulative[group] += counts["accepted"]
        validate_audit(job["audit"], counts, job["status"], group, cumulative, ctx.scope["targets"])
    if pending > 1:
        raise PipelineError("Pending integrity lỗi")
    expected_stop = next(iter(stops)) if len(stops) == 1 else None
    if len(stops) > 1 or (state["stop_reason"] != expected_stop and not (
            not stops and state["stop_reason"] == "file_limit" and len(state["order"]) == ctx.settings["max_files"])):
        raise PipelineError("Stop reason không khớp batch/checkpoint")
    if state["finalized"] is not None:
        payload = _final_payload(state)
        if (pending or state["stop_reason"] or not state["accepted"] or
                state["finalized"] != {"train_ref": ctx.settings["finalized_ref"], "train_sha256": digest(payload)} or
                checked_document(_read_json(ctx.finalized_ref)) != payload):
            raise PipelineError("Finalized train/binding đã đổi")
    return state


def _spec(raw_ref, target, received_from):
    exact_shape(target, ("batch_id", "group", "requested_pairs"), "manual file target")
    request = GenerationRequest(**target)
    _target(request)
    text(received_from, "received_from")
    ref = local_ref(raw_ref, "raw official", prefix="data/train/raw/official")
    if ref != f"data/train/raw/official/{request.group}/{request.batch_id}.json":
        raise PipelineError("File ref không khớp group/batch target được giao")
    return ref


def input_spec(raw_ref, *, received_from, requested_pairs=50):
    """Target suy từ đường file caller chỉ định, không từ response JSON."""
    ref = Path(raw_ref).as_posix()
    target = asdict(GenerationRequest(Path(ref).stem, Path(ref).parent.name, requested_pairs))
    return {"raw_ref": _spec(ref, target, received_from), "target": target, "received_from": received_from}


def _raw(ctx, source):
    raw_ref = _spec(source["raw_ref"], source["target"], source["received_from"])
    path = _safe_path(ctx.root, raw_ref, prefix="data/train/raw/official")
    with path.open("rb") as handle:
        raw = handle.read(ctx.settings["raw_byte_limit"] + 1)
        sha = hashlib.sha256(raw)
        if len(raw) > ctx.settings["raw_byte_limit"]:
            while chunk := handle.read(1048576):
                sha.update(chunk)
            raw = None
    pin = sha.hexdigest()
    if source["raw_sha256"] is not None and source["raw_sha256"] != pin:
        raise PipelineError("Raw đã pin đổi bytes; không ghi đè/repin")
    intake_path = _safe_path(ctx.root, "data/train/raw/official/intake.json", prefix="data/train/raw/official")
    entry_pin = source["intake_entry_sha256"]
    if source["raw_sha256"] is None or entry_pin is not None:
        manifest = checked_document(_read_json(intake_path)) if intake_path.exists() else None
        if manifest is not None:
            exact_shape(manifest, ("schema_version", "scope", "batches"), "selected raw intake")
            if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1 or manifest["scope"] != "official" or not isinstance(manifest["batches"], dict):
                raise PipelineError("Raw intake schema/scope không hợp lệ")
        entry = manifest["batches"].get(raw_ref.removeprefix("data/train/raw/official/")) if manifest else None
        if entry is not None:
            exact_shape(entry, ("target", "raw_sha256", "received_pairs", "received_from", "generation_job_ref"), "selected intake entry")
            integer(entry["received_pairs"], "received_pairs")
            if (manifest["scope"] != "official" or entry["target"] != source["target"] or entry["raw_sha256"] != pin or
                    entry["received_from"] != source["received_from"] or entry["generation_job_ref"] is not None):
                raise PipelineError("Selected intake entry/source/hash khác target manual")
        if entry_pin is not None and (entry is None or digest(entry) != entry_pin):
            raise PipelineError("Intake entry đã pin thay đổi; không pin toàn manifest")
        entry_pin = digest(entry) if entry is not None else None
    return raw, pin, entry_pin


def _persist(ctx, state):
    atomic_document(ctx.state_ref, state)


def _pause_requested(ctx):
    path = ctx.run / 'pause-request.json'
    if not path.exists():
        return False
    value = checked_document(_read_json(path))
    if value != {'schema_version': 1, 'scope_sha256': digest(ctx.scope)}:
        raise PipelineError('Yêu cầu pause khác scope; không xóa hoặc bỏ qua')
    return True


def request_pause(project_root, *, execute=False):
    """Gửi yêu cầu; chỉ writer mới xác nhận pause sau khi đóng checkpoint."""
    ctx = _context(project_root, execute)
    if not (ctx.run / '.writer').exists():
        raise PipelineError('Không có writer đang chạy; chưa gửi yêu cầu pause')
    atomic_document(ctx.run / 'pause-request.json',
        {'schema_version': 1, 'scope_sha256': digest(ctx.scope)}, immutable=True)
    return {'pause_requested': True, 'paused': False, 'run_ref': ctx.settings['run_ref']}


def _progress(state, event, callback, *, writer_closed=False):
    if callback is None:
        return
    completed = [b for b in state['order'] if state['batches'][b]['status'] == 'committed']
    last = completed[-1] if completed else None
    callback({'event': event, 'completed_batches': len(completed),
        'last_completed_batch': last, 'last_completed_index': state['order'].index(last) + 1 if last else None,
        'clean_by_group': _counts(state),
        'pending_batches': [b for b in state['order'] if state['batches'][b]['status'] == 'pending'],
        'stop_reason': state['stop_reason'], 'writer_closed': writer_closed})


def process_official(project_root, inputs=None, *, manifest_ref=None, execute=False,
                     resume=False, progress=None):
    """Làm sạch đúng file/manifest được giao, lưu audit và số lượng thực tế.

    Không tự tìm file hoặc xuất split; lỗi local giữ batch pending.
    """
    ctx = _context(project_root, execute)
    pins, manifest_report = {}, None
    if manifest_ref is not None:
        if inputs is not None:
            raise PipelineError("Chọn manifest hoặc danh sách file, không trộn hai input")
        from .raw_manifest import manifest_inputs
        inputs, pins, manifest_report = manifest_inputs(ctx.root, manifest_ref,
            max_files=ctx.settings["max_files"], raw_byte_limit=ctx.settings["raw_byte_limit"])
    if not isinstance(inputs, list) or not inputs or len(inputs) > ctx.settings["max_files"]:
        raise PipelineError("Cần danh sách file chỉ định rõ, hữu hạn")
    canonical_inputs = []
    for spec in inputs:
        exact_shape(spec, ("raw_ref", "target", "received_from"), "selected input")
        canonical_inputs.append({**deepcopy(spec), "raw_ref": _spec(**spec)})
    inputs = canonical_inputs
    if len({s["target"]["batch_id"] for s in inputs}) != len(inputs):
        raise PipelineError("Danh sách input có batch_id trùng")
    ctx.run.mkdir(parents=True, exist_ok=True)
    paused = False
    with exclusive_writer(ctx.run / ".writer"):
        state = _load(ctx)
        if resume and state['stop_reason']:
            raise PipelineError('Run đã stop; resume không xóa điều kiện dừng')
        if resume and _pause_requested(ctx):
            (ctx.run / 'pause-request.json').unlink()
        _progress(state, 'started', progress)
        # Cache chỉ sống trong lượt gọi; resume luôn dựng lại từ checkpoint.
        seen = {pair_key(p) for p in state["accepted"]}
        for index, spec in enumerate(inputs):
            if _pause_requested(ctx) and not state['stop_reason']:
                paused = True
                break
            bid = spec["target"]["batch_id"]
            job = state["batches"].get(bid)
            pending = [b for b, j in state["batches"].items() if j["status"] == "pending"]
            if pending and pending != [bid] and (job is None or job["status"] == "pending"):
                raise PipelineError("Phải phục hồi đúng file pending trước, không chuyển file khác")
            if job is None:
                if state["stop_reason"] or state["finalized"]:
                    raise PipelineError("Run đã dừng/finalized; không nhận file mới")
                if len(state["batches"]) >= ctx.settings["max_files"]:
                    state["stop_reason"] = "file_limit"
                    _persist(ctx, state)
                    break
                source = {**deepcopy(spec), "raw_sha256": None, "intake_entry_sha256": None, "generation_job_ref": None}
                job = {"input": source, "binding_sha256": digest(source), "status": "pending", "counts": None, "audit": None, "error": None}
                state["order"].append(bid)
                state["batches"][bid] = job
                _persist(ctx, state)
            elif any(job["input"][k] != v for k, v in spec.items()):
                raise PipelineError("Selected file/target/nguồn khác binding đã pin")
            raw, pin, entry_pin = _raw(ctx, job["input"])
            if spec["raw_ref"] in pins and pin != pins[spec["raw_ref"]]:
                raise PipelineError("Raw đổi sau preflight manifest; giữ pending, không repin")
            if job["input"]["raw_sha256"] is None:
                job["input"].update(raw_sha256=pin, intake_entry_sha256=entry_pin)
                job["binding_sha256"] = digest(job["input"])
                _persist(ctx, state)
            if raw is None:
                raise PipelineError("Raw vượt byte limit; giữ pending/hash, không giả rejection")
            if job["status"] != "pending":
                continue
            clean_counts = _counts(state)
            try:
                batch = parse_response(raw, GenerationRequest(**spec["target"]))
            except AIContractError as error:
                counts = dict(generated=error.generated, accepted=0, mechanical=0, holdout_overlap=0,
                              duplicate_train=0, screened_out=0, ai_unprocessed=error.generated)
                before = skipped_before(error.generated)
                job.update(status="discarded", error=str(error))
                state["stop_reason"] = "ai_batch_error"
            else:
                accepted, counts, before = clean_pairs(batch, holdout_keys=ctx.holdout_keys,
                    seen=seen, evidence_ref="manual:" + bid)
                group = spec["target"]["group"]
                state["accepted"].extend(accepted)
                clean_counts[group] += counts["accepted"]
                job["status"] = "committed"
                if counts["accepted"] == 0:
                    state["stop_reason"] = "zero_progress"
            job.update(counts=counts, audit={"before": before, "after": audit_after(counts, clean_counts, ctx.scope["targets"])})
            _persist(ctx, state)
            if job["status"] == "committed":
                # Chỉ pair đã commit được dùng chặn trùng ở batch sau.
                seen.update(pair_key(p) for p in accepted)
            _progress(state, 'committed' if job['status'] == 'committed' else 'stopped', progress)
            if state["stop_reason"]:
                break
        report = _report(state)
        if manifest_report is not None:
            report["selected_manifest"] = manifest_report
        report["unprocessed_inputs"] = [s["raw_ref"] for s in inputs
            if s["target"]["batch_id"] not in state["batches"] or state['batches'][s['target']['batch_id']]['status'] == 'pending']
        if paused:
            report['execution_status'] = 'paused'
        atomic_document(ctx.run / "report.json", report)
    _progress(state, 'paused' if paused else 'stopped' if state['stop_reason'] else 'completed', progress, writer_closed=True)
    return report


def official_status(project_root, *, execute=False):
    """Đọc số lượng và trạng thái xử lý trong scope; không xử lý raw mới."""
    ctx = _context(project_root, execute)
    if (ctx.run / '.writer').exists():
        raise PipelineError('Writer đang chạy; xem progress stream, chờ đóng writer để đọc checkpoint')
    with (exclusive_writer(ctx.run / ".writer") if ctx.run.exists() else nullcontext()):
        state = _load(ctx)
        result = _report(state)
        if _pause_requested(ctx):
            result['execution_status'] = 'pause_requested'
            path = ctx.run / 'report.json'
            if path.exists():
                report = checked_document(_read_json(path))
                if (report.get('execution_status') == 'paused' and
                        report['state_sha256'] == digest(state) and not state['stop_reason']):
                    result['execution_status'] = 'paused'
        return result


def _ready(ctx, state):
    if _pause_requested(ctx):
        raise PipelineError('Run đang pause; resume trước khi finalize/export')
    if (state["stop_reason"] or not state["accepted"] or
            any(j["status"] == "pending" for j in state["batches"].values())):
        raise PipelineError("Train rỗng/pending/stopped; không tạo finalized/export")
    seen = set()
    for bid in state["order"]:
        job = state["batches"][bid]
        raw, _, _ = _raw(ctx, job["input"])
        if raw is None:
            raise PipelineError("Raw integrity/limit lỗi trước finalize/export")
        batch = parse_response(raw, GenerationRequest(**job["input"]["target"]))
        accepted, counts, before = clean_pairs(batch, holdout_keys=ctx.holdout_keys, seen=seen, evidence_ref="manual:" + bid)
        original = [p for p in state["accepted"] if p["source"]["source_ref"] == bid]
        if canonical(accepted) != canonical(original) or counts != job["counts"] or before != job["audit"]["before"]:
            raise PipelineError("Raw/clean/count/audit integrity lệch trước finalize/export")
        seen.update(pair_key(p) for p in accepted)


def _final_payload(state):
    return {"schema_version": 2, "project": "core9-phase01", "kind": "finalized-accepted-train",
            "synthetic": False, "status": "finalized", "planned_counts": state["scope"]["targets"],
            "counts": _counts(state), "accepted": state["accepted"]}


def finalize_official(project_root, *, execute=False):
    """Chốt accepted-train theo số thực tế khi integrity đạt; chưa xuất split."""
    ctx = _context(project_root, execute, exporting=True)
    if not ctx.run.exists():
        raise PipelineError("Chưa có official processing run")
    with exclusive_writer(ctx.run / ".writer"):
        state = _load(ctx)
        _ready(ctx, state)
        payload = _final_payload(state)
        atomic_document(ctx.finalized_ref, payload, immutable=True)
        if checked_document(_read_json(ctx.finalized_ref)) != payload:
            raise PipelineError("Finalized readback mismatch")
        state["finalized"] = {"train_ref": ctx.settings["finalized_ref"], "train_sha256": digest(payload)}
        _persist(ctx, state)
        return deepcopy(state["finalized"])


def export_official(project_root, *, execute=False):
    """Xuất train/validation/test, giữ nguyên holdout; không chia ngẫu nhiên lại."""
    ctx = _context(project_root, execute, exporting=True)
    if not ctx.run.exists():
        raise PipelineError("Chưa có official processing run")
    with exclusive_writer(ctx.run / ".writer"):
        state = _load(ctx)
        _ready(ctx, state)
        if not state["finalized"]:
            raise PipelineError("Cần finalize trước export")
        binding = {"holdout": state["scope"]["holdout"], "finalized_train": state["finalized"], "processing_state_sha256": digest(state)}
        evidence = {"manual:" + bid: {**deepcopy(job["input"]), "runtime_verified": False,
                    "note": "Metadata tiếp nhận thủ công, không là bằng chứng license/runtime đã xác minh"}
                    for bid, job in state["batches"].items()}
        outputs, counts = {}, {}
        for split in ("train", "validation", "test"):
            records = state["accepted"] if split == "train" else ctx.membership[split]
            payload = {"schema_version": 1, "project": "core9-phase01", "split": split, "records": records,
                       "evidence": evidence if split == "train" else ctx.membership["evidence"], "binding": binding,
                       "directions": ["en_to_vi", "vi_to_en"], "shared_membership": True}
            counts[split] = {g: sum(p["group"] == g for p in records) for g in GROUPS}
            path = ctx.export / (split + ".json")
            atomic_document(path, payload, immutable=True)
            if checked_document(_read_json(path)) != payload:
                raise PipelineError("Split export readback mismatch")
            outputs[split] = {"ref": path.relative_to(ctx.root).as_posix(), "sha256": digest(payload)}
        audit = {"scope": state["scope"], "batches": state["batches"], "counts": counts, "binding": binding}
        atomic_document(ctx.export / "audit.json", audit, immutable=True)
        if checked_document(_read_json(ctx.export / "audit.json")) != audit:
            raise PipelineError("Audit export readback mismatch")
        outputs["audit"] = {"ref": (ctx.export / "audit.json").relative_to(ctx.root).as_posix(), "sha256": digest(audit)}
        manifest = {"schema_version": 1, "project": "core9-phase01", "complete": True, "counts": counts,
                    "artifacts": outputs, "binding": binding, "shared_membership": True}
        atomic_document(ctx.export / "manifest.json", manifest, immutable=True)
        if checked_document(_read_json(ctx.export / "manifest.json")) != manifest:
            raise PipelineError("Dataset manifest readback mismatch")
        return {"manifest_ref": (ctx.export / "manifest.json").relative_to(ctx.root).as_posix(),
                "manifest_sha256": digest(manifest), "counts": counts}


def read_export_summary(project_root, manifest_ref):
    """Đọc gói đã xuất và kiểm hash/counts; không mở state, action hoặc writer."""
    root = Path(project_root).absolute()
    ref = local_ref(manifest_ref, 'export manifest', prefix='exports/phase01')
    path = _safe_path(root, ref, prefix='exports/phase01')
    if path.name != 'manifest.json':
        raise PipelineError('Cần chỉ định manifest.json của gói xuất')
    manifest = checked_document(_read_json(path))
    exact_shape(manifest, ('schema_version', 'project', 'complete', 'counts', 'artifacts',
                          'binding', 'shared_membership'), 'export manifest')
    if (type(manifest['schema_version']) is not int or manifest['schema_version'] != 1 or
            manifest['project'] != 'core9-phase01' or manifest['complete'] is not True or
            manifest['shared_membership'] is not True):
        raise PipelineError('Manifest chưa hoàn tất hoặc khác contract')
    exact_shape(manifest['counts'], ('train', 'validation', 'test'), 'split counts')
    counts = {s: group_counts(manifest['counts'][s]) for s in manifest['counts']}
    exact_shape(manifest['artifacts'], ('train', 'validation', 'test', 'audit'), 'export artifacts')
    artifacts = {}
    for name, entry in manifest['artifacts'].items():
        exact_shape(entry, ('ref', 'sha256'), 'export artifact pin')
        expected_ref = path.parent.relative_to(root).as_posix() + '/' + name + '.json'
        if entry['ref'] != expected_ref:
            raise PipelineError('Artifact nằm ngoài gói xuất được giao')
        target = _safe_path(root, entry['ref'], prefix=path.parent.relative_to(root).as_posix())
        value = checked_document(_read_json(target))
        if digest(value) != entry['sha256'] or value.get('binding') != manifest['binding']:
            raise PipelineError('Export artifact hash/binding không khớp manifest')
        if name == 'audit':
            exact_shape(value, ('scope', 'batches', 'counts', 'binding'), 'export audit')
            if value['counts'] != counts:
                raise PipelineError('Audit counts khác manifest')
        else:
            exact_shape(value, ('schema_version', 'project', 'split', 'records', 'evidence',
                               'binding', 'directions', 'shared_membership'), 'export split')
            if (type(value['schema_version']) is not int or value['schema_version'] != 1 or
                    value['project'] != 'core9-phase01' or value['split'] != name or
                    value['shared_membership'] is not True or value['directions'] != ['en_to_vi', 'vi_to_en'] or
                    not isinstance(value['records'], list) or not isinstance(value['evidence'], dict) or
                    any(not isinstance(p, dict) or p.get('group') not in GROUPS for p in value['records'])):
                raise PipelineError('Split schema/membership không hợp lệ')
            actual = Counter(p['group'] for p in value['records'])
            if {g: actual[g] for g in GROUPS} != counts[name]:
                raise PipelineError('Split counts khác records thực tế')
        artifacts[name] = {**entry, 'file_sha256': hashlib.sha256(target.read_bytes()).hexdigest()}
    return {'manifest_ref': ref, 'manifest_sha256': digest(manifest),
            'manifest_file_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'complete': True, 'shared_membership': True, 'counts': counts,
            'total_pairs': sum(sum(c.values()) for c in counts.values()),
            'binding': deepcopy(manifest['binding']), 'artifacts': artifacts}
