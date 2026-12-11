"""Fixtures for the Kotlin port of Core 9's glossary lookup (docs/contracts/mt_package_v3.md §7).

Core's own matcher ``core9.phase03.lookup.lookup`` (imported read-only from
``Core/local_experiments/9th core/src``; no bytecode is written there) runs over many texts B. The Kotlin
``app/.../mt/glossary/Glossary.kt`` must return the same spans, terms and order (GlossaryParityTest).

Outputs in ``AppProduct/.cache/mt/fixtures/`` (not in git, like the other MT fixtures):

- ``glossary.json``: the locked bundle, byte for byte (``lookup/package.json`` of run a10-10-20261207-001).
- ``glossary_lookup.jsonl``: one row per text: ``{source, text, language, matches: [{start, end, substring, term,
  entry_language}]}``. start/end are Python ``str`` (code point) indices, substring = ``text[start:end]``.
  Rows with ``entries`` were matched against those synthetic entries instead of the bundle (terms with
  ``+ # _``, digits, NFD, equal folds).
- ``glossary_unicode.json``: the Python string predicates the matcher depends on, per code point
  (``unicodedata.combining``, ``str.isalnum``, ``str.isspace``, ``str.casefold``, NFC), for GlossaryUnicodeTest.

Texts: references of the old Core validation sets (General Validation every row, IT Validation every 10th row, both
languages, plus a cross-language lookup on every 5th), Student v1 app outputs (evidence/phase04/mt_export_q4r, every
10th row) and synthetic sentences built from glossary terms (casing, NFD, whitespace runs, punctuation, blocked
boundaries, special case foldings, non-BMP characters, overlapping terms, long texts). When the working tree holds
Git LFS pointers for the datasets, the objects are read from the repository's LFS store (sha256 checked).

``--kotlin-tables`` prints the generated tables of ``app/.../mt/glossary/PyUnicode.kt`` instead.

Run from AppProduct:  ..\\.venv\\Scripts\\python.exe -I tools\\mt\\glossary_fixtures.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
REPO = APP.parent
CORE9 = REPO / "Core" / "local_experiments" / "9th core"
BUNDLE = CORE9 / "jobs" / "phase03" / "a10-10-20261207-001" / "lookup" / "package.json"
# Pinned by docs/contracts/mt_package_v3.md (manifest glossary.sha256) and Core's lookup report.
BUNDLE_SHA256 = "5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472"
GENERAL = REPO / "Core" / "data" / "processed" / "general_validation_en_vi" / "general_validation.jsonl"
IT_VALIDATION = REPO / "Core" / "data" / "processed" / "it_en_vi" / "validation.jsonl"
STUDENT_V1 = APP / "evidence" / "phase04" / "mt_export_q4r"
OUT = APP / ".cache" / "mt" / "fixtures"

# Core's matcher is imported, never copied: keep Core's tree untouched (no __pycache__).
sys.dont_write_bytecode = True
sys.path.insert(0, str(CORE9 / "src"))
from core9.phase03.lookup import lookup  # noqa: E402

LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"


def read_bytes(path: Path) -> bytes:
    """File bytes; a Git LFS pointer is resolved from the repository's LFS object store."""
    data = path.read_bytes()
    if not data.startswith(LFS_POINTER):
        return data
    oid = re.search(rb"oid sha256:([0-9a-f]{64})", data).group(1).decode()
    size = int(re.search(rb"size (\d+)", data).group(1))
    obj = REPO / ".git" / "lfs" / "objects" / oid[:2] / oid[2:4] / oid
    if not obj.is_file():
        raise SystemExit(f"{path} is a Git LFS pointer and {obj} is missing: run git lfs pull")
    blob = obj.read_bytes()
    if len(blob) != size or hashlib.sha256(blob).hexdigest() != oid:
        raise SystemExit(f"LFS object {obj} does not match its pointer")
    return blob


def jsonl(path: Path) -> list[dict]:
    # split("\n"), not splitlines(): U+2028, U+0085 and U+001C-U+001E may sit raw inside JSON strings.
    return [json.loads(line) for line in read_bytes(path).decode("utf-8").split("\n") if line.strip()]


