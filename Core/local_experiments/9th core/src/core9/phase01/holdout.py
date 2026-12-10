"""Eligible synthetic source snapshot -> immutable local holdout membership."""

from dataclasses import asdict, fields
from pathlib import Path
import random
import re
import unicodedata

from .contracts import (GROUPS, HoldoutBinding, HoldoutCandidate, PairRecord,
                        SourceLocator)
from .storage import (PipelineError, digest, exact_shape, integer,
                      require_workspace, text, canonical)
from .text_checks import NORMALIZATION_VERSION, pair_key


def group_counts(value):
    exact_shape(value, GROUPS, "group counts")
    for quota in value.values():
        integer(quota, "quota")
    return value


def record_from_dict(value):
    required = {f.name for f in fields(PairRecord)} - {"context"}
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - {"context"}:
        raise PipelineError("pair record: unexpected shape")
    exact_shape(value["source"], [f.name for f in fields(SourceLocator)], "source locator")
    for field in ("pair_id", "en", "vi"):
        text(value[field], field)
    if value["group"] not in GROUPS or value["data_type"] not in ("real", "ai"):
        raise PipelineError("Invalid group/data_type")
    if type(value["development_use"]) is not bool:
        raise PipelineError("development_use must be boolean")
    uses = value["permitted_uses"]
    if not isinstance(uses, (list, tuple)) or not all(isinstance(x, str) and x for x in uses):
        raise PipelineError("Invalid permitted uses")
    source = value["source"]
    for name in ("project_ref", "source_ref", "rights_evidence_ref"):
        text(source[name], name)
    integer(source["ordinal"], "source ordinal")
    if source["attribution_ref"] is not None:
        text(source["attribution_ref"], "attribution_ref")
    context = value.get("context")
    if context is not None:
        text(context, "context")
        if "\ufffd" in context or any(unicodedata.category(c) == "Cs" or
                (unicodedata.category(c) == "Cc" and c not in "\t\r\n") for c in context):
            raise PipelineError("Invalid source context")
    return PairRecord(**{**value, "permitted_uses": tuple(uses), "source": SourceLocator(**source)})


def _evidence_refs(pair):
    return [ref for ref in (pair.source.rights_evidence_ref, pair.source.attribution_ref) if ref]


def _validate_candidate(candidate):
    exact_shape(candidate.quotas, ("validation", "test"), "holdout quotas")
    text(candidate.purpose, "purpose")
    integer(candidate.seed, "seed")
    if (not isinstance(candidate.source_checkpoint_sha256, str) or
            len(candidate.source_checkpoint_sha256) != 64):
        raise PipelineError("Invalid source checkpoint binding")
    keys, ids, required = set(), set(), set()
    for split in ("validation", "test"):
        actual = dict.fromkeys(GROUPS, 0)
        group_counts(candidate.quotas[split])
        for pair in getattr(candidate, split):
            record_from_dict(asdict(pair))
            key = pair_key(asdict(pair))
            if key in keys or pair.pair_id in ids:
                raise PipelineError("Duplicate holdout membership/content")
            if (pair.data_type != "real" or split not in pair.permitted_uses or
                    candidate.purpose not in pair.permitted_uses or
                    (split == "test" and pair.development_use)):
                raise PipelineError("Ineligible holdout pair")
            keys.add(key)
            ids.add(pair.pair_id)
            actual[pair.group] += 1
            required.update(_evidence_refs(pair))
        if actual != candidate.quotas[split]:
            raise PipelineError("Holdout quota mismatch")
    if set(candidate.evidence) != required:
        raise PipelineError("Holdout must retain exactly the selected rights/credit evidence")
    for value in candidate.evidence.values():
        text(value, "rights/credit evidence")


