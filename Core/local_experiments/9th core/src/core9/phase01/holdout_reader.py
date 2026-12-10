"""Đường holdout có phạm vi cố định; chỉ thực thi khi được giao rõ ràng.

Không thay SyntheticWorkspace. Nguồn chỉ đọc checkpoint/evidence đã chỉ định;
đích chỉ projection/lock local. Muốn thực thi cần lời gọi execute=True, action
holdout được phép và đủ thông số, trước mọi I/O dữ liệu nguồn/đích.
"""

import json
import hashlib
from pathlib import Path
import stat

from .accepted_source import bound_checkpoint, bound_use_scope, project_accepted
from .configuration import holdout_readiness, load_scaffold, local_ref
from .contracts import HoldoutBinding
from .holdout import choose_holdout, expand_holdout, holdout_payload, record_from_dict, validate_holdout
from .storage import (PipelineError, atomic_document, check_existing_document,
                      canonical, checked_document, digest, exact_shape, exclusive_writer, text, unique_object)
from .text_checks import NORMALIZATION_VERSION, is_bare_url_or_email_pair, pair_key


def inspect_holdout_plan(project_root):
    """Chỉ đọc config local; không kiểm existence/hash của checkpoint/evidence."""
    return holdout_readiness(load_scaffold(project_root, allow_holdout_action=True))


def _no_reparse(path):
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PipelineError("Không đi qua symlink/junction/reparse point")


def _safe_path(root, ref, *, prefix):
    relative = local_ref(ref, "holdout ref", prefix=prefix)
    root = Path(root).absolute()
    candidate = root / relative
    _no_reparse(candidate)
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise PipelineError("Đường holdout thoát root được chỉ định")
    return resolved


def _invalid_constant(value):
    raise ValueError(f"JSON constant không hợp lệ: {value}")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object,
                      parse_constant=_invalid_constant)


def _merge_supplement(projection, clean, scope, credit, *, checkpoint, documents, purpose, entry):
    """Đối chiếu artifact real với accepted đã pin; không đổi scope/pin hoặc lấy mẫu."""
    if "groups" in entry:
        return _merge_accepted_supplement(projection, clean, scope, credit,
            checkpoint=checkpoint, documents=documents, purpose=purpose, entry=entry)
    source_id, group = entry["source_id"], entry["group"]
    if not isinstance(scope, dict) or set(scope.get("sources", {})) != {source_id}:
        raise PipelineError("Supplement scope phải chỉ đúng nguồn đã giao")
    expected = project_accepted(checkpoint, scope, documents, source_project=projection["source_project"],
        checkpoint_sha256=projection["source_checkpoint_sha256"], purpose=purpose,
        source_ids=[source_id], groups=[group])
    exact_shape(clean, expected.keys(), "supplement projection")
    for key in ("schema_version", "source_project", "source_checkpoint_sha256"):
        if clean[key] != expected[key]:
            raise PipelineError("Supplement project/checkpoint/version binding không khớp")
    exact_shape(credit, ("download_metadata", "COPYING", "README.upstream.md", "copyright_header"), "supplement credit")
    for key in ("COPYING", "README.upstream.md", "copyright_header"):
        text(credit[key], key)
    if not isinstance(credit["download_metadata"], dict):
        raise PipelineError("Supplement thiếu download metadata credit")
    files = credit["download_metadata"].get("files", [])
    if not isinstance(files, list) or any(not isinstance(f, dict) for f in files):
        raise PipelineError("Supplement license files metadata sai contract")
    for field, upstream in (("COPYING", "COPYING"), ("README.upstream.md", "po/README.md")):
        matches = [f for f in files if f.get("path") == upstream]
        if len(matches) != 1 or hashlib.sha256(credit[field].encode("utf-8")).hexdigest() != matches[0].get("sha256"):
            raise PipelineError("Supplement license/README không khớp credit metadata")
    credit_ref = "git-translation-credit"
    if canonical(clean["evidence"]) != canonical({**expected["evidence"], credit_ref: credit["copyright_header"]}):
        raise PipelineError("Supplement rights/credit evidence không khớp nguồn đã pin")
    originals = {r["pair"]["pair_id"]: r for r in expected["records"]}
    keys = {pair_key(r["pair"]) for r in projection["records"]}
    ids = {r["pair"]["pair_id"] for r in projection["records"]}
    merged = {**projection, "records": list(projection["records"]), "evidence": dict(projection["evidence"])}
    if not isinstance(clean["records"], list):
        raise PipelineError("Supplement records phải là danh sách")
    for row in clean["records"]:
        exact_shape(row, ("status", "pair"), "supplement row")
        pair = row["pair"]
        record_from_dict(pair)
        original = originals.get(pair["pair_id"])
        if original is None:
            raise PipelineError("Supplement pair nằm ngoài accepted/source/group được giao")
        expected_pair = {**original["pair"], "source": {**original["pair"]["source"], "attribution_ref": credit_ref}}
        if canonical(row) != canonical({"status": "accepted", "pair": expected_pair}):
            raise PipelineError("Supplement text/group/rights/locator/development đã thay đổi")
        key = pair_key(pair)
        if key != (pair["en"], pair["vi"]) or is_bare_url_or_email_pair(pair):
            raise PipelineError("Supplement chưa đạt normalization/literal/URL-email")
        if key in keys or pair["pair_id"] in ids:
            raise PipelineError("Trùng pair/ID trong hoặc giữa nguồn holdout; không gộp quyền")
        keys.add(key)
        ids.add(pair["pair_id"])
        merged["records"].append(row)
    evidence = {**clean["evidence"], credit_ref: canonical({**credit, "supplement_bindings": entry}).decode("utf-8")}
    for ref, value in evidence.items():
        if ref in merged["evidence"] and merged["evidence"][ref] != value:
            raise PipelineError("Supplement evidence ref xung đột")
        merged["evidence"][ref] = value
    return merged


