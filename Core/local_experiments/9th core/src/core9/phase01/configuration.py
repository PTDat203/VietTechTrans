"""Read and validate scaffold configuration only; never open data inputs."""

from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import tomllib

from .contracts import GROUPS, SPLITS

ACTIONS = ("holdout", "ai_generation", "processing", "glossary", "export")


def _shape(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{label}: unexpected configuration shape")


def _number_or_none(value, label, minimum=0):
    if value is not None and (type(value) is not int or value < minimum):
        raise ValueError(f"{label}: expected integer >= {minimum}, or null")


def _version(value, label, expected=1):
    if type(value) is not int or value != expected:
        raise ValueError(f"{label}: unsupported schema version")


def _validate_project(value, root, *, allow_holdout_action=False, allow_train_actions=False,
                      allow_glossary_action=False, allow_processing_action=False, allow_export_action=False):
    _shape(value, ("schema_version", "project", "mode", "actions", "paths", "models"), "project")
    _version(value["schema_version"], "project")
    if value["project"] != "core9-phase01" or value["mode"] != "scaffold":
        raise ValueError("Only the core9 scaffold configuration is implemented")
    _shape(value["actions"], ACTIONS, "actions")
    if any(type(flag) is not bool or (flag and not ((allow_holdout_action and name == "holdout") or
               (allow_train_actions and name in ("ai_generation", "processing")) or
               (allow_glossary_action and name == "glossary") or
               (allow_processing_action and name == "processing") or
               (allow_export_action and name == "export")))
           for name, flag in value["actions"].items()):
        raise ValueError("Action chưa được cho phép cho đường gọi này")
    _shape(value["paths"], ("data", "jobs", "artifacts", "exports"), "paths")
    for name, relative in value["paths"].items():
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            raise ValueError(f"paths.{name}: expected a relative local path")
        if not (root / relative).resolve().is_relative_to(root):
            raise ValueError(f"paths.{name}: path escapes this project")
    _shape(value["models"], ("project", "generation"), "models")
    if value["models"]["project"] != {"model": "gpt-6.1-sol", "effort": "high"}:
        raise ValueError("Project-work model/effort differs from the owner's choice")
    if value["models"]["generation"] != {
        "model": "gpt-6-luna", "effort": "low", "route": "codex_native"
    }:
        raise ValueError("Generation model/effort/route differs from the owner's choice")


@dataclass(frozen=True)
class ScaffoldConfig:
    root: Path
    project: dict
    policy: dict
    holdout: dict
    generation: dict
    active_holdout: dict | None = None


def pending_holdout():
    return {"schema_version": 1, "status": "pending", "membership_ref": None, "membership_sha256": None}


def _validate_active_holdout(value, data_ref):
    _shape(value, ("schema_version", "status", "membership_ref", "membership_sha256"), "active holdout")
    _version(value["schema_version"], "active holdout")
    if value["status"] == "pending":
        if value["membership_ref"] is not None or value["membership_sha256"] is not None:
            raise ValueError("Pending holdout không được trỏ lock lịch sử")
    elif value["status"] == "ready":
        ref = local_ref(value["membership_ref"], "active membership", prefix=data_ref + "/holdout")
        if ref == data_ref + "/holdout/lock.json":
            raise ValueError("Lock600/900 đã bỏ hiệu lực; không được làm active")
        if not isinstance(value["membership_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["membership_sha256"]):
            raise ValueError("Active membership cần pin thật")
    else:
        raise ValueError("Active holdout status không hợp lệ")


def local_ref(value, label, *, prefix):
    """Kiểm cú pháp ref, không resolve/stat hoặc đọc đường nguồn."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: cần ref tương đối rõ ràng")
    path = PurePosixPath(value.replace("\\", "/"))
    if (not path.parts or path.is_absolute() or PureWindowsPath(value).drive or
            any(part == ".." or part.endswith((".", " ")) or any(c in part for c in ':*?') for part in path.parts)):
        raise ValueError(f"{label}: ref không hợp lệ/thoát phạm vi")
    area = PurePosixPath(prefix).parts
    if path.parts[:len(area)] != area or len(path.parts) <= len(area):
        raise ValueError(f"{label}: ref phải nằm dưới {prefix}")
    return path.as_posix()


def _validate_holdout(holdout, data_ref):
    _shape({k: v for k, v in holdout.items() if k not in ("supplements", "expansion")}, ("schema_version", "source_project", "accepted_registry_ref", "checkpoint_sha256",
                    "source_ids", "evidence_refs", "purpose", "use_scope_ref", "sampling", "seed",
                    "projection_ref", "locked_membership_ref"), "holdout")
    _version(holdout["schema_version"], "holdout", 2)
    if holdout["source_project"] != "../8th core" or holdout["sampling"] != "eligible-only-v1":
        raise ValueError("Nguồn holdout/cách lấy mẫu phải giữ đúng lựa chọn đã hỗ trợ")
    if holdout["accepted_registry_ref"] is not None:
        ref = local_ref(holdout["accepted_registry_ref"], "checkpoint ref", prefix="artifacts/phase01/registry")
        if not ref.endswith(".json"):
            raise ValueError("Checkpoint ref phải là JSON được chỉ định")
    if holdout["checkpoint_sha256"] is not None and (not isinstance(holdout["checkpoint_sha256"], str) or
            not re.fullmatch(r"[0-9a-f]{64}", holdout["checkpoint_sha256"])):
        raise ValueError("checkpoint_sha256: cần hash payload checkpoint đã chốt")
    for key in ("source_ids", "evidence_refs"):
        values = holdout[key]
        if values is not None and (not isinstance(values, list) or not values or
                any(not isinstance(v, str) or not v.strip() for v in values) or len(set(values)) != len(values)):
            raise ValueError(f"{key}: cần danh sách riêng biệt, không rỗng, hoặc null")
    for value in holdout["source_ids"] or []:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
            raise ValueError("source_ids: source ID không hợp lệ")
    evidence_keys = []
    for value in holdout["evidence_refs"] or []:
        ref = local_ref(value, "evidence ref", prefix="data")
        evidence_keys.append(ref.casefold())
        if tuple(part.casefold() for part in PurePosixPath(ref).parts[:2]) == ("data", "raw") or not ref.endswith((".md", ".txt")):
            raise ValueError("Evidence chỉ là document metadata dưới data, không phải raw")
    if len(set(evidence_keys)) != len(evidence_keys):
        raise ValueError("Evidence refs trùng path theo quy tắc Windows")
    purpose = holdout["purpose"]
    if purpose is not None and (not isinstance(purpose, str) or not purpose.strip() or
                                purpose in ("train", "validation", "test", "glossary")):
        raise ValueError("purpose: mục đích rõ ràng, không nhập nhằng với split/quyền")
    _number_or_none(holdout["seed"], "holdout.seed")
    output_area = PurePosixPath(data_ref.replace("\\", "/")) / "holdout"
    refs = []
    for key in ("use_scope_ref", "projection_ref", "locked_membership_ref"):
        if holdout[key] is not None:
            refs.append(local_ref(holdout[key], key, prefix=output_area.as_posix()).casefold())
    if len(set(refs)) != len(refs):
        raise ValueError("Scope input/projection/lock phải là các file riêng biệt")
    if "expansion" in holdout:
        expansion = holdout["expansion"]
        _shape(expansion, ("parent_lock_sha256", "projection_ref", "locked_membership_ref", "report_ref"), "holdout expansion")
        if not isinstance(expansion["parent_lock_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", expansion["parent_lock_sha256"]):
            raise ValueError("Expansion cần hash lock cha đã pin")
        for key in ("projection_ref", "locked_membership_ref", "report_ref"):
            ref = local_ref(expansion[key], key, prefix=output_area.as_posix())
            if not ref.endswith(".json") or ref.casefold() in refs:
                raise ValueError("Expansion phải dùng output JSON riêng, không ghi đè lịch sử")
            refs.append(ref.casefold())
    supplements = holdout.get("supplements", [])
    if not isinstance(supplements, list):
        raise ValueError("supplements phải là danh sách artifact đã nhập")
    seen = set(holdout["source_ids"] or [])
    for supplement in supplements:
        group_field = "groups" if "groups" in supplement else "group"
        _shape(supplement, ("source_id", group_field, "clean_ref", "clean_sha256", "scope_ref", "scope_sha256",
                            "credit_ref", "credit_sha256"), "supplement")
        source_id = supplement["source_id"]
        if (not isinstance(source_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", source_id)
                or source_id in seen):
            raise ValueError("Supplement source/group không hợp lệ hoặc trùng scope")
        groups = supplement["groups"] if group_field == "groups" else [supplement["group"]]
        if (not isinstance(groups, list) or not groups or any(g not in GROUPS for g in groups)
                or len(set(groups)) != len(groups)):
            raise ValueError("Supplement groups không hợp lệ")
        seen.add(source_id)
        local_paths = []
        for name in ("clean", "scope", "credit"):
            ref = local_ref(supplement[name + "_ref"], name, prefix=f"{data_ref}/sources/{source_id}")
            pin = supplement[name + "_sha256"]
            if not ref.endswith(".json") or not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{64}", pin):
                raise ValueError("Supplement cần ref JSON và checksum đã pin")
            local_paths.append(ref.casefold())
        if len(set(local_paths)) != 3:
            raise ValueError("Supplement clean/scope/credit phải là ba file riêng")


def holdout_readiness(config):
    """Chỉ kiểm cấu hình local; không phụ thuộc quota train/runtime AI."""
    required = ("accepted_registry_ref", "checkpoint_sha256", "source_ids", "evidence_refs", "purpose",
                "use_scope_ref", "seed", "projection_ref", "locked_membership_ref")
    missing = [f"holdout.{key}" for key in required if config.holdout[key] is None]
    for split in ("validation", "test"):
        missing.extend(f"policy.targets.{split}.{g}" for g in GROUPS if config.policy["targets"][split][g] is None)
    active = config.active_holdout or pending_holdout()
    return {"parameters_ready": not missing, "action_enabled": config.project["actions"]["holdout"],
            "missing": missing, "source_inspected": False,
            "active_lock_status": active["status"], "active_membership_ref": active["membership_ref"],
            "active_binding_declared": active["status"] == "ready", "active_lock_verified": False,
            "historical_expansion": config.holdout.get("expansion")}


def load_scaffold(project_root: str | Path, *, allow_holdout_action=False, allow_train_actions=False,
                  allow_glossary_action=False, allow_processing_action=False, allow_export_action=False) -> ScaffoldConfig:
    root = Path(project_root).resolve()
    directory = root / "configs/phase01"
    project = tomllib.loads((directory / "project.toml").read_text(encoding="utf-8"))
    _validate_project(project, root, allow_holdout_action=allow_holdout_action,
                      allow_train_actions=allow_train_actions, allow_glossary_action=allow_glossary_action,
                      allow_processing_action=allow_processing_action, allow_export_action=allow_export_action)
    configs = {
        name: json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("policy", "holdout", "generation")
    }
    policy, holdout, generation = (configs[name] for name in ("policy", "holdout", "generation"))
    _shape(policy, ("schema_version", "targets"), "policy")
    _version(policy["schema_version"], "policy")
    _shape(policy["targets"], SPLITS, "targets")
    for split, targets in policy["targets"].items():
        _shape(targets, GROUPS, f"targets.{split}")
        for group, quota in targets.items():
            _number_or_none(quota, f"targets.{split}.{group}")
    _validate_holdout(holdout, project["paths"]["data"])
    _shape({k: v for k, v in generation.items() if k not in ("max_batches", "active_seconds_limit", "pilot_batches")}, ("schema_version", "contract", "batch_pair_limit",
                        "request_byte_limit", "technical_retry_budget", "dispatch_enabled"), "generation")
    _version(generation["schema_version"], "generation")
    if generation["contract"] != "en-vi-group-v1":
        raise ValueError("Unsupported generation contract")
    _number_or_none(generation["batch_pair_limit"], "generation.batch_pair_limit", 1)
    _number_or_none(generation["request_byte_limit"], "generation.request_byte_limit", 1)
    for key in ("max_batches", "active_seconds_limit", "pilot_batches"):
        if key in generation:
            _number_or_none(generation[key], key, 1)
    if type(generation["technical_retry_budget"]) is not int or generation["technical_retry_budget"] != 0:
        raise ValueError("Generation has no retry budget")
    if type(generation["dispatch_enabled"]) is not bool or (generation["dispatch_enabled"] and not allow_train_actions):
        raise ValueError("Generation dispatch must remain closed")
    active_path = directory / "active_holdout.json"
    active = json.loads(active_path.read_text(encoding="utf-8")) if active_path.exists() else pending_holdout()
    if "content_sha256" in active:
        from .storage import checked_document
        active = checked_document(active)
    _validate_active_holdout(active, project["paths"]["data"])
    return ScaffoldConfig(root, project, policy, holdout, generation, active)
