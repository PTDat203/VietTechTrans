"""Mapping accepted Core8 v3/checkpoint v4 dùng chung cho wrapper và reader.

Không import core8, không mở raw hay tự suy quyền từ Markdown. Mục đích và
credit phải được caller cung cấp rõ, gắn đúng checkpoint và rights block.
"""

from dataclasses import asdict
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from types import SimpleNamespace

from .contracts import GROUPS, PairRecord, SourceLocator
from .holdout import record_from_dict
from .storage import (PipelineError, canonical, digest, exact_shape, integer,
                      require_workspace, text)
from .text_checks import pair_key, validate_text, is_bare_url_or_email_pair
from .audit import audit_before


def clean_accepted_records(records, references, *, groups, normalize=False):
    """Kiểm cơ học/exact nguồn real đã map; giữ nhãn/provenance.

    Accepted8th mặc định phải bất biến. normalize=True chỉ dành cho nguồn
    công khai mới trước khi chốt clean, dùng cùng normalizer bảo toàn literal.
    """
    if type(normalize) is not bool:
        raise PipelineError("Normalization mode must be explicit boolean")
    if not groups or any(g not in GROUPS for g in groups):
        raise PipelineError("Group nhập accepted không hợp lệ")
    pairs = [record_from_dict(row["pair"]) for row in records]
    if any(p.data_type != "real" or p.group not in groups for p in pairs):
        raise PipelineError("Import chỉ nhận real thuộc group đã giao")
    before = audit_before(SimpleNamespace(pairs=pairs))
    reference_keys = {pair_key(row["pair"]) for row in references}
    if len(reference_keys) != len(references):
        raise PipelineError("Nguồn tham chiếu có alias trùng; không gộp quyền/development")
    seen, kept, normalized_count = set(), [], 0
    removed = dict(mechanical=0, duplicate_reference=0, duplicate_import=0, bare_url_email=0)
    for pair in pairs:
        value = asdict(pair)
        try:
            validate_text(pair.en)
            validate_text(pair.vi)
        except PipelineError:
            removed["mechanical"] += 1
            continue
        key = pair_key(value)
        if key != (pair.en, pair.vi):
            if not normalize:
                raise PipelineError("Accepted không bất biến; không sửa text để nhập")
            value["en"], value["vi"] = key
            normalized_count += 1
        if key in reference_keys:
            removed["duplicate_reference"] += 1
        elif key in seen:
            removed["duplicate_import"] += 1
        else:
            seen.add(key)
            if is_bare_url_or_email_pair(value):
                removed["bare_url_email"] += 1
            else:
                kept.append({"status": "accepted", "pair": value})
    after = {"input_pairs": len(records), "removed": removed, "kept": len(kept),
             "accounted_pairs": sum(removed.values()) + len(kept)}
    if normalize:
        after["normalized_pairs"] = normalized_count
    if after["input_pairs"] != after["accounted_pairs"]:
        raise PipelineError("Đối soát nhập accepted lệch")
    return kept, {"before": before, "after": after}

USES = {"train", "validation", "test", "glossary"}
HASH = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


def _hash(value, label):
    if not isinstance(value, str) or not HASH.fullmatch(value):
        raise PipelineError(f"{label}: SHA-256 không hợp lệ")
    return value


def _uses(value, allowed, label, *, nonempty=False):
    if (not isinstance(value, list) or (nonempty and not value) or
            any(not isinstance(v, str) or v not in allowed for v in value) or
            len(set(value)) != len(value)):
        raise PipelineError(f"{label}: quyền sử dụng không hợp lệ")
    return set(value)


def _relative_ref(value, label, *, raw=False):
    text(value, label)
    path = PurePosixPath(value.replace("\\", "/"))
    if not path.parts or path.is_absolute() or PureWindowsPath(value).drive or ".." in path.parts:
        raise PipelineError(f"{label}: đường tham chiếu phải ở trong source project")
    if raw and (path.parts[:2] != ("data", "raw") or len(path.parts) < 3):
        raise PipelineError("Locator raw phải nằm dưới data/raw")
    return value


def _rights_block(document, source_id):
    text(document, "rights document")
    lines = document.removeprefix("\ufeff").splitlines()
    start, stop = f"<!-- core8-source:{source_id} -->", f"<!-- /core8-source:{source_id} -->"
    if lines.count(start) != 1 or lines.count(stop) != 1 or lines.index(start) >= lines.index(stop):
        raise PipelineError("Thiếu/lặp/đảo thứ tự block quyền của source")
    body = lines[lines.index(start) + 1:lines.index(stop)]
    if any(line.startswith(("<!-- core8-source:", "<!-- /core8-source:")) for line in body):
        raise PipelineError("Block quyền lồng nhau")
    evidence = "\n".join(body)
    text(evidence, "rights block")
    return evidence