def _merge_accepted_supplement(projection, clean, scope, credit, *, checkpoint, documents, purpose, entry):
    """Nguồn real nhiều group, credit chung hoặc từng pair; không suy thêm quyền."""
    sid = entry["source_id"]
    if set(scope.get("sources", {})) != {sid}:
        raise PipelineError("Supplement scope phải chỉ đúng nguồn được giao")
    expected = project_accepted(checkpoint, scope, documents, source_project=projection["source_project"],
        checkpoint_sha256=projection["source_checkpoint_sha256"], purpose=purpose,
        source_ids=[sid], groups=entry["groups"])
    exact_shape(clean, expected.keys(), "accepted supplement")
    exact_shape(credit, ("source_id", "documents", "copyright_header", "upstream_metadata", "notice"), "source credit")
    if credit["source_id"] != sid or not isinstance(credit["documents"], dict) or not credit["documents"]:
        raise PipelineError("Credit source/documents sai")
    text(credit["notice"], "transform notice")
    text(credit["copyright_header"], "copyright header")
    metadata = credit["upstream_metadata"]
    rights = json.loads(expected["evidence"][f"core8-rights:{sid}"])["rights_block"]
    for name, document in credit["documents"].items():
        exact_shape(document, ("sha256", "text"), "credit document")
        actual = hashlib.sha256(document["text"].encode("utf-8")).hexdigest()
        if document["sha256"] != actual:
            raise PipelineError("Credit document checksum sai")
        if metadata is None:
            if name != "_about.txt" or actual not in rights:
                raise PipelineError("Credit document chưa bind rights block")
        else:
            if not isinstance(metadata, dict):
                raise PipelineError("Upstream metadata sai")
            files = metadata.get("files", metadata.get("notices_reused_locally", {}))
            if not isinstance(files, dict) or files.get(name, {}).get("sha256") != actual:
                raise PipelineError("Credit không khớp metadata nguồn")
    ref = f"core9-source-credit:{sid}"
    expected_evidence = {**expected["evidence"], ref: canonical(credit).decode("utf-8")}
    if canonical(clean["evidence"]) != canonical(expected_evidence):
        raise PipelineError("Credit/rights supplement không khớp adapter")
    for key in ("schema_version", "source_project", "source_checkpoint_sha256"):
        if clean[key] != expected[key]:
            raise PipelineError("Supplement project/checkpoint/version sai")
    originals = {r["pair"]["pair_id"]: r["pair"] for r in expected["records"]}
    keys = {pair_key(r["pair"]) for r in projection["records"]}
    ids = {r["pair"]["pair_id"] for r in projection["records"]}
    merged = {**projection, "records": list(projection["records"]), "evidence": dict(projection["evidence"])}
    for row in clean["records"]:
        exact_shape(row, ("status", "pair"), "source row")
        pair = row["pair"]
        record_from_dict(pair)
        original = originals.get(pair["pair_id"])
        if original is None:
            raise PipelineError("Supplement ngoài accepted/source/groups đã giao")
        wanted = {**original, "source": {**original["source"],
            "attribution_ref": original["source"]["attribution_ref"] or ref}}
        if canonical(row) != canonical({"status": "accepted", "pair": wanted}):
            raise PipelineError("Supplement đổi text/group/rights/context/locator")
        key = pair_key(pair)
        if key != (pair["en"], pair["vi"]) or is_bare_url_or_email_pair(pair):
            raise PipelineError("Supplement chưa đạt literal/NFC/URL-email")
        if key in keys or pair["pair_id"] in ids:
            raise PipelineError("Trùng pair/ID giữa nguồn; không gộp alias/quyền")
        keys.add(key); ids.add(pair["pair_id"])
        merged["records"].append(row)
    evidence = dict(expected_evidence)
    full_credit = {**credit, "supplement_bindings": entry}
    evidence[ref] = canonical(full_credit).decode("utf-8")
    for pair in originals.values():
        attribution = pair["source"]["attribution_ref"]
        if attribution:
            evidence[attribution] = canonical({"attribution": evidence[attribution],
                "source_credit": full_credit}).decode("utf-8")
    for key, value in evidence.items():
        if key in merged["evidence"] and merged["evidence"][key] != value:
            raise PipelineError("Evidence nguồn xung đột")
        merged["evidence"][key] = value
    return merged


