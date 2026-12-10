"""Glossary IT: gom ứng viên, giao nhận hai bước riêng, checkpoint và export.

Không gọi model. Workspace file chỉ mở khi được giao execute/action và có
finalized-train đã pin; mọi nội dung trong kiểm thử vẫn là fixture.
"""

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from .generation import load_run
from .processing import _state_ref
from .storage import (PipelineError, SyntheticWorkspace, canonical, digest,
                      exact_shape, immutable_bytes, integer, text, unique_object)
from .text_checks import literal_ranges, normalize_text, validate_text

LANGUAGES = ("en", "vi")
SOURCE_GROUPS = ("it_communication", "it_technical")
DEFINITION_WORD_LIMIT = 8
WORDS = re.compile(r"(?<!\w)[^\W\d_]+(?:['-][^\W\d_]+)*(?!\w)", re.UNICODE)
RUBRICS = {
    "identify": "Chọn danh từ/cụm danh từ là thuật ngữ IT từ danh sách đã lọc hai group IT. "
        "Từ thông thường không tự trở thành thuật ngữ chỉ vì xuất hiện trong câu IT. "
        "Không sửa term, không ghép EN-VI, không phân tích từng câu hoặc tách nhiều nghĩa. "
        "Trả đúng một decision cho mỗi candidate_id, chỉ gồm candidate_id, status it/not_it/pending và reason. "
        "Chưa đủ căn cứ xác nhận thuật ngữ thì giữ pending. Tự kiểm trong cùng lượt.",
    "define": "Với mỗi entry_id, viết definition_en và definition_vi là hai cụm giải nghĩa IT ngắn như nhãn nghĩa, "
        "cùng diễn đạt một khái niệm. Không viết câu diễn giải dài, ví dụ hoặc lời dẫn. "
        "Ví dụ window: definition_en=software interface window, definition_vi=cửa sổ giao diện phần mềm. "
        "Không cần cụm giải nghĩa có trong train. "
        "Mỗi ngôn ngữ và thuật ngữ chỉ một mục; không tách sense hoặc ghép mục từ EN-VI. Thiếu căn cứ cho một định nghĩa trả null "
        "ở trường đó. Với response-template đã giao, chỉ điền definition_en/definition_vi trong bản sao, "
        "giữ nguyên batch_id, entry_id, số mục và tên trường; không thêm/xóa mục hoặc Markdown. "
        "Trả đúng một definition cho mỗi entry_id. Tự kiểm trong cùng lượt."
}


def validate_settings(value):
    """Một config cho cả hai bước; số fixture không tự trở thành mặc định thật."""
    fixed = {"schema_version": 3, "model": "gpt-6-luna", "effort": "low", "route": "codex_native"}
    numbers = ("min_source_pairs", "max_phrase_tokens", "max_candidates_per_language",
               "identify_batch_size", "define_batch_size", "definition_char_limit",
               "max_batches", "request_byte_limit", "response_byte_limit")
    exact_shape(value, (*fixed, "source_groups", *numbers), "glossary settings")
    if type(value["schema_version"]) is not int or any(value[k] != v for k, v in fixed.items()):
        raise PipelineError("Glossary cần config schema3, Luna Light gpt-6-luna/low, không fallback")
    if value["source_groups"] != list(SOURCE_GROUPS):
        raise PipelineError("Glossary chỉ lấy từ it_communication và it_technical")
    for key in numbers:
        integer(value[key], key, 1)
    if value["max_phrase_tokens"] > 4:
        raise PipelineError("Phạm vi gom ứng viên vượt mức đã hỗ trợ")
    if value["definition_char_limit"] > 64:
        raise PipelineError("Cụm giải nghĩa glossary không được vượt 64 ký tự")
    return deepcopy(value)


def load_settings(project_root: Path):
    return validate_settings(json.loads((Path(project_root) / "configs/phase01/glossary.json")
                                       .read_text(encoding="utf-8"), object_pairs_hook=unique_object))