def _source_metadata(source_id, entry, documents):
    exact_shape(entry, ("source", "inventory"), "source entry")
    source, inventory = entry["source"], entry["inventory"]
    required = {"source_id", "path", "snapshot_sha256", "format", "mapping", "rights"}
    optional = {"normalization", "context_field", "literal_fields", "development_use"}
    if not isinstance(source, dict) or not required <= source.keys() or source.keys() - required - optional:
        raise PipelineError("Source metadata không đúng schema đã đối chiếu")
    if source["source_id"] != source_id or not ID.fullmatch(source_id) or source["format"] != "jsonl":
        raise PipelineError("Source identity/format không hợp lệ")
    _relative_ref(source["path"], "source path", raw=True)
    _hash(source["snapshot_sha256"], "source snapshot")
    exact_shape(source["mapping"], ("en", "vi"), "source mapping")
    for field in source["mapping"].values():
        text(field, "mapping field")
    if source["mapping"]["en"] == source["mapping"]["vi"]:
        raise PipelineError("Hai vế mapping không độc lập")
    exact_shape(source["rights"], ("evidence_ref", "permitted_uses"), "source rights")
    _relative_ref(source["rights"]["evidence_ref"], "rights evidence ref")
    _uses(source["rights"]["permitted_uses"], USES, "source permitted uses", nonempty=True)
    if type(source.get("development_use", False)) is not bool:
        raise PipelineError("Source development_use phải là boolean")
    if "context_field" in source:
        text(source["context_field"], "context field")
    literal_fields = source.get("literal_fields", {})
    if not isinstance(literal_fields, dict) or literal_fields.keys() - {"en", "vi"}:
        raise PipelineError("Literal fields không hợp lệ")
    for field in literal_fields.values():
        text(field, "literal field")
    policy = source.get("normalization", {})
    if not isinstance(policy, dict) or policy.keys() - {"outer_trim", "allowed_controls", "allowed_format_characters"}:
        raise PipelineError("Source normalization không được hỗ trợ")
    if "outer_trim" in policy and type(policy["outer_trim"]) is not bool:
        raise PipelineError("outer_trim phải là boolean")
    for key in ("allowed_controls", "allowed_format_characters"):
        if key in policy and (not isinstance(policy[key], list) or
                              any(not isinstance(c, str) or len(c) != 1 for c in policy[key])):
            raise PipelineError("Source normalization characters không hợp lệ")
    exact_shape(inventory, ("source_id", "raw_units", "bytes", "snapshot_sha256",
                            "source_sha256", "rights_sha256"), "source inventory")
    integer(inventory["raw_units"], "raw_units")
    integer(inventory["bytes"], "source bytes")
    for key in ("snapshot_sha256", "source_sha256", "rights_sha256"):
        _hash(inventory[key], key)
    if (inventory["source_id"] != source_id or inventory["snapshot_sha256"] != source["snapshot_sha256"] or
            inventory["source_sha256"] != digest(source)):
        raise PipelineError("Source metadata/inventory binding không khớp")
    evidence_ref = source["rights"]["evidence_ref"]
    if evidence_ref not in documents:
        raise PipelineError("Thiếu document quyền đã cung cấp")
    block = _rights_block(documents[evidence_ref], source_id)
    if inventory["rights_sha256"] != digest({"source_id": source_id, "evidence": block}):
        raise PipelineError("Rights block binding không khớp")
    return source, inventory, block


def _accepted_record(identity, value):
    required = {"pair_id", "en", "vi", "source_ref", "ordinal", "data_type",
                "permitted_uses", "development_use", "coverage_stratum"}
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - {"context"}:
        raise PipelineError("Accepted record không đúng schema v3")
    _hash(identity, "accepted key")
    if value["pair_id"] != identity:
        raise PipelineError("Accepted key/pair_id không khớp")
    for key in ("en", "vi"):
        text(value[key], key)
    if identity != digest(["exact-pair-v2", value["en"], value["vi"]]):
        raise PipelineError("pair_id không khớp actual EN/VI")
    if (not isinstance(value["source_ref"], str) or not ID.fullmatch(value["source_ref"]) or
            value["data_type"] not in ("real", "ai") or value["coverage_stratum"] not in GROUPS):
        raise PipelineError("Accepted source/data_type/group không hợp lệ")
    integer(value["ordinal"], "accepted ordinal")
    _uses(value["permitted_uses"], USES, "accepted permitted uses", nonempty=True)
    if type(value["development_use"]) is not bool:
        raise PipelineError("Accepted development_use phải có boolean rõ ràng")
    if "context" in value:
        text(value["context"], "accepted context")