def _source_projection(config):
    """Reader nội bộ, caller phải kiểm execute/action/readiness trước I/O."""
    plan = config.holdout
    project = config.root
    source_root = project.parent / "8th core"
    _no_reparse(source_root)
    source_root = source_root.resolve()
    output_area = str(Path(config.project["paths"]["data"]) / "holdout").replace("\\", "/")
    checkpoint_path = _safe_path(source_root, plan["accepted_registry_ref"], prefix="artifacts/phase01/registry")
    scope_path = _safe_path(project, plan["use_scope_ref"], prefix=output_area)
    checkpoint = _read_json(checkpoint_path)
    payload = bound_checkpoint(checkpoint, source_project=str(source_root), checkpoint_sha256=plan["checkpoint_sha256"])
    scope = _read_json(scope_path)
    bound_use_scope(scope, source_project=str(source_root), checkpoint_sha256=plan["checkpoint_sha256"])
    allowed_refs = {local_ref(ref, "evidence whitelist", prefix="data") for ref in plan["evidence_refs"]}
    needed = {}
    for source_id in plan["source_ids"]:
        entry = payload["sources"].get(source_id)
        if not isinstance(entry, dict) or not isinstance(entry.get("source"), dict):
            raise PipelineError("Source được giao không có metadata trong checkpoint")
        rights = entry["source"].get("rights")
        if not isinstance(rights, dict):
            raise PipelineError("Source được giao thiếu rights ref")
        original_ref = rights.get("evidence_ref")
        ref = local_ref(original_ref, "source evidence", prefix="data")
        if ref not in allowed_refs:
            raise PipelineError("Evidence source cần dùng nằm ngoài whitelist đã chỉ định")
        needed[original_ref] = _safe_path(source_root, ref, prefix="data")
    # Chỉ mở refs cần cho source_ids; không quét thư mục hoặc đọc raw/jobs/cache.
    texts = {}
    documents = {}
    for ref, path in needed.items():
        if path not in texts:
            texts[path] = path.read_text(encoding="utf-8-sig")
        documents[ref] = texts[path]
    projection = project_accepted(checkpoint, scope, documents, source_project=str(source_root),
        checkpoint_sha256=plan["checkpoint_sha256"], purpose=plan["purpose"], source_ids=plan["source_ids"])
    for entry in plan.get("supplements", []):
        artifacts = {}
        for name in ("clean", "scope", "credit"):
            path = _safe_path(project, entry[name + "_ref"], prefix=f"{config.project['paths']['data']}/sources/{entry['source_id']}")
            raw = _read_json(path)
            if not isinstance(raw, dict) or raw.get("content_sha256") != entry[name + "_sha256"]:
                raise PipelineError("Supplement checksum khác pin đã giao; không repin")
            artifacts[name] = checked_document(raw)
        projection = _merge_supplement(projection, **artifacts, checkpoint=checkpoint,
            documents=documents, purpose=plan["purpose"], entry=entry)
    return projection


