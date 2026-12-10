"""Nhận glossary từng clean batch, chỉ thêm mục mới vào gói phiên bản tuần tự."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from .configuration import load_scaffold, local_ref
from .glossary import _validate_definition
from .glossary_batches import ENTRY_TEMPLATE, GLOSSARY_SCHEMA_VERSION, load_batch_settings
from .glossary_files import read_finalized_train
from .holdout_reader import _safe_path
from .storage import (PipelineError, atomic_document, canonical, checked_document, digest,
                      exact_shape, exclusive_writer, immutable_bytes, integer, text, unique_object)
from .text_checks import validate_text


MAX_RESPONSE_BYTES = 1048576


def _json(raw):
    def invalid_constant(value):
        raise PipelineError("JSON constant không hợp lệ: " + value)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=invalid_constant)
    except RecursionError as error:
        raise PipelineError("JSON glossary lồng quá sâu") from error


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def term_key(language, term):
    """Không bỏ dấu/ký hiệu kỹ thuật hoặc gộp từ đồng nghĩa."""
    return language, " ".join(unicodedata.normalize("NFC", term).casefold().split())


def _path(ctx, relative):
    scope = ctx['session'] if relative == '.writer' else ctx.get('storage_ref', ctx['session'])
    return _safe_path(ctx["root"], f"{scope}/{relative}", prefix=scope)


def _context(project_root, session_ref, execute):
    if execute is not True:
        raise PipelineError("Cần --execute và action glossary; chưa I/O dữ liệu")
    root = Path(project_root).absolute()
    config = load_scaffold(root, allow_glossary_action=True)
    if not config.project["actions"]["glossary"] or config.generation["dispatch_enabled"]:
        raise PipelineError("Action glossary đang đóng hoặc dispatch không đóng; chưa I/O dữ liệu")
    return _read_context(root, session_ref, config=config)


def _read_context(project_root, session_ref, *, config=None):
    """Đọc/kiểm nguồn cho reader; không mở action, tạo writer hoặc output."""
    root = Path(project_root).absolute()
    config = config or load_scaffold(root, allow_glossary_action=True)
    if not isinstance(session_ref, str) or not re.fullmatch(r"data/glossary/[A-Za-z0-9][A-Za-z0-9_-]{0,63}", session_ref):
        raise PipelineError("Cần phiên clean batch data/glossary/<run_id>")
    settings = load_batch_settings(root)
    manifest_path = _safe_path(root, session_ref + "/manifest.json", prefix="data/glossary")
    raw = manifest_path.read_bytes()
    manifest = _json(raw)
    exact_shape(manifest, ("schema_version", "kind", "status", "train_ref", "train_sha256", "settings",
                          "settings_sha256", "source_pairs", "it_pairs", "batch_count", "batches",
                          "handoff", "runtime_verified"), "clean batch manifest")
    integer(manifest["schema_version"], "schema_version", 1)
    integer(manifest["batch_count"], "batch_count", 1)
    if (manifest["schema_version"] != GLOSSARY_SCHEMA_VERSION or manifest["kind"] != "glossary-clean-batches" or
            manifest["status"] != "prepared" or manifest["settings"] != settings or
            manifest["settings_sha256"] != digest(settings) or not isinstance(manifest["batches"], list) or
            len(manifest["batches"]) != manifest["batch_count"]):
        raise PipelineError("Manifest/settings clean batch không khớp")
    train_ref = local_ref(manifest["train_ref"], "finalized train", prefix="data/train/finalized")
    train_path = _safe_path(root, train_ref, prefix="data/train/finalized")
    train = read_finalized_train(train_path, manifest["train_sha256"], config.policy["targets"]["train"])
    rows = {p["pair_id"]: p for p in train["accepted"] if p["group"] in settings["source_groups"]}
    if (type(manifest["source_pairs"]) is not int or manifest["source_pairs"] != len(train["accepted"]) or
            type(manifest["it_pairs"]) is not int or manifest["it_pairs"] != len(rows)):
        raise PipelineError("Counts clean batch không khớp finalized-train")
    ctx = {"root": root, "session": session_ref, "manifest": manifest,
           "manifest_sha256": _sha(raw), "settings": settings, "rows": rows}
    if _path(ctx, "state.json").exists():
        raise PipelineError("Không nhập gói vào phiên glossary cũ")
    return ctx


def _update_context(project_root, session_ref, execute, binding_ref):
    ctx = _context(project_root, session_ref, execute)
    default = 'configs/phase01/active_glossary.json'
    if binding_ref is None and _safe_path(ctx['root'], default, prefix='configs/phase01').exists():
        selected = _json(_safe_path(ctx['root'], default, prefix='configs/phase01').read_bytes())
        if not isinstance(selected, dict) or not isinstance(selected.get('session_ref'), str):
            raise PipelineError('Active glossary thiếu phiên được chọn')
        if selected['session_ref'] == session_ref:
            binding_ref = default
    if binding_ref is not None:
        from .glossary_reader import attach_revision
        return attach_revision(ctx, binding_ref)
    if _safe_path(ctx['root'], session_ref+'/corrections', prefix=session_ref).exists():
        raise PipelineError('Phiên có bản sửa; cần binding_ref đã pin, không cập nhật base cũ')
    return ctx


def _batch(ctx, version):
    integer(version, "batch version", 1)
    if version > ctx["manifest"]["batch_count"]:
        raise PipelineError("Batch không thuộc manifest đã chuẩn bị")
    record = ctx["manifest"]["batches"][version - 1]
    exact_shape(record, ("batch_id", "version", "pairs", "input_ref", "input_sha256", "template_ref",
                         "template_sha256", "expected_output_ref"), "batch record")
    batch_id = f"clean-batch-{version:06d}"
    expected_refs = (f"{ctx['session']}/batches/{batch_id}.json",
                     f"{ctx['session']}/templates/glossary-v{version:06d}.template.json",
                     f"{ctx['session']}/inbox/glossary-v{version:06d}.json")
    if (type(record["version"]) is not int or record["version"] != version or record["batch_id"] != batch_id or
            (record["input_ref"], record["template_ref"], record["expected_output_ref"]) != expected_refs):
        raise PipelineError("Batch/version/path không khớp manifest")
    input_path = _safe_path(ctx["root"], record["input_ref"], prefix=ctx["session"])
    raw = input_path.read_bytes()
    if _sha(raw) != record["input_sha256"] or len(raw) > ctx["settings"]["request_byte_limit"]:
        raise PipelineError("Clean batch hash/byte binding thay đổi")
    batch = _json(raw)
    exact_shape(batch, ("schema_version", "batch_id", "version", "task", "pairs", "entry_template",
                        "response_template", "output_filename"), "clean batch")
    template = {"schema_version": GLOSSARY_SCHEMA_VERSION, "batch_id": batch_id, "version": version, "entries": []}
    if (type(batch["schema_version"]) is not int or batch["schema_version"] != GLOSSARY_SCHEMA_VERSION or
            type(batch["version"]) is not int or batch["version"] != version or batch["batch_id"] != batch_id or
            batch["entry_template"] != ENTRY_TEMPLATE or batch["response_template"] != template or
            batch["output_filename"] != f"glossary-v{version:06d}.json" or
            not isinstance(batch["pairs"], list) or not batch["pairs"] or
            type(record["pairs"]) is not int or record["pairs"] != len(batch["pairs"]) or
            len(batch["pairs"]) > ctx["settings"]["pairs_per_batch"]):
        raise PipelineError("Clean batch/template không hợp lệ")
    text(batch["task"], "task")
    ids = set()
    for pair in batch["pairs"]:
        exact_shape(pair, ("pair_id", "en", "vi", "group"), "clean pair")
        source = ctx["rows"].get(pair["pair_id"])
        if (not source or pair["pair_id"] in ids or
                pair != {k: source[k] for k in ("pair_id", "en", "vi", "group")}):
            raise PipelineError("Cặp clean không thuộc nguồn IT đã pin hoặc trùng ID")
        ids.add(pair["pair_id"])
    template_path = _safe_path(ctx["root"], record["template_ref"], prefix=ctx["session"])
    raw_template = template_path.read_bytes()
    if _sha(raw_template) != record["template_sha256"] or _json(raw_template) != template:
        raise PipelineError("Template đã bị thay đổi")
    return record, batch


def _entry(entry, batch, settings):
    exact_shape(entry, ENTRY_TEMPLATE, "glossary entry")
    if entry["language"] not in ("en", "vi"):
        raise PipelineError("Ngôn ngữ glossary phải en hoặc vi")
    term = text(entry["term"], "term")
    validate_text(term)
    if term != term.strip() or "\n" in term or "\r" in term:
        raise PipelineError("Term phải nguyên cụm trên một dòng")
    translation = text(entry["translation"], "translation")
    validate_text(translation)
    if translation != translation.strip() or len(translation.splitlines()) != 1:
        raise PipelineError("Translation phải là thuật ngữ trên một dòng, không khoảng trắng đầu/cuối")
    groups = entry["groups"]
    if (not isinstance(groups, list) or not groups or any(g not in settings["source_groups"] for g in groups) or
            len(set(groups)) != len(groups)):
        raise PipelineError("Group glossary không hợp lệ")
    normalized = term_key(entry["language"], term)[1]
    pattern = re.compile(r"(?<!\w)" + re.escape(normalized) + r"(?!\w)")
    actual_groups = {p["group"] for p in batch["pairs"]
                     if pattern.search(term_key(entry["language"], p[entry["language"]])[1])}
    if not actual_groups or set(groups) != actual_groups:
        raise PipelineError("Term/group không xuất hiện trong đúng vế clean batch")
    for field in ("definition_en", "definition_vi"):
        _validate_definition(text(entry[field], field), settings)


def _response(raw, batch, settings):
    value = _json(raw)
    exact_shape(value, ("schema_version", "batch_id", "version", "entries"), "batch glossary")
    if (type(value["schema_version"]) is not int or value["schema_version"] != GLOSSARY_SCHEMA_VERSION or
            type(value["version"]) is not int or value["version"] != batch["version"] or
            value["batch_id"] != batch["batch_id"] or not isinstance(value["entries"], list)):
        raise PipelineError("Glossary không khớp batch/version/template")
    for entry in value["entries"]:
        _entry(entry, batch, settings)
    return value


def _new_entries(existing, entries):
    keys = {term_key(e["language"], e["term"]) for e in existing}
    added, duplicates = [], 0
    for entry in entries:
        key = term_key(entry["language"], entry["term"])
        if key in keys:
            duplicates += 1
        else:
            keys.add(key)
            added.append(deepcopy(entry))
    return added, duplicates


def _select_new(ctx, existing, entries):
    """Khóa đã loại là khóa chặn; còn lại giữ-first như luồng gốc."""
    blocked = ctx.get('seed', {}).get('blocked_keys', set())
    candidates = [e for e in entries if term_key(e['language'],e['term']) not in blocked]
    added, duplicates = _new_entries(existing, candidates)
    return added, duplicates, len(entries)-len(candidates)


def _package(ctx, entries, history):
    value = {"schema_version": GLOSSARY_SCHEMA_VERSION, "kind": "glossary-package", "version": len(history),
            "manifest_sha256": ctx["manifest_sha256"], "complete": len(history) == ctx["manifest"]["batch_count"],
            "entries": entries, "history": history, "handoff": "manual_codex_file_unverified", "runtime_verified": False}
    if 'seed' in ctx:
        value.update(kind='glossary-package-with-revision', revision_binding=deepcopy(ctx['seed']['binding']))
    return value


def _delta(ctx, batch, response_sha, entries, duplicates, parent_sha, excluded=0):
    value = {"schema_version": GLOSSARY_SCHEMA_VERSION, "kind": "glossary-delta", "version": batch["version"], "batch_id": batch["batch_id"],
            "manifest_sha256": ctx["manifest_sha256"], "input_sha256": digest(batch),
            "response_sha256": response_sha, "parent_delta_sha256": parent_sha,
            "entries": entries, "duplicates": duplicates}
    if 'seed' in ctx:
        value.update(kind='glossary-delta-with-revision', excluded=excluded,
                     revision_binding_sha256=digest(ctx['seed']['binding']))
    return value


def _receipt(ctx, batch, response_sha, delta):
    version = batch["version"]
    scope = ctx.get('storage_ref', ctx['session'])
    value = {"batch_id": batch["batch_id"], "version": version, "input_sha256": digest(batch),
            "response_ref": f"{scope}/responses/glossary-v{version:06d}.json",
            "response_sha256": response_sha,
            "delta_ref": f"{scope}/versions/glossary-v{version:06d}.json", "delta_sha256": digest(delta),
            "added": len(delta["entries"]), "duplicates": delta["duplicates"],
            "source_pair_ids": [p["pair_id"] for p in batch["pairs"]]}
    if 'seed' in ctx:value['excluded'] = delta['excluded']
    return value


def _limited_bytes(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise PipelineError("File glossary vượt giới hạn 1MiB; không đọc một phần")
    return raw


def _load_package(ctx):
    path = _path(ctx, "package.json")
    seed = ctx.get('seed')
    entries = deepcopy(seed['entries']) if seed else []
    history = deepcopy(seed['history']) if seed else []
    seen_pairs = set(seed['seen_pairs']) if seed else set()
    if not path.exists():
        return entries, history, seen_pairs
    package = checked_document(_json(path.read_bytes()))
    exact_shape(package, ("schema_version", "kind", "version", "manifest_sha256", "complete", "entries",
                          "history", "handoff", "runtime_verified", *(['revision_binding'] if seed else [])), "glossary package")
    integer(package["schema_version"], "package schema", 1)
    integer(package["version"], "package version", 1)
    kind = 'glossary-package-with-revision' if seed else 'glossary-package'
    if (package["schema_version"] != GLOSSARY_SCHEMA_VERSION or package["kind"] != kind or
            package["manifest_sha256"] != ctx["manifest_sha256"] or
            type(package["complete"]) is not bool or package["runtime_verified"] is not False or
            package["handoff"] != "manual_codex_file_unverified" or
            not isinstance(package["history"], list) or not package["history"] or
            package["version"] != len(package["history"])):
        raise PipelineError("Package history không hợp lệ")
    if seed and (package['revision_binding'] != seed['binding'] or package['history'][:len(history)] != history):
        raise PipelineError('Package không kế thừa đúng bản sửa/lịch sử base đã pin')
    start = len(history)
    parent_sha = history[-1]['delta_sha256'] if history else None
    for version, receipt in enumerate(package["history"][start:], start+1):
        exact_shape(receipt, ("batch_id", "version", "input_sha256", "response_ref", "response_sha256",
                              "delta_ref", "delta_sha256", "added", "duplicates", "source_pair_ids",
                              *(['excluded'] if seed else [])), "package receipt")
        for field in ("version", "added", "duplicates"):
            integer(receipt[field], field)
        if seed:integer(receipt['excluded'], 'excluded')
        _, batch = _batch(ctx, version)
        pair_ids = {p["pair_id"] for p in batch["pairs"]}
        if seen_pairs & pair_ids:
            raise PipelineError("Clean pair đã thuộc batch được nhập trước")
        raw = _limited_bytes(_path(ctx, f"responses/glossary-v{version:06d}.json"))
        if _sha(raw) != receipt["response_sha256"]:
            raise PipelineError("Response glossary đã thay đổi")
        delta_raw = _path(ctx, f"versions/glossary-v{version:06d}.json").read_bytes()
        delta = _json(delta_raw)
        exact_shape(delta, ("schema_version", "kind", "version", "batch_id", "manifest_sha256", "input_sha256",
                            "response_sha256", "parent_delta_sha256", "entries", "duplicates",
                            *(['excluded','revision_binding_sha256'] if seed else [])), "glossary delta")
        if not isinstance(delta["entries"], list):
            raise PipelineError("Delta entries không hợp lệ")
        integer(delta["duplicates"], "duplicates")
        for entry in delta["entries"]:
            _entry(entry, batch, ctx["settings"])
        if seed:
            response = _response(raw, batch, ctx['settings'])
            added, duplicates, excluded = _select_new(ctx, entries, response['entries'])
        else:
            added, repeated = _new_entries(entries, delta["entries"])
            if repeated:
                raise PipelineError("Delta chứa lại thuật ngữ đã có; chỉ được thêm mới")
            duplicates, excluded = delta['duplicates'], 0
        expected_delta = _delta(ctx, batch, _sha(raw), added, duplicates, parent_sha, excluded)
        if _sha(delta_raw) != receipt["delta_sha256"] or delta_raw != canonical(expected_delta):
            raise PipelineError("Lịch sử delta glossary đã thay đổi")
        expected = _receipt(ctx, batch, _sha(raw), expected_delta)
        if receipt != expected:
            raise PipelineError("Receipt glossary đã thay đổi")
        entries.extend(added)
        history.append(expected)
        seen_pairs.update(pair_ids)
        parent_sha = digest(expected_delta)
    if digest(package) != digest(_package(ctx, entries, history)):
        raise PipelineError("Package không khớp lịch sử chỉ thêm mới")
    return entries, history, seen_pairs


def update_glossary_package(project_root, *, session_ref, version, response_ref, execute=False, binding_ref=None):
    """Một batch kế tiếp/một commit; replay giữ version và không ghi lại mục cũ."""
    ctx = _update_context(project_root, session_ref, execute, binding_ref)
    integer(version, "version", 1)
    with exclusive_writer(_path(ctx, ".writer")):
        return _update(ctx, version, response_ref)


def update_glossary_range(project_root, *, session_ref, first_version, last_version,
                          execute=False, on_commit=None, binding_ref=None):
    """Nhập dải được giao rõ; một writer, giữ checkpoint sau từng batch."""
    ctx = _update_context(project_root, session_ref, execute, binding_ref)
    integer(first_version, "first_version", 1)
    integer(last_version, "last_version", 1)
    if first_version > last_version or last_version > ctx["manifest"]["batch_count"]:
        raise PipelineError("Dải batch không thuộc manifest được giao")
    results = []
    with exclusive_writer(_path(ctx, ".writer")):
        for version in range(first_version, last_version + 1):
            ref = f"{session_ref}/inbox/glossary-v{version:06d}.json"
            result = _update(ctx, version, ref)
            results.append(result)
            if on_commit is not None:
                on_commit(version, result)
    return results


def _update(ctx, version, response_ref):
    """Caller đã giữ writer; dùng cùng kiểm và commit cho một batch."""
    entries, history, seen_pairs = _load_package(ctx)
    if version > len(history) + 1:
        raise PipelineError("Phải nhập batch kế tiếp, không bỏ số phiên bản")
    record, batch = _batch(ctx, version)
    source = _safe_path(ctx["root"], response_ref, prefix=f"{ctx['session']}/inbox")
    expected_source = _safe_path(ctx["root"], record["expected_output_ref"], prefix=ctx["session"])
    if source != expected_source:
        raise PipelineError("Phải nhận đúng tên file inbox/version của batch")
    raw = _limited_bytes(source)
    if version <= len(history):
        if _sha(raw) != history[version - 1]["response_sha256"]:
            raise PipelineError("Batch đã nhận với bytes khác; không sửa hoặc ghi đè")
        return {"version": len(history), "entries": len(entries), "added": 0, "duplicates": 0,
                "replayed": True, "complete": len(history) == ctx["manifest"]["batch_count"]}
    pair_ids = {p["pair_id"] for p in batch["pairs"]}
    if seen_pairs & pair_ids:
        raise PipelineError("Clean pair đã được nhập; không tăng phiên bản")
    archived = _path(ctx, f"responses/glossary-v{version:06d}.json")
    immutable_bytes(archived, raw)
    if archived.read_bytes() != raw:
        raise PipelineError("Response glossary readback không khớp")
    response = _response(raw, batch, ctx["settings"])
    added, duplicates, excluded = _select_new(ctx, entries, response["entries"])
    parent_sha = history[-1]["delta_sha256"] if history else None
    delta = _delta(ctx, batch, _sha(raw), added, duplicates, parent_sha, excluded)
    delta_path = _path(ctx, f"versions/glossary-v{version:06d}.json")
    immutable_bytes(delta_path, canonical(delta))
    if delta_path.read_bytes() != canonical(delta):
        raise PipelineError("Delta glossary readback không khớp")
    package = _package(ctx, entries + added, history + [_receipt(ctx, batch, _sha(raw), delta)])
    package_path = _path(ctx, "package.json")
    atomic_document(package_path, package)
    if checked_document(_json(package_path.read_bytes())) != package:
        raise PipelineError("Package glossary readback không khớp")
    result = {"version": version, "entries": len(package["entries"]), "added": len(added),
            "duplicates": duplicates, "replayed": False, "complete": package["complete"],
            "package_ref": f"{ctx.get('storage_ref',ctx['session'])}/package.json", "runtime_verified": False}
    if 'seed' in ctx:result['excluded'] = excluded
    return result