def bound_checkpoint(checkpoint, *, source_project, checkpoint_sha256):
    """Kiểm identity/hash/version của checkpoint đã được caller chỉ định."""
    text(source_project, "source project")
    _hash(checkpoint_sha256, "checkpoint pin")
    exact_shape(checkpoint, ("project", "sha256", "payload"), "Core8 checkpoint")
    payload = checkpoint["payload"]
    if checkpoint["project"] != source_project or checkpoint["sha256"] != checkpoint_sha256 or digest(payload) != checkpoint_sha256:
        raise PipelineError("Checkpoint project/content/pin không khớp; không repin")
    if (not isinstance(payload, dict) or type(payload.get("schema_version")) is not int or
            payload["schema_version"] != 4):
        raise PipelineError("Chỉ hỗ trợ checkpoint Core8 schema_version=4")
    integer(payload.get("revision"), "checkpoint revision")
    for key in ("accepted", "sources", "exact"):
        if not isinstance(payload.get(key), dict):
            raise PipelineError(f"Checkpoint thiếu map {key}")
    return payload


def bound_use_scope(scope, *, source_project, checkpoint_sha256):
    """Kiểm binding metadata sử dụng trước khi reader mở evidence nguồn."""
    exact_shape(scope, ("source_project", "checkpoint_sha256", "sources"), "use scope")
    if scope["source_project"] != source_project or scope["checkpoint_sha256"] != checkpoint_sha256:
        raise PipelineError("Use scope gắn sai checkpoint/project")
    if not isinstance(scope["sources"], dict):
        raise PipelineError("Use scope sources phải là map")


