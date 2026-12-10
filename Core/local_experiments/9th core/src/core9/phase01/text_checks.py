"""Kiểm cơ học, NFC bảo toàn literal và nhận diện cặp URL/email trơ.

The pure literal grammar and bare-locator grammar follow core8 prepare.py;
there is no import of core8, source reader or semantic classifier here.
"""

import re
import unicodedata

from .storage import PipelineError

NORMALIZATION_VERSION = "core9-literal-nfc-v1"
LITERALS = re.compile(r"https?://[^\s<>]+|[A-Za-z]:\\[^\s]+|(?:/|\./)[\w./-]+|"
                      r"\$\{[^}]*\}|\{[^{}]*\}|%\([^)]+\)[a-z]|%[sdif]|"
                      r"\\[nrt\\\"'\x60]|[A-Za-z_]\w*(?:[._:/-]\w+)+")


def literal_ranges(value):
    ranges, cursor = [], 0
    while cursor < len(value):
        match = LITERALS.match(value, cursor)
        if match:
            ranges.append(match.span())
            cursor = match.end()
            continue
        char = value[cursor]
        if char == "`":
            opener = re.match(r"`+", value[cursor:]).group()
            end = None
            for closing in re.finditer(r"`+", value[cursor + len(opener):]):
                if len(closing.group()) == len(opener):
                    end = cursor + len(opener) + closing.end()
                    break
            if end is None:
                raise PipelineError("ambiguous_literal")
            ranges.append((cursor, end))
            cursor = end
            continue
        previous = value[cursor - 1] if cursor else ""
        apostrophe = previous and (previous.isalnum() or previous == "_" or
                                   unicodedata.category(previous).startswith("M"))
        if char in "\"'" and not (char == "'" and apostrophe):
            end = cursor + 1
            while end < len(value) and value[end] not in "\r\n":
                if value[end] == "\\":
                    end += 2
                    continue
                following = value[end + 1] if end + 1 < len(value) else ""
                word = following and (following.isalnum() or following == "_" or
                                      unicodedata.category(following).startswith("M"))
                if value[end] == char and (char != "'" or not word):
                    ranges.append((cursor, end + 1))
                    cursor = end + 1
                    break
                end += 1
            else:
                cursor += 1
            continue
        cursor += 1
    # Include combining marks in complete opaque identifiers and paths.
    start = None
    for index in range(len(value) + 1):
        char = value[index] if index < len(value) else ""
        category = unicodedata.category(char) if char else ""
        belongs = char and (category[:1] in ("L", "M", "N") or char in "_./:\\-$")
        if belongs and start is None:
            start = index
        if not belongs and start is not None:
            token = value[start:index]
            if any(c in "_/\\:$" for c in token) or any(
                    c in ".-" and 0 < n < len(token) - 1 for n, c in enumerate(token)):
                ranges.append((start, index))
            start = None
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def validate_text(value):
    """Bước 4: kiểm lỗi cơ học/literal; chưa chuẩn hóa hoặc sửa văn bản."""
    if not isinstance(value, str) or not value.strip():
        raise PipelineError("blank_or_non_string")
    if any(unicodedata.category(c) in ("Cs", "Cf") or
           (unicodedata.category(c) == "Cc" and c not in "\t\r\n") for c in value):
        raise PipelineError("invalid_control")
    if "\ufffd" in value:
        raise PipelineError("ambiguous_representation")
    return literal_ranges(value)


def normalize_text(value):
    """Bước 5: NFC ngoài literal; giữ nguyên code/command/path/placeholder."""
    ranges = validate_text(value)
    result, cursor = [], 0
    for start, end in ranges:
        result.extend((unicodedata.normalize("NFC", value[cursor:start]), value[start:end]))
        cursor = end
    result.append(unicodedata.normalize("NFC", value[cursor:]))
    return "".join(result)


def pair_key(pair):
    return (normalize_text(pair["en"]), normalize_text(pair["vi"]))


def is_bare_url_or_email_pair(pair):
    """Bước 8: chỉ khớp cả hai vế URL trơ hoặc cả hai vế email trơ."""
    host = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+"
    patterns = (r"https?://" + host + r"(?:/[A-Za-z0-9/_~.-]*[A-Za-z0-9/_~])?",
                r"[A-Za-z0-9]+(?:[._+-][A-Za-z0-9]+)*@" + host)
    return any(all(re.fullmatch(pattern, pair[lang], flags=re.ASCII)
                   for lang in ("en", "vi")) for pattern in patterns)
