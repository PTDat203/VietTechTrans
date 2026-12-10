"""Mở rộng từ clean local đã pin; không đọc lại8th hoặc tự mở action."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.contracts import HoldoutBinding
from core9.phase01.configuration import load_scaffold
from core9.phase01.holdout import _accepted_source, expand_holdout, holdout_payload, validate_holdout, refresh_holdout_evidence
from core9.phase01.holdout_reader import _holdout_config, _no_reparse, _safe_path
from core9.phase01.storage import PipelineError, atomic_document, check_existing_document, digest, exclusive_writer, exact_shape, text, canonical
from core9.phase01.text_checks import NORMALIZATION_VERSION
from check_source_review import SESSIONS
from process_public_review import local_base, public_reference, read

AREA = "data/holdout/80k-v4"


def merge_public(base, additions):
    """Mỗi nguồn một bản clean; không hợp nhất alias, quyền hoặc credit khác."""
    result = {**base, "records": list(base["records"]), "evidence": dict(base["evidence"]),
              "supplement_bindings": dict(base.get("supplement_bindings", {}))}
    for projection, binding in additions:
        source = binding["source_id"]
        if (source in result["supplement_bindings"] or projection["source_project"] != binding["project_ref"] or
                projection["source_checkpoint_sha256"] != binding["snapshot_sha256"] or
                any(r["pair"]["source"]["source_ref"] != source for r in projection["records"])):
            raise PipelineError("Nguồn bổ sung trùng hoặc khác project/snapshot/locator")
        result["supplement_bindings"][source] = {k: v for k, v in binding.items() if k != "source_id"}
        result["records"].extend(projection["records"])
        for ref, value in projection["evidence"].items():
            if ref in result["evidence"] and result["evidence"][ref] != value:
                raise PipelineError("Evidence nguồn bổ sung xung đột; không gộp quyền/credit")
            result["evidence"][ref] = value
    _accepted_source({**result, "content_sha256": digest(result)})
    return result


def run(inputs_ref, output, *, execute=False, preserve_membership=False):
    # Guard hiện có phải đạt trước khi đọc nguồn local hoặc ghi kết quả.
    if preserve_membership:
        if execute is not True:
            raise PipelineError("Chưa cho phép cập nhật credit; chưa I/O")
        config = load_scaffold(ROOT)
        if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
            raise PipelineError("Cập nhật credit giữ mọi actions/dispatch đóng")
    else:
        config = _holdout_config(ROOT, execute)
    inputs_path = _safe_path(ROOT, inputs_ref, prefix=AREA)
    destination = _safe_path(ROOT, output, prefix=AREA)
    inputs = read(inputs_path)
    fields = ("parent_lock_sha256", "base_projection_sha256", "sources")
    preserving = "preserved_membership_ref" in inputs or "preserved_membership_sha256" in inputs
    exact_shape(inputs, fields + (("preserved_membership_ref", "preserved_membership_sha256") if preserving else ()), "local holdout inputs")
    if preserving != preserve_membership:
        raise PipelineError("Phải giao rõ chế độ giữ membership trước đọc source")
    if not isinstance(inputs["sources"], list):
        raise PipelineError("Sources phải là danh sách clean được giao rõ ràng")
    base = local_base(config)
    if digest(base) != inputs["base_projection_sha256"]:
        raise PipelineError("Base local khác pin; không đọc lại8th hoặc repin")
    parent_path = ROOT / "data/holdout/lock.json"
    parent = validate_holdout(read(parent_path), HoldoutBinding(parent_path, inputs["parent_lock_sha256"], NORMALIZATION_VERSION))
    additions, source_pins = [], {}
    for entry in inputs["sources"]:
        exact_shape(entry, ("source_id", "clean_ref", "clean_sha256", "audit_sha256"), "local source input")
        text(entry["source_id"], "source id")
        ref = text(entry["clean_ref"], "clean ref")
        session = next((s for s in SESSIONS if ref.startswith("data/sources/" + s + "/processed/")), None)
        if session is None or entry["source_id"] in source_pins:
            raise PipelineError("Source ref ngoài phiên đã giao hoặc hai phiên cùng nguồn")
        scope = read(ROOT / "data/sources" / session / "inputs.json")
        rows, pins = public_reference(ref, source="local-holdout-expansion", expected_metadata=scope["candidate_sources"])
        if any(pins[k] != entry[k] for k in ("source_id", "clean_sha256", "audit_sha256")):
            raise PipelineError("Clean/audit khác source pin được giao; không tự repin")
        path = _safe_path(ROOT, ref, prefix="data/sources/" + session + "/processed")
        clean, audit = read(path), read(path.with_name("audit.json"))
        if clean["records"] != rows or digest(clean) != entry["clean_sha256"] or digest(audit) != entry["audit_sha256"]:
            raise PipelineError("Clean local thay đổi trong khi đọc")
        additions.append((clean, audit["binding"]))
        source_pins[entry["source_id"]] = entry
    projection = merge_public(base, additions)
    if preserving:
        previous_path = _safe_path(ROOT, inputs["preserved_membership_ref"], prefix=AREA)
        if previous_path.name != "lock.json" or previous_path.parent == destination:
            raise PipelineError("Cập nhật credit phải ghi phiên riêng, không ghi đè lock trước")
        binding = HoldoutBinding(previous_path, inputs["preserved_membership_sha256"], NORMALIZATION_VERSION)
        previous = validate_holdout(read(previous_path), binding)
        old_projection = read(previous_path.with_name("projection.json"))
        report = read(previous_path.with_name("eligibility.json"))
        if (canonical(old_projection["records"]) != canonical(projection["records"]) or
                report["projection_sha256"] != digest(old_projection) or
                report["public_source_pins"] != source_pins or not report["quota_feasible"] or
                previous["quotas"] != {s: config.policy["targets"][s] for s in ("validation", "test")} or
                previous["seed"] != config.holdout["seed"] or previous["purpose"] != config.holdout["purpose"]):
            raise PipelineError("Chỉ cập nhật credit; pool/quotas/seed/purpose/source pins phải giữ nguyên")
        membership = refresh_holdout_evidence({**projection, "content_sha256": digest(projection)}, previous, binding)
        mode = "preserved_membership_credit_update"
        report.update(preserved_membership_ref=inputs["preserved_membership_ref"],
                      preserved_membership_sha256=inputs["preserved_membership_sha256"],
                      membership_unchanged=True, sampling_performed=False)
    else:
        # Lock600/900 chỉ là lịch sử, không giữ chỗ trong lần chọn mới.
        report, candidate = expand_holdout({**projection, "content_sha256": digest(projection)}, None,
            {s: config.policy["targets"][s] for s in ("validation", "test")}, seed=config.holdout["seed"], purpose=config.holdout["purpose"])
        membership = holdout_payload(candidate) if candidate is not None else None
        mode = "new_holdout"
    report.update(inputs_ref=inputs_ref, inputs_sha256=digest(inputs), projection_sha256=digest(projection),
                  historical_lock_sha256=digest(parent), selection_mode=mode,
                  public_source_pins=source_pins, public_source_bindings=projection["supplement_bindings"])
    outputs = [(destination / "eligibility.json", report)]
    if membership is not None:
        outputs += [(destination / "projection.json", projection), (destination / "lock.json", membership)]
    destination.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(destination / ".writer"):
        # Kiểm tất cả output trước ghi; projection đơn lẻ không phải lock.
        for path, value in outputs:
            _no_reparse(path)
            check_existing_document(path, value)
        for path, value in outputs:
            atomic_document(path, value, immutable=True)
        for path, value in outputs:
            if digest(read(path)) != digest(value):
                raise PipelineError("Đọc lại output khác nội dung đã commit")
        if membership is not None:
            lock_path, membership = outputs[-1]
            validate_holdout(read(lock_path), HoldoutBinding(lock_path, digest(membership), NORMALIZATION_VERSION))
            active = {"schema_version": 1, "status": "ready", "membership_ref": lock_path.relative_to(ROOT).as_posix(),
                      "membership_sha256": digest(membership)}
            active_path = ROOT / "configs/phase01/active_holdout.json"
            current_active = getattr(config, "active_holdout", None)
            if current_active and current_active["status"] == "ready" and current_active != active:
                raise PipelineError("Active lock đã có binding khác; không tự repin")
            atomic_document(active_path, active)
    return {"quota_feasible": membership is not None, "eligibility_ref": str(outputs[0][0]),
            "projection_ref": str(destination / "projection.json") if membership else None,
            "lock_ref": str(destination / "lock.json") if membership else None,
            "lock_sha256": digest(outputs[-1][1]) if membership else None, "report": report}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--preserve-membership", action="store_true", help="Chỉ sửa credit của lock đã pin, không chọn mẫu")
    args = parser.parse_args()
    print(json.dumps(run(args.inputs, args.output, execute=args.execute, preserve_membership=args.preserve_membership), ensure_ascii=False))