def _validate_definition(value, settings):
    """Giới hạn cụm giải nghĩa cho cả EN và VI; không cắt hoặc sửa response."""
    if (not isinstance(value, str) or len(value) > settings["definition_char_limit"] or
            len(value.split()) > DEFINITION_WORD_LIMIT or "\n" in value or "\r" in value):
        raise PipelineError("Definition phải là cụm ngắn: tối đa 8 từ, trong trần ký tự và chỉ một dòng")
    if value.strip():
        validate_text(value)


def _workspace(workspace):
    if isinstance(workspace, SyntheticWorkspace):
        workspace.path(workspace.root)
        return workspace
    from .glossary_files import GlossaryFileWorkspace
    if not isinstance(workspace, GlossaryFileWorkspace):
        raise NotImplementedError("Cần workspace synthetic hoặc phiên glossary file được giao rõ")
    workspace.check_ready()
    return workspace


def _train(ws):
    if isinstance(ws, SyntheticWorkspace):
        return load_run(ws)
    return ws.train


def _key(term):
    return normalize_text(term).casefold()


def _occurs(term, sentence):
    return re.search(r"(?<!\w)" + re.escape(_key(term)) + r"(?!\w)", _key(sentence)) is not None


def _phrases(sentence, max_tokens):
    """Chỉ gom ứng viên cơ học; bỏ literal và không nối qua dấu câu."""
    normalized = normalize_text(sentence)
    ranges = literal_ranges(normalized)
    words = [m for m in WORDS.finditer(normalized)
             if not any(m.start() < end and m.end() > start for start, end in ranges)]
    for start, word in enumerate(words):
        for size in range(1, max_tokens + 1):
            end = start + size - 1
            if end >= len(words):
                break
            if size > 1 and not normalized[words[end - 1].end():words[end].start()].isspace():
                break
            yield normalized[word.start():words[end].end()]


def _source_pairs(train, settings):
    """Chỉ hai group IT được góp mục từ, tần suất và refs."""
    return {p["pair_id"]: p for p in train["accepted"] if p["group"] in settings["source_groups"]}


def _candidates(train, settings):
    accepted = _source_pairs(train, settings)
    grouped = {}
    for pair in sorted(accepted.values(), key=lambda p: p["pair_id"]):
        for lang in LANGUAGES:
            for form in _phrases(pair[lang], settings["max_phrase_tokens"]):
                key = (lang, _key(form))
                item = grouped.setdefault(key, {"language": lang, "term": form, "occurrences": {}})
                ref = pair["pair_id"]
                item["occurrences"][ref] = item["occurrences"].get(ref, 0) + 1
    result, stats = [], {}
    for lang in LANGUAGES:
        eligible = [v for v in grouped.values() if v["language"] == lang and
                    len(v["occurrences"]) >= settings["min_source_pairs"]]
        eligible.sort(key=lambda v: (-len(v["occurrences"]), -len(v["term"].split()), _key(v["term"])))
        selected = eligible[:settings["max_candidates_per_language"]]
        stats[lang] = {"before_frequency_filter": sum(k[0] == lang for k in grouped),
                       "after_frequency_filter": len(eligible), "selected": len(selected),
                       "outside_candidate_limit": max(0, len(eligible) - len(selected))}
        for item in selected:
            refs = sorted(item["occurrences"])
            item.update(candidate_id="c-" + digest([lang, _key(item["term"])])[:24],
                        frequency=sum(item["occurrences"].values()), source_refs=refs,
                        groups=sorted({accepted[ref]["group"] for ref in refs}),
                        status="unprocessed", reason=None)
            result.append(item)
    return result, stats


