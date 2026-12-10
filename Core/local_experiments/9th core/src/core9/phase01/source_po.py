"""Đọc PO nguồn công khai thành ứng viên chưa duyệt; không gán group/accepted."""
import ast

from .storage import (PipelineError, checked_document, exact_shape, integer, text)
from .text_checks import pair_key, validate_text, is_bare_url_or_email_pair


def parse_po(raw):
    """Giữ msgid/msgstr/context/reference; không lấy fuzzy/plural/obsolete để cứu."""
    try:
        lines = raw.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError as error:
        raise PipelineError("PO không phải UTF-8") from error
    entries, entry, field = [], None, None
    for number, line in enumerate([*lines, ""], 1):
        if not line.strip():
            if entry is not None and "msgid" in entry:
                entries.append(entry)
            entry, field = None, None
            continue
        if entry is None:
            entry = {"line": number, "references": [], "comments": [], "flags": [], "obsolete": False}
        if line.startswith("#~|"):
            # Previous source text của obsolete entry là comment, không là cặp mới.
            entry["obsolete"] = True
            entry["comments"].append(line)
            continue
        if line.startswith("#~"):
            entry["obsolete"] = True
            line = line[2:].lstrip()
        if line.startswith("#:"):
            entry["references"].extend(line[2:].strip().split())
            continue
        if line.startswith("#,"):
            entry["flags"].extend(x.strip() for x in line[2:].split(","))
            continue
        if line.startswith("#"):
            entry["comments"].append(line)
            continue
        if line.startswith('"'):
            value = line
            if field is None:
                raise PipelineError(f"PO continuation không có field ở dòng {number}")
        else:
            parts = line.split(None, 1)
            if len(parts) != 2 or parts[0] not in ("msgctxt", "msgid", "msgid_plural", "msgstr") and not parts[0].startswith("msgstr["):
                raise PipelineError(f"PO field không hỗ trợ ở dòng {number}")
            field, value = parts
            if field in entry:
                raise PipelineError(f"PO field lặp ở dòng {number}")
            entry[field] = ""
        try:
            decoded = ast.literal_eval(value)
        except (ValueError, SyntaxError) as error:
            raise PipelineError(f"PO literal lỗi ở dòng {number}") from error
        if not isinstance(decoded, str):
            raise PipelineError("PO literal phải là chuỗi")
        entry[field] += decoded
    return entries


def inspect_po(raw, *, source_id, references=()):
    """Thống kê cơ học/exact; không kiểm nghĩa, không tạo eligible hoặc membership."""
    entries = parse_po(raw)
    excluded = dict(header=0, obsolete=0, fuzzy=0, plural=0, untranslated=0)
    removed = dict(mechanical=0, duplicate_reference=0, duplicate_source=0, bare_url_email=0)
    candidates, seen, before = [], set(), 0
    reference_keys = set(references)
    header = None
    for ordinal, e in enumerate(entries):
        reason = ("header" if e["msgid"] == "" else "obsolete" if e["obsolete"] else
                  "fuzzy" if "fuzzy" in e["flags"] else "plural" if "msgid_plural" in e else
                  "untranslated" if not e.get("msgstr") else None)
        if reason:
            excluded[reason] += 1
            if reason == "header":
                if header is not None:
                    raise PipelineError("PO có nhiều header")
                header = e
            continue
        before += 1
        pair = {"en": e["msgid"], "vi": e["msgstr"]}
        try:
            validate_text(pair["en"]); validate_text(pair["vi"])
        except PipelineError:
            removed["mechanical"] += 1
            continue
        key = pair_key(pair)
        if key in reference_keys:
            removed["duplicate_reference"] += 1
        elif key in seen:
            removed["duplicate_source"] += 1
        else:
            seen.add(key)
            if is_bare_url_or_email_pair(pair):
                removed["bare_url_email"] += 1
            else:
                candidates.append({**pair, "group": None, "acceptance_status": "unreviewed",
                    "context": e.get("msgctxt"), "source_id": source_id,
                    "entry_ordinal": ordinal, "po_line": e["line"], "references": e["references"],
                    "comments": e["comments"]})
    if header is None:
        raise PipelineError("PO thiếu header/credit")
    report = {"po_entries": len(entries), "excluded_source_entries": excluded,
        "translated_active_singular_nonfuzzy": before, "removed_mechanical_exact": removed,
        "unreviewed_candidates": len(candidates), "official_eligible_added": 0,
        "group_assignment": None, "quality_status": "Chưa duyệt nghĩa/group; kiểm cơ học không chứng minh chất lượng bản dịch."}
    if len(entries) != sum(excluded.values()) + before or before != sum(removed.values()) + len(candidates):
        raise PipelineError("Đối soát PO lệch")
    return candidates, report, header


def validate_review_response(request, response):
    """Đối chiếu quyết định chất lượng với request local; chưa cấp quyền/eligible.

    Không suy nghĩa/group bằng Python và không sửa text ứng viên. Pending vẫn
    chưa được duyệt xong; quality_accept không thay cho accepted đủ quyền.
    """
    target = checked_document(request)
    fields = ("source_id", "start_index", "end_index")
    exact_shape(target, (*fields, "candidates"), "candidate review request")
    text(target["source_id"], "review source")
    start = integer(target["start_index"], "review start")
    end = integer(target["end_index"], "review end", minimum=start + 1)
    if not isinstance(target["candidates"], list) or len(target["candidates"]) != end - start:
        raise PipelineError("Review request count mismatch")
    for index, candidate in enumerate(target["candidates"], start):
        if (not isinstance(candidate, dict) or type(candidate.get("index")) is not int or
                candidate["index"] != index or candidate.get("source_id") != target["source_id"] or
                candidate.get("group") is not None or candidate.get("acceptance_status") != "unreviewed"):
            raise PipelineError("Review request identity/status mismatch")
        text(candidate.get("en"), "candidate EN")
        text(candidate.get("vi"), "candidate VI")
    exact_shape(response, (*fields, "decisions"), "candidate review response")
    if (any(type(response[k]) is not type(target[k]) or response[k] != target[k] for k in fields) or
            not isinstance(response["decisions"], list) or len(response["decisions"]) != end - start):
        raise PipelineError("Review response differs from assigned source/range/count")
    counts = {"candidates": end - start, "reviewed": 0, "quality_accepted": 0,
              "quality_rejected": 0, "unprocessed": 0,
              "quality_accepted_by_group": {"it_communication": 0, "it_technical": 0}}
    for index, decision in enumerate(response["decisions"], start):
        exact_shape(decision, ("index", "decision", "group", "reason"), "candidate decision")
        if type(decision["index"]) is not int or decision["index"] != index:
            raise PipelineError("Review decision missing, duplicate or out of assigned order")
        text(decision["reason"], "decision reason")
        status, group = decision["decision"], decision["group"]
        if status == "accept" and isinstance(group, str) and group in counts["quality_accepted_by_group"]:
            counts["quality_accepted"] += 1
            counts["quality_accepted_by_group"][group] += 1
        elif status in ("reject", "pending") and group is None:
            counts["quality_rejected" if status == "reject" else "unprocessed"] += 1
        else:
            raise PipelineError("Invalid review decision/group")
    counts["reviewed"] = counts["quality_accepted"] + counts["quality_rejected"]
    return counts