# ---------------------------------------------------------------------------------------------- synthetic texts

EN_TEMPLATES = ["Please check the {} before the release.", "{}: see the notes below.",
                "We updated the {}, then restarted the service."]
VI_TEMPLATES = ["Hãy kiểm tra {} trước khi phát hành.", "{}: xem ghi chú bên dưới.",
                "Chúng tôi đã cập nhật {}, rồi khởi động lại dịch vụ."]
# Separators that are not a letter, digit, "_", "+" or "#": the term still matches.
WRAPS = ["({})", "\"{}\"", "'{}'", "[{}]", "«{}»", "“{}”", "{}.", "{}…", "{}!?", "{}-based", "pre-{}", "{0}/{0}",
         "{0}–{0}", "<{}>", "*{}*", "{};", "@{}", "${}", "{}%", "{}'s", "{}’s", "¿{}?", "{}​", "﻿{}",
         "{}­", "{}️", "🔥{}🔥", "📦 {}", "1️⃣ {}", "{} 👍🏽", "👨‍💻{}", "́{}",
         "{}́", "{}̣ x", "{}⃝", "{}ͅ"]
# Neighbours that block the match: letters, digits (also non-ASCII and non-BMP ones), "_", "+", "#".
BLOCKED = ["{}_x", "x_{}", "{}2", "2{}", "{}++", "+{}", "#{}", "{}#", "{}s", "x{}", "{}²", "{}Ⅻ", "{}ª", "𝐀{}",
           "{}𝟏", "{}٣", "{}ǅ", "ʰ{}", "{}〇", "{}一", "{}ß", "{}é"]
# Whitespace runs inside multi-word terms (Python str.isspace), and look-alikes that are not whitespace.
SPACES = ["  ", "\t", " ", "\n", " \r\n ", "　", " ", " ", "\u0085", "\u001f", " ",
          " ", " \t   ", "​", "﻿", "᠎", "_", "-"]


def alternate_case(text: str) -> str:
    return "".join(c.upper() if i % 2 else c.lower() for i, c in enumerate(text))


def special_folds(term: str) -> list[str]:
    """Spellings that only full case folding (not lowercase) maps back to the term, and near misses."""
    out = []
    for old, new in [("ss", "ß"), ("ss", "ẞ"), ("fi", "ﬁ"), ("fl", "ﬂ"), ("ff", "ﬀ"), ("st", "ﬆ"), ("s", "ſ"),
                     ("k", "K"), ("K", "K"), ("i", "İ"), ("i", "ı"), ("a", "Ａ"), ("e", "é"),
                     ("đ", "Ð"), ("đ", "Đ"), ("ơ", "ơ"), ("ệ", "ệ"), ("ệ", "ệ"),
                     ("ư", "ư"), ("ả", "ả"), ("ũ", "ũ")]:
        if old in term:
            out.append(term.replace(old, new, 1))
    return out


def term_texts(entries: list[dict], language: str) -> list[tuple[str, str]]:
    """(tag, text) built around the terms of one language."""
    terms = [e["term"] for e in entries if e["language"] == language]
    templates = EN_TEMPLATES if language == "en" else VI_TEMPLATES
    out: list[tuple[str, str]] = []
    for i, term in enumerate(terms[::3]):
        sentence = templates[i % len(templates)]
        out.append(("term", sentence.format(term)))
        out.append(("upper", sentence.format(term.upper())))
        out.append(("title", sentence.format(term.title())))
        out.append(("alternate", sentence.format(alternate_case(term))))
        out.append(("nfd", unicodedata.normalize("NFD", sentence.format(term.upper() if i % 2 else term))))
        out.append(("nfkd", unicodedata.normalize("NFKD", sentence.format(term))))
        if " " in term:
            for j in range(3):
                out.append(("space", sentence.format(term.replace(" ", SPACES[(i * 3 + j) % len(SPACES)]))))
        out.append(("wrap", WRAPS[i % len(WRAPS)].format(term)))
        out.append(("wrap", templates[(i + 1) % len(templates)].format(WRAPS[(i + 7) % len(WRAPS)].format(term))))
        out.append(("blocked", BLOCKED[i % len(BLOCKED)].format(term)))
        out.append(("blocked", sentence.format(BLOCKED[(i + 5) % len(BLOCKED)].format(term))))
        for spelled in special_folds(term)[:3]:
            out.append(("fold", sentence.format(spelled)))
        out.append(("edges", f"   {term}   "))
        out.append(("edges", f"\t{term.upper()}\n"))
    return out