def collect_candidates(accepted_train_ref: Path, *, destination: Path, settings: dict, workspace=None):
    """Tạo checkpoint riêng; không sửa train, không đọc raw/trial để lấy mục từ."""
    ws = _workspace(workspace)
    settings = validate_settings(settings)
    if not isinstance(ws, SyntheticWorkspace) and settings != ws.settings:
        raise PipelineError("Settings đầu vào không khớp config của phiên file")
    _state_ref(ws, accepted_train_ref)
    ref = ws.path(destination) / "state.json"
    if ref == ws.state_ref:
        raise PipelineError("Glossary không được ghi đè checkpoint train")
    with ws.writer():
        train = _train(ws)
        if not train["finalized"]:
            raise PipelineError("Glossary cần finalized accepted-train")
        if ref.exists():
            old = _load(ws, ref)
            if old["settings"] != settings:
                raise PipelineError("Settings đã pin thay đổi; không reset run")
            return ref
        candidates, stats = _candidates(train, settings)
        state = {"schema_version": 3, "synthetic": isinstance(ws, SyntheticWorkspace), "train_ref": ws.binding_ref(accepted_train_ref),
                 "train_sha256": train["finalized"], "settings": settings, "settings_sha256": digest(settings),
                 "candidates": candidates, "candidate_stats": stats, "entries": [], "jobs": {}, "stop_reason": None}
        return ws.write(ref, state, immutable=True)


def _load(ws, ref):
    state = ws.read(ref, checked=True)
    exact_shape(state, ("schema_version", "synthetic", "train_ref", "train_sha256", "settings",
                        "settings_sha256", "candidates", "candidate_stats", "entries", "jobs", "stop_reason"), "glossary checkpoint")
    if (type(state["schema_version"]) is not int or state["schema_version"] != 3 or
            type(state["synthetic"]) is not bool or state["synthetic"] != isinstance(ws, SyntheticWorkspace)):
        raise PipelineError("Glossary checkpoint version/scope không hợp lệ")
    validate_settings(state["settings"])
    _state_ref(ws, Path(state["train_ref"]))
    train = _train(ws)
    if not train["finalized"] or state["train_sha256"] != train["finalized"]:
        raise PipelineError("Glossary train binding thay đổi")
    if state["settings_sha256"] != digest(state["settings"]):
        raise PipelineError("Glossary settings binding thay đổi")
    if not isinstance(ws, SyntheticWorkspace) and state["settings"] != ws.settings:
        raise PipelineError("Config glossary đã đổi so với settings pin trong phiên")
    accepted = _source_pairs(train, state["settings"])
    candidates, keys = {}, set()
    for c in state["candidates"]:
        exact_shape(c, ("candidate_id", "language", "term", "occurrences", "source_refs", "frequency",
                        "groups", "status", "reason"), "glossary candidate")
        key = (c["language"], _key(c["term"]))
        if (c["language"] not in LANGUAGES or key in keys or c["candidate_id"] in candidates or
                c["candidate_id"] != "c-" + digest(list(key))[:24] or not c["source_refs"] or
                set(c["occurrences"]) != set(c["source_refs"]) or
                any(r not in accepted for r in c["source_refs"])):
            raise PipelineError("Candidate/ref/language binding không hợp lệ")
        if (c["groups"] != sorted({accepted[r]["group"] for r in c["source_refs"]}) or
                any(not _occurs(c["term"], accepted[r][c["language"]]) for r in c["source_refs"])):
            raise PipelineError("Group/term không thuộc đúng vế accepted-train")
        for count in c["occurrences"].values():
            integer(count, "term occurrences", 1)
        if type(c["frequency"]) is not int or c["frequency"] != sum(c["occurrences"].values()):
            raise PipelineError("Tần suất thuật ngữ không khớp refs")
        keys.add(key)
        candidates[c["candidate_id"]] = c
    entry_ids = set()
    for e in state["entries"]:
        exact_shape(e, ("entry_id", "candidate_id", "language", "term", "groups", "source_refs", "frequency",
                        "status", "definition_en", "definition_vi"), "glossary entry")
        c = candidates.get(e["candidate_id"])
        if (not c or e["language"] != c["language"] or e["term"] != c["term"] or
                e["entry_id"] in entry_ids or not e["source_refs"] or
                len(set(e["source_refs"])) != len(e["source_refs"]) or
                e["source_refs"] != c["source_refs"] or e["groups"] != c["groups"] or
                type(e["frequency"]) is not int or e["frequency"] != c["frequency"] or
                e["entry_id"] != "e-" + digest([e["language"], _key(e["term"])])[:24]):
            raise PipelineError("Mục từ/group/refs binding không hợp lệ")
        entry_ids.add(e["entry_id"])
        if e["status"] == "complete":
            for field in ("definition_en", "definition_vi"):
                _validate_definition(text(e[field], field), state["settings"])
    for batch_id, job in state["jobs"].items():
        if (job["request"]["batch_id"] != batch_id or digest(job["request"]) != job["request_sha256"] or
                job["binding_sha256"] != digest([state["train_sha256"], state["settings_sha256"], job["request_sha256"]])):
            raise PipelineError("Glossary request/job binding thay đổi")
    return state