def _holdout_config(project_root, execute):
    if execute is not True:
        raise PipelineError("Chưa yêu cầu thực thi holdout; chưa đọc nguồn hoặc ghi output")
    config = load_scaffold(project_root, allow_holdout_action=True)
    if config.project["actions"]["holdout"] is not True:
        raise PipelineError("Action holdout đang đóng; chưa đọc nguồn hoặc ghi output")
    readiness = holdout_readiness(config)
    if not readiness["parameters_ready"]:
        raise PipelineError("Chưa đủ thông số holdout: " + ", ".join(readiness["missing"]))
    return config


def prepare_holdout(project_root, *, execute=False) -> HoldoutBinding:
    """Đọc đúng scope rồi chọn/khóa; không gọi AI hoặc tự mở action/config."""
    config = _holdout_config(project_root, execute)
    if "expansion" in config.holdout:
        raise PipelineError("Có phiên mở rộng; dùng prepare_holdout_expansion, không ghi lại lock cũ")
    plan, project = config.holdout, config.root
    output_area = str(Path(config.project["paths"]["data"]) / "holdout").replace("\\", "/")
    projection_path = _safe_path(project, plan["projection_ref"], prefix=output_area)
    lock_path = _safe_path(project, plan["locked_membership_ref"], prefix=output_area)
    projection = _source_projection(config)
    quotas = {split: config.policy["targets"][split] for split in ("validation", "test")}
    candidate = choose_holdout({**projection, "content_sha256": digest(projection)}, quotas,
                               seed=plan["seed"], purpose=plan["purpose"])
    membership = holdout_payload(candidate)
    # Chỉ bắt đầu ghi sau khi mapping, eligibility và quota đã đạt.
    writer_path = _safe_path(project, output_area + "/.holdout-writer", prefix=output_area)
    writer_path.parent.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(writer_path):
        # Kiểm cả hai output trước khi ghi, không đè artifact khác/repin lịch sử.
        for path, value in ((projection_path, projection), (lock_path, membership)):
            _no_reparse(path)
            check_existing_document(path, value)
        atomic_document(projection_path, projection, immutable=True)
        atomic_document(lock_path, membership, immutable=True)
    return HoldoutBinding(lock_path, digest(membership), NORMALIZATION_VERSION)


def prepare_holdout_expansion(project_root, *, execute=False):
    """Phiên riêng: thống kê trước chọn, không ghi đè lock/projection/scope cũ."""
    config = _holdout_config(project_root, execute)
    plan, project = config.holdout, config.root
    expansion = plan.get("expansion")
    if expansion is None:
        raise PipelineError("Chưa có đường dẫn/pin phiên mở rộng")
    area = f"{config.project['paths']['data']}/holdout"
    parent_path = _safe_path(project, plan["locked_membership_ref"], prefix=area)
    parent_binding = HoldoutBinding(parent_path, expansion["parent_lock_sha256"], NORMALIZATION_VERSION)
    parent = validate_holdout(checked_document(_read_json(parent_path)), parent_binding)
    projection_path = _safe_path(project, expansion["projection_ref"], prefix=area)
    lock_path = _safe_path(project, expansion["locked_membership_ref"], prefix=area)
    report_path = _safe_path(project, expansion["report_ref"], prefix=area)
    projection = _source_projection(config)
    quotas = {split: config.policy["targets"][split] for split in ("validation", "test")}
    report, candidate = expand_holdout({**projection, "content_sha256": digest(projection)}, parent, quotas,
                                      seed=plan["seed"], purpose=plan["purpose"])
    report["projection_sha256"] = digest(projection)
    report["source_ids"] = plan["source_ids"] + [e["source_id"] for e in plan.get("supplements", [])]
    writer = _safe_path(project, area + "/.holdout-writer", prefix=area)
    writer.parent.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(writer):
        _no_reparse(report_path)
        check_existing_document(report_path, report)
        atomic_document(report_path, report, immutable=True)
        if candidate is None:
            return {"quota_feasible": False, "eligibility_report_ref": str(report_path),
                    "projection_ref": None, "lock_ref": None, "binding": None, "report": report}
        membership = holdout_payload(candidate)
        for path, value in ((projection_path, projection), (lock_path, membership)):
            _no_reparse(path)
            check_existing_document(path, value)
        atomic_document(projection_path, projection, immutable=True)
        atomic_document(lock_path, membership, immutable=True)
    return {"quota_feasible": True, "eligibility_report_ref": str(report_path),
            "projection_ref": str(projection_path), "lock_ref": str(lock_path),
            "binding": {"membership_sha256": digest(membership), "normalization_version": NORMALIZATION_VERSION},
            "report": report}