def project_accepted(checkpoint, scope, documents, *, source_project,
                     checkpoint_sha256, purpose, source_ids=None, groups=None):
    """Mapping thuần; giới hạn nguồn/group được giao, không đổi nhãn hoặc pin."""
    text(purpose, "purpose")
    if purpose in USES:
        raise PipelineError("Mục đích phải phân biệt với tên split/quyền Core8")
    payload = bound_checkpoint(checkpoint, source_project=source_project, checkpoint_sha256=checkpoint_sha256)
    bound_use_scope(scope, source_project=source_project, checkpoint_sha256=checkpoint_sha256)
    if not isinstance(documents, dict):
        raise PipelineError("Documents phải là map")
    if source_ids is not None:
        if not isinstance(source_ids, (list, tuple)) or not source_ids or any(not isinstance(s, str) or not ID.fullmatch(s) for s in source_ids) or len(set(source_ids)) != len(source_ids):
            raise PipelineError("Source scope phải là danh sách ID riêng biệt, không rỗng")
        if any(s not in payload["sources"] for s in source_ids):
            raise PipelineError("Source scope không có trong checkpoint đã pin")
    if groups is not None and (not isinstance(groups, (list, tuple)) or not groups or
            any(g not in GROUPS for g in groups) or len(set(groups)) != len(groups)):
        raise PipelineError("Group scope không hợp lệ")
    records, evidence, checked_sources = [], {}, {}
    for identity, value in sorted(payload["accepted"].items()):
        if source_ids is not None and isinstance(value, dict) and value.get("source_ref") not in source_ids:
            continue
        if groups is not None and isinstance(value, dict) and value.get("coverage_stratum") not in groups:
            continue
        _accepted_record(identity, value)
        if value["data_type"] != "real":
            continue
        source_id = value["source_ref"]
        if source_id not in checked_sources:
            if source_id not in payload["sources"] or source_id not in scope["sources"]:
                raise PipelineError("Thiếu source metadata hoặc mapping mục đích/credit rõ ràng")
            source, inventory, block = _source_metadata(source_id, payload["sources"][source_id], documents)
            use = scope["sources"][source_id]
            exact_shape(use, ("purposes", "splits", "rights_sha256", "credit"), "source use scope")
            if (not isinstance(use["purposes"], list) or any(not isinstance(p, str) or not p.strip() or p in USES for p in use["purposes"]) or
                    len(set(use["purposes"])) != len(use["purposes"])):
                raise PipelineError("Mục đích sử dụng phải được chỉ rõ, không suy từ accepted")
            _uses(use["splits"], {"validation", "test"}, "scope splits")
            if use["rights_sha256"] != inventory["rights_sha256"]:
                raise PipelineError("Use scope gắn sai rights block")
            credit = use["credit"]
            if not isinstance(credit, dict) or set(credit) not in ({"source_block"}, {"by_pair"}):
                raise PipelineError("Credit phải chỉ rõ block nguồn hoặc nội dung từng pair")
            if "source_block" in credit and credit["source_block"] is not True:
                raise PipelineError("Không được mặc định block quyền đã đủ credit")
            if "by_pair" in credit:
                if not isinstance(credit["by_pair"], dict):
                    raise PipelineError("Credit by_pair phải là map")
                for pair_id, content in credit["by_pair"].items():
                    if (pair_id not in payload["accepted"] or not isinstance(payload["accepted"][pair_id], dict) or
                            payload["accepted"][pair_id].get("source_ref") != source_id):
                        raise PipelineError("Credit gắn sai pair/source")
                    text(content, "pair credit")
            rights_ref = f"core8-rights:{source_id}"
            evidence[rights_ref] = canonical({"source_project": source_project, "checkpoint_sha256": checkpoint_sha256,
                "revision": payload["revision"], "source": source, "inventory": inventory, "rights_block": block,
                "purpose_scope": {k: use[k] for k in ("purposes", "splits", "rights_sha256")},
                "credit_mode": "source_block" if "source_block" in credit else "by_pair"}).decode("utf-8")
            checked_sources[source_id] = source, inventory, use, rights_ref
        source, inventory, use, rights_ref = checked_sources[source_id]
        if (set(value["permitted_uses"]) != set(source["rights"]["permitted_uses"]) or
                value["ordinal"] >= inventory["raw_units"] or
                (source.get("development_use", False) and not value["development_use"])):
            raise PipelineError("Accepted rights/locator/development mâu thuẫn với source đã pin")
        indexed = payload["exact"].get(identity)
        if indexed is not None:
            exact_shape(indexed, ("en", "vi", "development_use"), "source exact entry")
            if (type(indexed["development_use"]) is not bool or indexed["en"] != value["en"] or
                    indexed["vi"] != value["vi"] or indexed["development_use"] != value["development_use"]):
                raise PipelineError("Accepted/exact actual text hoặc development không khớp")
        # Accepted đã normalize ở Core8. Không dựng lại spans từ raw hoặc sửa text để nhập.
        try:
            normalized = pair_key(value)
        except PipelineError as error:
            raise PipelineError("Không có đủ metadata literal để map accepted an toàn; không đọc lại raw") from error
        if normalized != (value["en"], value["vi"]):
            raise PipelineError("Text accepted không bất biến với normalizer Core9; thiếu mapping literal an toàn")
        uses = sorted(set(value["permitted_uses"]) & set(use["splits"]))
        if purpose in use["purposes"]:
            uses.append(purpose)
        attribution_ref = None
        if "by_pair" in use["credit"]:
            if identity not in use["credit"]["by_pair"]:
                raise PipelineError("Thiếu credit từng pair theo scope đã khai báo")
            attribution_ref = f"core8-credit:{identity}"
            evidence[attribution_ref] = use["credit"]["by_pair"][identity]
        pair = PairRecord(identity, value["en"], value["vi"], value["coverage_stratum"], "real",
            value["development_use"], tuple(uses), SourceLocator(source_project, source_id,
            value["ordinal"], rights_ref, attribution_ref), value.get("context"))
        record_from_dict(asdict(pair))
        records.append({"status": "accepted", "pair": asdict(pair)})
    return {"schema_version": 1, "source_project": source_project,
        "source_checkpoint_sha256": checkpoint_sha256, "records": records, "evidence": evidence}


def adapt_accepted_source(checkpoint_ref: Path, scope_ref: Path, documents_ref: Path,
                           destination: Path, *, source_project: str,
                           checkpoint_sha256: str, purpose: str, workspace=None) -> Path:
    """Wrapper fixture giữ nguyên giới hạn SyntheticWorkspace; không đọc nguồn thật."""
    ws = require_workspace(workspace)
    inputs = {ws.path(ref) for ref in (checkpoint_ref, scope_ref, documents_ref)}
    if ws.path(destination) in inputs:
        raise PipelineError("Không ghi đè input adapter")
    with ws.writer():
        value = project_accepted(ws.read(checkpoint_ref), ws.read(scope_ref), ws.read(documents_ref),
                                 source_project=source_project, checkpoint_sha256=checkpoint_sha256,
                                 purpose=purpose)
        return ws.write(destination, value, immutable=True)