def _items(state, stage):
    if stage == "identify":
        return [{key: c[key] for key in ("candidate_id", "language", "term", "groups")}
                for c in state["candidates"] if c["status"] == "unprocessed"]
    if stage != "define":
        raise PipelineError("Stage phải là identify hoặc define")
    if any(c["status"] == "unprocessed" for c in state["candidates"]):
        raise PipelineError("Phải hoàn tất danh sách mục từ trước bước định nghĩa")
    return [{k: entry[k] for k in ("entry_id", "language", "term", "groups")}
            for entry in state["entries"] if entry["status"] == "unprocessed"]


def prepare_glossary_batch(glossary_ref: Path, stage: str, *, workspace=None):
    """Pin target trước response; trả payload, không gọi model hoặc mở dispatch."""
    ws = _workspace(workspace)
    with ws.writer():
        state = _load(ws, glossary_ref)
        if state["stop_reason"]:
            raise PipelineError("Glossary đã dừng: " + state["stop_reason"])
        if any(j["status"] in ("prepared", "received") for j in state["jobs"].values()):
            raise PipelineError("Glossary còn batch pending; không giao lại")
        items = _items(state, stage)
        if not items:
            return None
        settings = state["settings"]
        if len(state["jobs"]) >= settings["max_batches"]:
            state["stop_reason"] = "batch_limit"
            ws.write(glossary_ref, state)
            return None
        batch_id = f"{stage}-{len(state['jobs']) + 1:04d}"
        rubric = RUBRICS[stage]
        if stage == "define":
            rubric += (f" Mỗi ngôn ngữ tối đa {DEFINITION_WORD_LIMIT} từ và "
                       f"{settings['definition_char_limit']} ký tự, trên một dòng.")
        request = {"batch_id": batch_id, "stage": stage, "items": [], "rubric": rubric}
        for item in items[:settings["identify_batch_size" if stage == "identify" else "define_batch_size"]]:
            proposed = {**request, "items": [*request["items"], item]}
            if len(canonical(proposed)) > settings["request_byte_limit"]:
                break
            request = proposed
        if not request["items"]:
            state["stop_reason"] = "request_byte_limit"
            ws.write(glossary_ref, state)
            return None
        request_hash = digest(request)
        state["jobs"][batch_id] = {"request": request, "request_sha256": request_hash,
            "binding_sha256": digest([state["train_sha256"], state["settings_sha256"], request_hash]),
            "status": "prepared", "response_ref": None, "response_sha256": None, "error": None}
        ws.write(glossary_ref, state)
        return deepcopy(request)