def _accepted_source(source):
    """Kiểm identity/quyền cơ bản và exact trên projection trước cấp membership."""
    source = dict(source) if isinstance(source, dict) else source
    if isinstance(source, dict) and "source_checkpoint_sha256" in source and "content_sha256" not in source:
        raise PipelineError("Projection upstream phải có checksum local; không hạ thành fixture thường")
    if isinstance(source, dict) and "content_sha256" in source:
        expected = source.pop("content_sha256")
        if expected != digest(source):
            raise PipelineError("Source projection binding mismatch")
    required = {"schema_version", "source_project", "records", "evidence"}
    if not isinstance(source, dict) or not required <= source.keys() or source.keys() - required - {"source_checkpoint_sha256", "supplement_bindings"}:
        raise PipelineError("source snapshot: unexpected shape")
    checkpoint_sha256 = source.get("source_checkpoint_sha256", digest(source))
    if not isinstance(checkpoint_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", checkpoint_sha256):
        raise PipelineError("Invalid upstream checkpoint binding")
    if type(source["schema_version"]) is not int or source["schema_version"] != 1:
        raise PipelineError("Unsupported source snapshot")
    text(source["source_project"], "source project")
    if not isinstance(source["records"], list) or not isinstance(source["evidence"], dict):
        raise PipelineError("Invalid source records/evidence")
    # Nguồn công khai được duyệt tại Core9 giữ project/snapshot/quyền riêng,
    # không nhận là accepted thuộc checkpoint Core8 đang pin cho lock cha.
    supplements = source.get("supplement_bindings", {})
    if not isinstance(supplements, dict):
        raise PipelineError("Invalid public supplement bindings")
    for source_id, binding in supplements.items():
        text(source_id, "supplement source")
        exact_shape(binding, ("project_ref", "snapshot_sha256", "review_sha256", "rights_sha256"), "supplement binding")
        text(binding["project_ref"], "supplement project")
        for name in ("snapshot_sha256", "review_sha256", "rights_sha256"):
            if not isinstance(binding[name], str) or not re.fullmatch(r"[0-9a-f]{64}", binding[name]):
                raise PipelineError("Invalid supplement snapshot/review/rights pin")
    accepted, keys, ids = [], set(), set()
    for row in source["records"]:
        exact_shape(row, ("status", "pair"), "source row")
        if row["status"] != "accepted":
            continue
        pair = record_from_dict(row["pair"])
        project = supplements.get(pair.source.source_ref, {}).get("project_ref", source["source_project"])
        if pair.source.project_ref != project:
            raise PipelineError("Source project identity mismatch")
        if pair.data_type != "real":
            continue
        key = pair_key(asdict(pair))
        # Ambiguous aliases need a source decision; never merge rights/development flags.
        if key in keys or pair.pair_id in ids:
            raise PipelineError("Ambiguous duplicate accepted source pair/ID")
        keys.add(key)
        ids.add(pair.pair_id)
        accepted.append(pair)
    return source, accepted, checkpoint_sha256


def choose_holdout(source: dict, quotas: dict, *, seed: int, purpose: str) -> HoldoutCandidate:
    """Chọn mẫu thuần, dùng chung cho fixture và reader holdout đã được phép."""
    integer(seed, "seed")
    text(purpose, "purpose")
    exact_shape(quotas, ("validation", "test"), "holdout quotas")
    for split in quotas:
        group_counts(quotas[split])
    source, accepted, checkpoint_sha256 = _accepted_source(source)
    rng, selected = random.Random(seed), {"validation": [], "test": []}
    for group in GROUPS:
        pools = {"validation": [], "test": [], "shared": []}
        for pair in sorted(accepted, key=lambda p: p.pair_id):
            if pair.group != group or purpose not in pair.permitted_uses:
                continue
            validation = "validation" in pair.permitted_uses
            test = "test" in pair.permitted_uses and not pair.development_use
            category = "shared" if validation and test else "validation" if validation else "test" if test else None
            if category:
                pools[category].append(pair)
        for pool in pools.values():
            rng.shuffle(pool)
        v, t = quotas["validation"][group], quotas["test"][group]
        v_only, t_only, shared = (pools[x] for x in ("validation", "test", "shared"))
        v_shared, t_shared = max(0, v - len(v_only)), max(0, t - len(t_only))
        if v_shared + t_shared > len(shared):
            v_eligible, t_eligible = len(v_only) + len(shared), len(t_only) + len(shared)
            raise PipelineError(
                f"Không đủ holdout rời nhau cho group={group}; "
                f"validation(quota={v}, eligible={v_eligible}, thiếu riêng={max(0, v - v_eligible)}); "
                f"test(quota={t}, eligible={t_eligible}, thiếu riêng={max(0, t - t_eligible)}); "
                f"shared={len(shared)}, cần từ shared={v_shared + t_shared}, "
                f"thiếu chung/disjoint={v_shared + t_shared - len(shared)} "
                "(không gán cho một split)."
            )
        selected["validation"].extend(v_only[:v] + shared[:v_shared])
        selected["test"].extend(t_only[:t] + shared[v_shared:v_shared + t_shared])
    refs = {ref for pairs in selected.values() for pair in pairs for ref in _evidence_refs(pair)}
    evidence = {ref: source["evidence"].get(ref) for ref in refs}
    candidate = HoldoutCandidate(checkpoint_sha256, seed, tuple(selected["validation"]),
                                 tuple(selected["test"]), purpose, quotas, evidence)
    _validate_candidate(candidate)
    return candidate



def select_holdout(source_ref: Path, quotas: dict, *, seed: int, purpose: str,
                   workspace=None) -> HoldoutCandidate:
    ws = require_workspace(workspace)
    return choose_holdout(ws.read(source_ref), quotas, seed=seed, purpose=purpose)


def expand_holdout(source, parent, quotas, *, seed, purpose):
    """Đếm toàn bộ quota trước chọn; giữ membership cũ, chỉ lấy mẫu phần bổ sung.

    Thiếu nguồn trả candidate=None cùng báo cáo số thực; không hạ quota hoặc
    lấy một pair cho hai split. Caller kiểm pin lock cha trước khi gọi.
    """
    integer(seed, "seed")
    text(purpose, "purpose")
    exact_shape(quotas, ("validation", "test"), "expansion quotas")
    for value in quotas.values():
        group_counts(value)
    if parent is not None:
        validate_holdout(parent, HoldoutBinding(Path("parent.json"), digest(parent), NORMALIZATION_VERSION))
    source, accepted, checkpoint = _accepted_source(source)
    if parent is not None and (parent["source_checkpoint_sha256"] != checkpoint or parent["purpose"] != purpose):
        raise PipelineError("Expansion source/purpose khác binding lock cha")
    by_id = {p.pair_id: p for p in accepted}
    retained = {split: tuple(record_from_dict(p) for p in parent[split]) if parent is not None else () for split in ("validation", "test")}
    reserved = set()
    for split, pairs in retained.items():
        for pair in pairs:
            current = by_id.get(pair.pair_id)
            if (current is None or asdict(current) != asdict(pair) or
                    split not in current.permitted_uses or purpose not in current.permitted_uses or
                    (split == "test" and current.development_use)):
                raise PipelineError("Cặp lock cha không còn đủ điều kiện hoặc đổi provenance/quyền")
            reserved.add(pair.pair_id)
    available = [p for p in accepted if p.pair_id not in reserved]
    report = {"source_checkpoint_sha256": checkpoint, "parent_lock_sha256": digest(parent) if parent is not None else None,
              "quotas": quotas, "seed": seed, "sampling": "eligible-only-v1", "groups": {},
              "quota_feasible": True}
    remaining = {split: dict.fromkeys(GROUPS, 0) for split in retained}
    for group in GROUPS:
        total = {"validation": 0, "test": 0, "unique": 0}
        pools = dict(validation_only=0, test_only=0, shared=0)
        sources = {}
        for pair in accepted:
            if pair.group != group or purpose not in pair.permitted_uses:
                continue
            v = "validation" in pair.permitted_uses
            t = "test" in pair.permitted_uses and not pair.development_use
            if not (v or t):
                continue
            total["validation"] += int(v)
            total["test"] += int(t)
            total["unique"] += 1
            item = sources.setdefault(pair.source.source_ref, dict(validation=0, test=0, unique=0))
            item["validation"] += int(v)
            item["test"] += int(t)
            item["unique"] += 1
            if pair.pair_id not in reserved:
                pools["shared" if v and t else "validation_only" if v else "test_only"] += 1
        kept = {split: sum(p.group == group for p in retained[split]) for split in retained}
        need = {split: quotas[split][group] - kept[split] for split in retained}
        if any(n < 0 for n in need.values()):
            raise PipelineError("Quota mới nhỏ hơn membership cũ; không tự bỏ cặp")
        for split in retained:
            remaining[split][group] = need[split]
        eligible = {"validation": pools["validation_only"] + pools["shared"],
                    "test": pools["test_only"] + pools["shared"], "unique": sum(pools.values()), **pools}
        shortage = {split: max(0, need[split] - eligible[split]) for split in retained}
        shared_needed = max(0, need["validation"] - pools["validation_only"]) + max(0, need["test"] - pools["test_only"])
        disjoint = max(0, shared_needed - pools["shared"])
        report["quota_feasible"] &= disjoint == 0
        report["groups"][group] = {"eligible_total": total, "retained": kept, "additional_quota": need,
            "available_after_retaining": eligible, "shortfall_each_split": shortage,
            "shared_needed": shared_needed, "shortfall_disjoint": disjoint, "eligible_by_source": sources}
    if not report["quota_feasible"]:
        return report, None
    remainder = {**source, "records": [{"status": "accepted", "pair": asdict(p)} for p in available]}
    additions = choose_holdout({**remainder, "content_sha256": digest(remainder)}, remaining,
                               seed=seed, purpose=purpose)
    selected = {split: retained[split] + getattr(additions, split) for split in retained}
    refs = {ref for pairs in selected.values() for p in pairs for ref in _evidence_refs(p)}
    candidate = HoldoutCandidate(checkpoint, seed, selected["validation"], selected["test"],
                                 purpose, quotas, {ref: source["evidence"].get(ref) for ref in refs})
    _validate_candidate(candidate)
    return report, candidate


def holdout_payload(candidate: HoldoutCandidate):
    """Nội dung lock đã kiểm, chưa ghi file hoặc cấp quyền thực thi."""
    _validate_candidate(candidate)
    return {"schema_version": 1, "normalization_version": NORMALIZATION_VERSION,
            **asdict(candidate)}


def lock_holdout(candidate: HoldoutCandidate, destination: Path, *, workspace=None) -> HoldoutBinding:
    ws = require_workspace(workspace)
    payload = holdout_payload(candidate)
    with ws.writer():
        path = ws.write(destination, payload, immutable=True)
    return HoldoutBinding(path, digest(payload), NORMALIZATION_VERSION)


def read_holdout(binding: HoldoutBinding, *, workspace=None):
    ws = require_workspace(workspace)
    if binding.normalization_version != NORMALIZATION_VERSION:
        raise PipelineError("Normalization binding changed")
    # Read only local selected membership; never revisit the source checkpoint.
    value = ws.read(binding.membership_ref, checked=True)
    return validate_holdout(value, binding)


def validate_holdout(value, binding):
    """Kiểm payload lock local đã đọc/checksum, dùng được ngoài workspace xử lý."""
    if binding.normalization_version != NORMALIZATION_VERSION:
        raise PipelineError("Normalization binding changed")
    if digest(value) != binding.membership_sha256:
        raise PipelineError("Holdout binding changed; no repin")
    exact_shape(value, ("schema_version", "normalization_version", "source_checkpoint_sha256",
                        "seed", "validation", "test", "purpose", "quotas", "evidence"), "holdout lock")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1 or value["normalization_version"] != NORMALIZATION_VERSION:
        raise PipelineError("Unsupported holdout lock")
    candidate = HoldoutCandidate(value["source_checkpoint_sha256"], value["seed"],
                                 tuple(record_from_dict(p) for p in value["validation"]),
                                 tuple(record_from_dict(p) for p in value["test"]),
                                 value["purpose"], value["quotas"], value["evidence"])
    _validate_candidate(candidate)
    return value


def refresh_holdout_evidence(source, locked, binding):
    """Bổ sung credit từ projection đã pin, giữ nguyên mọi record/split; không chọn mẫu."""
    locked = validate_holdout(locked, binding)
    projection, accepted, checkpoint = _accepted_source(source)
    if checkpoint != locked["source_checkpoint_sha256"]:
        raise PipelineError("Không đổi checkpoint khi cập nhật credit")
    by_id = {pair.pair_id: asdict(pair) for pair in accepted}
    required = set()
    for split in ("validation", "test"):
        for pair in locked[split]:
            if pair["pair_id"] not in by_id or canonical(pair) != canonical(by_id[pair["pair_id"]]):
                raise PipelineError("Cập nhật credit không được đổi membership/record/split")
            rights = pair["source"]["rights_evidence_ref"]
            if projection["evidence"].get(rights) != locked["evidence"][rights]:
                raise PipelineError("Cập nhật credit không được đổi bằng chứng quyền")
            required.update(_evidence_refs(record_from_dict(pair)))
    if any(ref not in projection["evidence"] for ref in required):
        raise PipelineError("Thiếu selected evidence khi cập nhật credit")
    updated = {**locked, "evidence": {ref: projection["evidence"][ref] for ref in required}}
    validate_holdout(updated, HoldoutBinding(binding.membership_ref, digest(updated), NORMALIZATION_VERSION))
    return updated