def overlap_texts(entries: list[dict], language: str) -> list[tuple[str, str]]:
    """Two terms sharing a word ("access request" + "request ID") and a term inside a longer one."""
    terms = [e["term"] for e in entries if e["language"] == language]
    by_first: dict[str, list[str]] = {}
    for t in terms:
        by_first.setdefault(t.split()[0].casefold(), []).append(t)
    out = []
    for a in terms:
        words = a.split()
        if len(words) < 2:
            continue
        for b in by_first.get(words[-1].casefold(), [])[:2]:
            if b != a and len(b.split()) > 1:
                joined = a + " " + " ".join(b.split()[1:])
                out.append(("overlap", ("Xem " if language == "vi" else "See ") + joined + "."))
        if len(out) >= 160:
            break
    longer = [t for t in terms if len(t.split()) >= 3]
    for t in longer[:60]:
        out.append(("nested", t + " " + t.split()[0] + " " + " ".join(t.split()[1:])))
    return out


def long_texts(entries: list[dict], language: str) -> list[tuple[str, str]]:
    """About 500-character texts holding many terms (the app's R02 limit)."""
    terms = [e["term"] for e in entries if e["language"] == language]
    link = [" và ", ", ", "; sau đó ", " hoặc "] if language == "vi" else [" and ", ", ", "; then ", " or "]
    out = []
    for start in range(0, 400, 23):
        parts, i = [], start
        while sum(len(p) for p in parts) < 470:
            parts.append(terms[i % len(terms)] + link[i % len(link)])
            i += 37
        out.append(("long", "".join(parts)[:500]))
    return out


def synthetic_entry_rows() -> list[dict]:
    """Rows matched against their own entries: terms the bundle does not have (Core's own unit test included)."""
    def entry(term: str, language: str = "en") -> dict:
        return {"term": term, "language": language, "translation": "GIẢ LẬP", "definition_en": "SYNTHETIC",
                "definition_vi": "GIẢ LẬP", "groups": []}

    symbols = [entry(t) for t in ("C", "C++", "C#", "data base", "database", "strasse", "F#", "C++20", "#general",
                                  "retry_limit", "API_KEY", "HTTP 404", "IPv6", "x86_64", "Node.js", ".NET",
                                  "Data base", "  data   base ", "e-mail", "50%", "A/B test")]
    vietnamese = [entry(t, "vi") for t in ("cửa sổ", "cửa", "cưa sở chính", "Đường dẫn",
                                           "mã", "mã nguồn", "ĐIỀU KHIỂN", "bảng điều khiển")] + [entry("Mở")]
    rows = []
    for text in ["C++ C# C C++17 PC# data  base DATABASE Straße CỬA SỔ. cửa sổn",
                 "F# and C++20 code; see #general and ##general and a#general.",
                 "Set retry_limit=3 and retry_limit_total; the API_KEY, x_API_KEY and API_KEY2 values.",
                 "HTTP 404 error, HTTP 4040, HTTP  404, http\t404!", "IPv6-only, IPv64, IPV6 and ipv6.",
                 "x86_64 build, x86_64_v2, (x86_64)", "Node.js, NODE.JS and Node.jsx; .NET and A.NET.",
                 "Data base: the data base and the DATA BASE.", "  data base  and data base",
                 "e-mail, E-Mail and e-mails", "50% and 150% and 50%%", "A/B test, a/b testing, A/B tests",
                 "Strasse, STRAẞE, straße", "C++ C+ C+++", "C ++ and C# 2"]:
        rows.append({"source": "synthetic:symbols", "text": text, "language": "en", "entries": symbols})
    for text in ["Mở cửa sổ.", unicodedata.normalize("NFD", "Mở cửa sổ chính, cửa hàng và cửa sổn."),
                 "CỬA SỔ CHÍNH và cửa", "Mã nguồn, mã, MÃ NGUỒN mới; mãnguồn", "Đường dẫn và đường DẪN",
                 "Bảng điều khiển, ĐIỀU KHIỂN và điều khiển từ xa",
                 unicodedata.normalize("NFD", "BẢNG ĐIỀU KHIỂN của cửa sổ")]:
        rows.append({"source": "synthetic:vietnamese", "text": text, "language": "vi", "entries": vietnamese})
    return rows