def receive_glossary_response(glossary_ref: Path, batch_id: str, response_ref: Path, *, workspace=None):
    """Lưu nguyên raw trước processing; lỗi local giữ target pending để phục hồi I/O."""
    ws = _workspace(workspace)
    with ws.writer():
        state = _load(ws, glossary_ref)
        if batch_id not in state["jobs"]:
            raise PipelineError("Target chưa được giao")
        job = state["jobs"][batch_id]
        source = ws.path(response_ref)
        with source.open("rb") as handle:
            raw = handle.read(state["settings"]["response_byte_limit"] + 1)
        if len(raw) > state["settings"]["response_byte_limit"]:
            if job["status"] != "prepared":
                raise PipelineError("Replay response thay đổi; giữ nguyên batch đã nhận")
            with source.open("rb") as handle:
                source_hash = hashlib.file_digest(handle, "sha256").hexdigest()
            state["stop_reason"] = "ai_contract"
            job.update(status="failed", error="response_byte_limit",
                       response_ref=ws.binding_ref(source), response_sha256=source_hash)
            ws.write(glossary_ref, state)
            raise PipelineError("Response vượt byte limit; giữ nguyên source, không cứu phần đọc được")
        sha = hashlib.sha256(raw).hexdigest()
        if job["status"] != "prepared":
            if job["response_sha256"] != sha:
                raise PipelineError("Replay response thay đổi; không ghi đè")
            return ws.path(job["response_ref"])
        target = ws.path(Path(glossary_ref).parent / "responses" / (batch_id + ".json"))
        immutable_bytes(target, raw)
        if target.read_bytes() != raw:
            raise PipelineError("Raw readback không khớp")
        job.update(status="received", response_ref=ws.binding_ref(target), response_sha256=sha)
        ws.write(glossary_ref, state)
        return target


def _identified(state, job, value):
    exact_shape(value, ("batch_id", "decisions"), "identify response")
    targets = {c["candidate_id"]: c for c in job["request"]["items"]}
    decisions = value["decisions"]
    if not isinstance(decisions, list) or len(decisions) != len(targets):
        raise PipelineError("Identify phải có đủ mọi target, không cứu riêng decision")
    seen, entries = set(), []
    candidates = {c["candidate_id"]: c for c in state["candidates"]}
    for decision in decisions:
        exact_shape(decision, ("candidate_id", "status", "reason"), "decision")
        cid = text(decision["candidate_id"], "candidate_id")
        if cid not in targets or cid in seen:
            raise PipelineError("Candidate target sai hoặc lặp")
        seen.add(cid)
        text(decision["reason"], "reason")
        if decision["status"] not in ("it", "not_it", "pending"):
            raise PipelineError("Identify status không hợp lệ")
        candidate = candidates[cid]
        if decision["status"] == "it":
            entry_id = "e-" + digest([candidate["language"], _key(candidate["term"])])[:24]
            entries.append({"entry_id": entry_id, "candidate_id": cid, "language": candidate["language"],
                           "term": candidate["term"], "groups": list(candidate["groups"]),
                           "source_refs": list(candidate["source_refs"]), "frequency": candidate["frequency"],
                           "status": "unprocessed", "definition_en": None, "definition_vi": None})
        candidate.update(status=decision["status"], reason=decision["reason"])
    if set(e["entry_id"] for e in entries) & {e["entry_id"] for e in state["entries"]}:
        raise PipelineError("Trùng ngôn ngữ/mục từ")
    state["entries"].extend(entries)


def _defined(state, job, value):
    exact_shape(value, ("batch_id", "definitions"), "define response")
    targets = {e["entry_id"] for e in job["request"]["items"]}
    values = value["definitions"]
    if not isinstance(values, list) or len(values) != len(targets):
        raise PipelineError("Define phải có đủ mọi target")
    seen = set()
    entries = {e["entry_id"]: e for e in state["entries"]}
    for definition in values:
        exact_shape(definition, ("entry_id", "definition_en", "definition_vi"), "definition")
        eid = text(definition["entry_id"], "entry_id")
        if eid not in targets or eid in seen:
            raise PipelineError("Definition target sai hoặc lặp")
        seen.add(eid)
        for field in ("definition_en", "definition_vi"):
            part = definition[field]
            if part is not None:
                _validate_definition(part, state["settings"])
        complete = all(isinstance(definition[k], str) and definition[k].strip()
                       for k in ("definition_en", "definition_vi"))
        entries[eid].update(definition_en=definition["definition_en"], definition_vi=definition["definition_vi"],
                            status="complete" if complete else "pending")


