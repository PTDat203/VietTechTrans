"""Audit tổng hợp trước/sau làm sạch; không thêm tiêu chí giữ/loại."""

from dataclasses import asdict
import unicodedata

from .contracts import GROUPS
from .storage import PipelineError, canonical, exact_shape, integer
from .text_checks import is_bare_url_or_email_pair, literal_ranges

CLEANING_STEPS = (
    "Tiếp nhận dữ liệu raw",
    "Kiểm tra cấu trúc và nhãn group",
    "Audit dữ liệu trước làm sạch",
    "Loại cặp có lỗi cơ học rõ ràng",
    "Chuẩn hóa văn bản, bảo toàn nội dung kỹ thuật",
    "Loại cặp trùng với validation/test đã khóa",
    "Loại cặp trùng trong và giữa các batch train",
    "Loại cặp chỉ chứa địa chỉ URL/email",
    "Ghi dữ liệu clean và cập nhật số lượng",
    "Audit sau làm sạch và đối soát số lượng",
)
SIGNALS = ("blank_pairs", "unusual_character_pairs", "unsafe_literal_pairs",
           "duplicate_raw_pairs", "bare_url_email_pairs")


def skipped_before(generated):
    """Contract/giao nhận lỗi: không giả đã audit từng pair ở bước 3."""
    return {"status": "not_run_contract", "received_pairs": generated,
            "groups": None, "signals": None}


def audit_before(batch):
    """Bước 3: đếm tín hiệu trên text raw; các tín hiệu có thể chồng nhau."""
    groups = dict.fromkeys(GROUPS, 0)
    signals = dict.fromkeys(SIGNALS, 0)
    seen = set()
    for pair in batch.pairs:
        value = asdict(pair)
        groups[pair.group] += 1
        sides = (pair.en, pair.vi)
        signals["blank_pairs"] += any(not side.strip() for side in sides)
        signals["unusual_character_pairs"] += any(
            c == "\ufffd" or unicodedata.category(c) in ("Cs", "Cf") or
            (unicodedata.category(c) == "Cc" and c not in "\t\r\n")
            for side in sides for c in side)
        try:
            for side in sides:
                literal_ranges(side)
        except PipelineError:
            signals["unsafe_literal_pairs"] += 1
        if sides in seen:
            signals["duplicate_raw_pairs"] += 1
        seen.add(sides)
        signals["bare_url_email_pairs"] += is_bare_url_or_email_pair(value)
    return {"status": "recorded", "received_pairs": len(batch.pairs),
            "groups": groups, "signals": signals}


def audit_after(counts, clean_by_group, targets):
    """Bước 10: đối soát số thực nhận/loại/giữ và quota clean tại lần commit."""
    removed = {name: counts[name] for name in ("mechanical", "holdout_overlap", "duplicate_train")}
    removed["bare_url_email"] = counts["screened_out"]
    removed["ai_unprocessed"] = counts["ai_unprocessed"]
    values = [*removed.values(), counts["accepted"]]
    accounted = None if any(value is None for value in values) else sum(values)
    balance = None if counts["generated"] is None or accounted is None else counts["generated"] == accounted
    remaining = {g: targets[g] - clean_by_group[g] for g in GROUPS}
    return {"input_pairs": counts["generated"], "removed": removed, "kept": counts["accepted"],
            "accounted_pairs": accounted, "balance_matches": balance,
            "clean_by_group": dict(clean_by_group), "remaining_by_group": remaining,
            "quota_met": not any(remaining.values())}


def validate_audit(audit, counts, status, group, clean_by_group, targets):
    """Đọc lại report từ cùng checkpoint; không tự sửa report lệch counts."""
    exact_shape(audit, ("before", "after"), "batch audit")
    before = audit["before"]
    if status == "discarded":
        if canonical(before) != canonical(skipped_before(counts["generated"])):
            raise PipelineError("Discarded batch has an invented pre-cleaning audit")
    else:
        exact_shape(before, ("status", "received_pairs", "groups", "signals"), "pre-cleaning audit")
        if before["status"] != "recorded" or type(before["received_pairs"]) is not int or before["received_pairs"] != counts["generated"]:
            raise PipelineError("Pre-cleaning audit disagrees with actual input count")
        expected_groups = {g: counts["generated"] if g == group else 0 for g in GROUPS}
        exact_shape(before["groups"], GROUPS, "audit groups")
        for value in before["groups"].values():
            integer(value, "audit group count")
        if before["groups"] != expected_groups:
            raise PipelineError("Pre-cleaning audit group mismatch")
        exact_shape(before["signals"], SIGNALS, "audit signals")
        for value in before["signals"].values():
            if integer(value, "audit signal") > counts["generated"]:
                raise PipelineError("Audit signal exceeds actual input count")
    if canonical(audit["after"]) != canonical(audit_after(counts, clean_by_group, targets)):
        raise PipelineError("Post-cleaning audit disagrees with counts/clean quota")
    after = audit["after"]
    if type(after["quota_met"]) is not bool or (after["balance_matches"] is not None and type(after["balance_matches"]) is not bool):
        raise PipelineError("Audit result flags must be boolean or unknown")