def generic_texts() -> list[tuple[str, str, str]]:
    """(tag, language, text) corner cases independent of the terms."""
    out = []
    for language in ("en", "vi"):
        for text in ["", " ", "\t\n", "...", "API", "api", "Api.", "APIs", "the API", "API call", "API​call",
                     "API  call", "API\r\ncall", "GPS, Wi-Fi, email và check-in", "Wi‑Fi", "Wi-Fi.", "e-mail",
                     "patient's record", "patient’s record", "single sign-on", "single sign‑on", "PIN: 1234",
                     "SMS/PIN", "mã PIN", "mã QR và QR code", "Bảng điều khiểń mới", "🔥API🔥 và mã",
                     "𝐀𝐏𝐈 và API", "ＡＰＩ và API", "ΣΑΣ API ς", "ǅ API ǈ", "Ꭰ API ꭰ", "ﬃ API", "İ API ı"]:
            out.append(("generic", language, text))
    return out


# ---------------------------------------------------------------------------------------------- rows

def row(source: str, text: str, language: str, entries: list[dict], own_entries: list[dict] | None = None) -> dict:
    result = lookup(text, language, own_entries if own_entries is not None else entries)
    assert result["text"] == text, "Core lookup must not change B"
    matches = [{"start": m["start"], "end": m["end"], "substring": text[m["start"]:m["end"]],
                "term": m["entry"]["term"], "entry_language": m["entry"]["language"]} for m in result["matches"]]
    out = {"source": source, "text": text, "language": language, "matches": matches}
    if own_entries is not None:
        out["entries"] = own_entries
    return out


def build_rows(entries: list[dict]) -> list[dict]:
    rows: list[dict] = []
    general = jsonl(GENERAL)
    for i, r in enumerate(general):
        for language in ("en", "vi"):
            rows.append(row("general_validation:" + language, r[language], language, entries))
        if i % 5 == 0:
            rows.append(row("general_validation:vi-as-en", r["vi"], "en", entries))
    it_rows = jsonl(IT_VALIDATION)
    for i, r in enumerate(it_rows[::10]):
        for language in ("en", "vi"):
            rows.append(row("it_validation:" + language, r[language + "_clean"], language, entries))
        if i % 5 == 0:
            rows.append(row("it_validation:vi-as-en", r["vi_clean"], "en", entries))
            rows.append(row("it_validation:en-as-vi", r["en_clean"], "vi", entries))
    for path in sorted(STUDENT_V1.glob("*.predictions.jsonl")):
        language = "vi" if path.name.startswith("en_to_vi") else "en"
        for r in jsonl(path)[::10]:
            rows.append(row("student_v1:" + path.name.split(".")[0], r["prediction"], language, entries))
    for language in ("en", "vi"):
        for tag, text in term_texts(entries, language) + overlap_texts(entries, language) + long_texts(entries, language):
            rows.append(row("synthetic:" + tag, text, language, entries))
    for tag, language, text in generic_texts():
        rows.append(row("synthetic:" + tag, text, language, entries))
    for r in synthetic_entry_rows():
        rows.append(row(r["source"], r["text"], r["language"], entries, r["entries"]))
    return rows