def process_glossary_response(glossary_ref: Path, batch_id: str, *, workspace=None):
    """Kiểm toàn response trước commit; binding/I/O lỗi không trở thành rejection."""
    ws = _workspace(workspace)
    with ws.writer():
        state = _load(ws, glossary_ref)
        if batch_id not in state["jobs"]:
            raise PipelineError("Target chưa được giao")
        job = state["jobs"][batch_id]
        if job["status"] == "failed":
            raise PipelineError("Batch AI đã lỗi; không retry")
        if job["status"] not in ("received", "committed"):
            raise PipelineError("Phải lưu raw trước xử lý")
        raw = ws.path(job["response_ref"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != job["response_sha256"]:
            raise PipelineError("Raw binding thay đổi; giữ pending")
        if job["status"] == "committed":
            return _report(state)
        staged = deepcopy(state)
        try:
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
            if not isinstance(value, dict) or value.get("batch_id") != batch_id:
                raise PipelineError("Response batch_id không khớp target local")
            handler = _identified if job["request"]["stage"] == "identify" else _defined
            handler(staged, job, value)
        except (ValueError, UnicodeDecodeError, TypeError, RecursionError) as error:
            job.update(status="failed", error=str(error))
            state["stop_reason"] = "ai_contract"
            ws.write(glossary_ref, state)
            raise PipelineError("Batch AI lỗi, không commit một phần: " + str(error)) from error
        staged["jobs"][batch_id]["status"] = "committed"
        ws.write(glossary_ref, staged)
        return _report(staged)


def _report(state):
    candidates = Counter(c["status"] for c in state["candidates"])
    entries = Counter(e["status"] for e in state["entries"])
    return {"synthetic": state["synthetic"], "train_sha256": state["train_sha256"], "candidate_stats": state["candidate_stats"],
            "candidates": {s: candidates[s] for s in ("unprocessed", "it", "not_it", "pending")},
            "entries": {s: entries[s] for s in ("unprocessed", "complete", "pending")},
            "batches_used": len(state["jobs"]), "batches_remaining": state["settings"]["max_batches"] - len(state["jobs"]),
            "pending_batches": sum(j["status"] in ("prepared", "received") for j in state["jobs"].values()),
            "stop_reason": state["stop_reason"], "runtime_verified": False,
            "handoff": "synthetic_fixture" if state["synthetic"] else "manual_file_unverified"}


def glossary_report(glossary_ref: Path, *, workspace=None):
    ws = _workspace(workspace)
    return _report(_load(ws, glossary_ref))


def export_glossary(glossary_ref: Path, *, destination: Path, workspace=None):
    """Chỉ xuất mục đủ hai định nghĩa; báo rõ phần pending, không nhận hoàn tất giả."""
    ws = _workspace(workspace)
    with ws.writer():
        state = _load(ws, glossary_ref)
        report = _report(state)
        if report["pending_batches"] or state["stop_reason"] == "ai_contract":
            raise PipelineError("Chưa export khi batch pending hoặc AI lỗi")
        train = _train(ws)
        accepted = _source_pairs(train, state["settings"])
        selected, seen = [], set()
        for entry in state["entries"]:
            key = (entry["language"], _key(entry["term"]))
            if key in seen or entry["language"] not in LANGUAGES:
                raise PipelineError("Mục trùng hoặc sai ngôn ngữ")
            seen.add(key)
            if any(ref not in accepted or not _occurs(entry["term"], accepted[ref][entry["language"]])
                   for ref in entry["source_refs"]):
                raise PipelineError("Source ref/term không thuộc đúng vế train")
            if entry["status"] == "complete":
                for field in ("definition_en", "definition_vi"):
                    text(entry[field], field)
                selected.append({k: deepcopy(entry[k]) for k in ("entry_id", "language", "term", "groups",
                                 "definition_en", "definition_vi", "frequency", "source_refs")})
        complete = not (report["candidates"]["unprocessed"] or report["candidates"]["pending"] or
                        report["entries"]["unprocessed"] or report["entries"]["pending"] or state["stop_reason"])
        if ws.path(destination) in (ws.path(glossary_ref), ws.state_ref):
            raise PipelineError("Export không được ghi đè checkpoint")
        return ws.write(destination, {"schema_version": 3, "synthetic": state["synthetic"], "complete": complete,
                        "train_sha256": state["train_sha256"], "glossary_sha256": digest(state),
                        "entries": selected, "report": report}, immutable=True)