# ---------------------------------------------------------------------------------------------- unicode facts

def code_points():
    return (cp for cp in range(0x110000) if not 0xD800 <= cp <= 0xDFFF)


def ranges(cps) -> list[list[int]]:
    out: list[list[int]] = []
    for cp in cps:
        if out and out[-1][1] == cp - 1:
            out[-1][1] = cp
        else:
            out.append([cp, cp])
    return out


def unicode_facts() -> dict:
    return {
        "python": sys.version.split()[0],
        "unidata_version": unicodedata.unidata_version,
        "combining_ranges": ranges(cp for cp in code_points() if unicodedata.combining(chr(cp))),
        "alnum_ranges": ranges(cp for cp in code_points() if chr(cp).isalnum()),
        "whitespace": [cp for cp in code_points() if chr(cp).isspace()],
        "casefold": {str(cp): [ord(c) for c in chr(cp).casefold()] for cp in code_points() if chr(cp).casefold() != chr(cp)},
        "nfc": {str(cp): [ord(c) for c in unicodedata.normalize("NFC", chr(cp))]
                for cp in code_points() if unicodedata.normalize("NFC", chr(cp)) != chr(cp)},
    }


def cherokee(cp: int) -> bool:
    return 0x13A0 <= cp <= 0x13F5 or 0x13F8 <= cp <= 0x13FD or 0xAB70 <= cp <= 0xABBF


def kotlin_tables() -> str:
    """The two tables of PyUnicode.kt: combining ranges, and the foldings Character.toLowerCase does not give."""
    comb = ranges(cp for cp in code_points() if unicodedata.combining(chr(cp)))
    flat = [f"0x{v:X}" for r in comb for v in r]
    lines = ["    private val COMBINING = intArrayOf("]
    for i in range(0, len(flat), 12):
        lines.append("        " + ", ".join(flat[i:i + 12]) + ",")
    lines.append("    )")
    special = [cp for cp in code_points() if not cherokee(cp)
               and (chr(cp).casefold() != chr(cp).lower() or len(chr(cp).lower()) != 1)]
    items = [f"{cp:X}:" + " ".join(f"{ord(c):X}" for c in chr(cp).casefold()) for cp in special]
    lines.append("    private const val SPECIAL_FOLDS =")
    for i in range(0, len(items), 8):
        lines.append('        "' + ";".join(items[i:i + 8]) + (';" +' if i + 8 < len(items) else '"'))
    return "\n".join(lines) + f"\n// {len(comb)} combining ranges, {len(special)} special foldings, " \
                              f"Python {sys.version.split()[0]}, Unicode {unicodedata.unidata_version}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--kotlin-tables", action="store_true", help="print the generated tables of PyUnicode.kt")
    args = ap.parse_args()
    if args.kotlin_tables:
        print(kotlin_tables())
        return 0

    raw = BUNDLE.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != BUNDLE_SHA256:
        raise SystemExit(f"{BUNDLE} sha256 {digest} != pinned {BUNDLE_SHA256}")
    bundle = json.loads(raw)
    entries = bundle["entries"]

    t0 = time.perf_counter()
    rows = build_rows(entries)
    seconds = time.perf_counter() - t0

    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUNDLE, OUT / "glossary.json")
    with (OUT / "glossary_lookup.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (OUT / "glossary_unicode.json").write_text(json.dumps(unicode_facts()), encoding="utf-8")

    by_source: dict[str, int] = {}
    for r in rows:
        key = r["source"].split(":")[0] + ":" + r["source"].split(":")[1].split("-")[0]
        by_source[key] = by_source.get(key, 0) + 1
    matched = sum(1 for r in rows if r["matches"])
    print(json.dumps({"rows": len(rows), "rows_with_matches": matched, "matches": sum(len(r["matches"]) for r in rows),
                      "by_source": by_source, "lookup_seconds": round(seconds, 1), "bundle_sha256": digest,
                      "python": sys.version.split()[0], "unidata_version": unicodedata.unidata_version,
                      "out": str(OUT)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
