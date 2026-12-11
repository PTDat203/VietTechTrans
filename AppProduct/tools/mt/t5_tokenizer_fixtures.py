"""Tokenizer files and JVM parity fixtures for the Core 9th A10/10 T5 tokenizer (contract mt_package_v3 §2, §5, §8).

`export_tokenizer_files` writes what the Kotlin `T5Tokenizer` (app/.../mt/t5/T5Tokenizer.kt) loads: vocab.txt (line i =
token id i), merges.txt ("a b" per line in rank order), charsmap.bin (the Precompiled normalizer's charsmap) and
meta.json. package_mt.py uses it for assets/mt/tokenizer/, this CLI for the JVM test fixtures. It refuses a
tokenizer.json whose pipeline differs from the one the Kotlin port implements, so a Core change cannot drift silently.

The CLI writes (not committed, like the model):
  .cache/mt/fixtures/t5_tokenizer/{vocab.txt,merges.txt,charsmap.bin,meta.json}
  .cache/mt/fixtures/t5_tokenizer.jsonl   rows {"text", "ids"} (encode) and {"decode_ids", "text"} (decode), plus "kind"
with Hugging Face `T5TokenizerFast` (transformers 4.57.6 / tokenizers 0.22, loaded like Core) on: edge cases, all General
Validation sentences, every 4th IT Validation sentence and golden_prompts.json (each with its "en: "/"vi: " prefix);
normalizer probes (every code point, the grapheme-cluster rules); vocabulary and fuzz rows; decode rows for every encode
row and for synthetic id lists. T5TokenizerParityTest asserts every row.

Why the probes: tokenizers' Precompiled normalizer walks extended grapheme clusters (unicode-segmentation, Unicode 16.0
in tokenizers 0.22) and replaces a cluster shorter than 6 UTF-8 bytes by the mapping of its *shortest* charsmap prefix
("e" U+0302 U+0301 -> "ê"), unlike SentencePiece's longest match; the Kotlin port embeds a grapheme-break table made by
`grapheme_table()` (--kotlin-grapheme-table).

Usage (repo venv):
  python -I tools/mt/t5_tokenizer_fixtures.py [--candidate DIR]
  python -I tools/mt/t5_tokenizer_fixtures.py --kotlin-grapheme-table
"""
from __future__ import annotations

import argparse
import base64
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
REPO = APP.parent
CORE = REPO / "Core"
CANDIDATE = CORE / "local_experiments/9th core/jobs/phase03/a10-10-20261207-001/candidate"
FIXTURES = APP / ".cache/mt/fixtures"
PREFIX = {"en": "en: ", "vi": "vi: "}
REPLACE_PATTERN = " {2,}"
METASPACE = {"type": "Metaspace", "replacement": "\u2581", "prepend_scheme": "always", "split": True}


class UnsupportedTokenizer(ValueError):
    """tokenizer.json uses a feature the Kotlin port does not implement."""


def _require(cond: bool, what: str) -> None:
    if not cond:
        raise UnsupportedTokenizer(f"tokenizer.json: {what} (the Kotlin T5Tokenizer would not match Hugging Face)")


def check_supported(tj: dict) -> None:
    """The pipeline the Kotlin port implements (contract §5); anything else must fail before packaging."""
    _require(tj.get("truncation") is None and tj.get("padding") is None, "truncation/padding must be off")
    norm = tj.get("normalizer") or {}
    _require(norm.get("type") == "Sequence" and len(norm.get("normalizers", [])) == 2, "normalizer must be Sequence[Precompiled, Replace]")
    pre, rep = norm["normalizers"]
    _require(pre.get("type") == "Precompiled" and pre.get("precompiled_charsmap"), "first normalizer must be Precompiled")
    _require(rep == {"type": "Replace", "pattern": {"Regex": REPLACE_PATTERN}, "content": " "}, "second normalizer must be Replace(' {2,}' -> ' ')")
    _require(tj.get("pre_tokenizer") == METASPACE, "pre_tokenizer must be Metaspace(▁, always, split)")
    _require(tj.get("decoder") == METASPACE, "decoder must be Metaspace(▁, always, split)")
    model = tj.get("model") or {}
    _require(model.get("type") == "BPE" and model.get("dropout") is None and model.get("byte_fallback") is False
             and model.get("ignore_merges") is False and model.get("continuing_subword_prefix") is None
             and model.get("end_of_word_suffix") is None and isinstance(model.get("fuse_unk"), bool)
             and model.get("unk_token") in model.get("vocab", {}), "model must be plain BPE (no dropout/byte fallback/affixes)")
    post = tj.get("post_processor") or {}
    _require(post.get("type") == "TemplateProcessing"
             and post.get("single") == [{"Sequence": {"id": "A", "type_id": 0}}, {"SpecialToken": {"id": "</s>", "type_id": 0}}]
             and post.get("special_tokens", {}).get("</s>", {}).get("ids") == [model.get("vocab", {}).get("</s>")],
             "post_processor must append </s>")
    vocab = model["vocab"]
    for tok in tj.get("added_tokens", []):
        _require(tok.get("special") is True and tok.get("normalized") is False and not tok.get("lstrip") and not tok.get("rstrip")
                 and not tok.get("single_word") and vocab.get(tok.get("content")) == tok.get("id"),
                 f"added token {tok.get('content')!r} must be special, not normalized, without strip/single_word, in the vocab")


def export_tokenizer_files(tokenizer_json: Path, out_dir: Path, *, meta_file: bool = True) -> dict:
    """Write vocab.txt, merges.txt, charsmap.bin (and meta.json unless meta_file=False, e.g. when the manifest carries
    the same fields) for the Kotlin T5Tokenizer; return the meta dict
    {vocab_size, pad_id, eos_id, unk_id, fuse_unk, special_tokens: [{id, content}], replace_pattern}."""
    tj = json.loads(Path(tokenizer_json).read_text(encoding="utf-8"))
    check_supported(tj)
    model = tj["model"]
    vocab: dict[str, int] = model["vocab"]
    tokens = sorted(vocab, key=vocab.get)
    if [vocab[t] for t in tokens] != list(range(len(tokens))):
        raise UnsupportedTokenizer("tokenizer.json: vocab ids are not 0..V-1")
    bad = [t for t in tokens if "\n" in t or "\r" in t]
    if bad:
        raise UnsupportedTokenizer(f"tokenizer.json: tokens contain a line break: {bad[:5]!r}")
    merges = [m.split(" ") if isinstance(m, str) else list(m) for m in model["merges"]]
    for parts in merges:
        if len(parts) != 2 or any(not p or " " in p for p in parts):
            raise UnsupportedTokenizer(f"tokenizer.json: merge {parts!r} is not two parts without spaces")
        if parts[0] not in vocab or parts[1] not in vocab or parts[0] + parts[1] not in vocab:
            raise UnsupportedTokenizer(f"tokenizer.json: merge {parts!r} uses a token outside the vocab")
    specials = [{"id": t["id"], "content": t["content"]} for t in tj["added_tokens"]]
    contents = {s["content"]: s["id"] for s in specials}
    if "<pad>" not in contents:
        raise UnsupportedTokenizer("tokenizer.json: no <pad> token")
    meta = {
        "vocab_size": len(tokens),
        "pad_id": contents["<pad>"],
        "eos_id": tj["post_processor"]["special_tokens"]["</s>"]["ids"][0],
        "unk_id": vocab[model["unk_token"]],
        "fuse_unk": model["fuse_unk"],
        "special_tokens": specials,
        "replace_pattern": REPLACE_PATTERN,
    }
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "vocab.txt").write_text("\n".join(tokens) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "merges.txt").write_text("".join(f"{a} {b}\n" for a, b in merges), encoding="utf-8", newline="\n")
    (out_dir / "charsmap.bin").write_bytes(base64.b64decode(tj["normalizer"]["normalizers"][0]["precompiled_charsmap"]))
    if meta_file:
        (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return meta


def fixture_rows(tok, texts: list[str]) -> list[dict]:
    """Encode rows; `text` is the full tokenizer input (prefix included), ids include the trailing </s>."""
    ids = tok(list(texts))["input_ids"] if texts else []
    return [{"text": t, "ids": i} for t, i in zip(texts, ids)]


def decode_rows(tok, id_lists: list[list[int]]) -> list[dict]:
    """Decode rows as Core decodes generated ids (skip_special_tokens=True; no cleanup in this tokenizer_config)."""
    return [{"decode_ids": list(ids), "text": tok.decode(list(ids), skip_special_tokens=True)} for ids in id_lists]


# ---------------------------------------------------------------- texts

EDGE_CASES = [
    "", " ", "   ", "  Hello   world  ", "Hello", "hello world", "HELLO WORLD", "Hello, World!", "a  b", "a   b    c",
    "\tTab\tseparated\t", "line1\nline2", "line1\r\nline2", "cr\ronly", "\n\n\n", " \t \n ", "\r\n", "\u000b\u000c vertical",
    "non\u00a0breaking\u00a0space", "\u00a0\u00a0lead nbsp", "narrow\u202fnbsp and\u2009thin\u2003em", "ideographic\u3000space",
    "zero\u200bwidth\u200bspace", "zw\u200cnj and zw\u200dj", "\ufeffBOM at start", "BOM\ufeffinside", "\u200e\u200fmarks",
    "soft\u00adhyphen", "word\u2060joiner", "\u0000 nul", "\u0001\u0002 controls", "del\u007f", "nel\u0085c1", "ls\u2028ps\u2029",
    "Vie\u0323\u0302t Nam", "Tie\u0302\u0301ng Vie\u0323\u0302t co\u0301 da\u0302\u0301u", "e\u0301 a\u0300 o\u0303 u\u031b\u0303",
    "Tôi đang học tiếng Việt ở Hà Nội.", "Đây là một câu tiếng Việt có đầy đủ dấu: ắ ằ ẳ ẵ ặ ấ ầ ẩ ẫ ậ ế ề ể ễ ệ ố ồ ổ ỗ ộ ớ ờ ở ỡ ợ ứ ừ ử ữ ự.",
    "ĐƯỜNG PHỐ HÀ NỘI", "Ư ư Ơ ơ Đ đ", "ê\u0301 (composed base + combining)", "\u00b2\u0301 \uff21\u0301 \u1d49\u0327",
    "Ｈｅｌｌｏ　Ｗｏｒｌｄ！１２３", "ﬁ ﬂ ﬀ ﬃ ﬄ ﬅ ﬆ", "Ⅰ Ⅱ Ⅲ Ⅳ Ⅻ ⅷ ⅿ", "x² + y³ = z⁴", "H₂O CO₂", "½ ¼ ¾ ⅓ ⅞", "™ ℃ ℉ № ㎏ ㎞ ㎡ ℡",
    "①②③ ⑴ ⒜ Ⓐ", "ｶﾀｶﾅ ﾊﾟﾊﾞ", "㍻ ㋿ ㈱", "ǅ ǈ ǋ ǲ", "ſt ſ", "µ Ω Å K", "…", "‼ ⁇ ⁈ ⁉",
    "\U0001F44D", "\U0001F44D\U0001F3FD", "\U0001F468\u200d\U0001F469\u200d\U0001F467\u200d\U0001F466", "\u2764\ufe0f",
    "\U0001F3F3\ufe0f\u200d\U0001F308", "\U0001F1FB\U0001F1F3 \U0001F1FA\U0001F1F8", "#\ufe0f\u20e3 1\ufe0f\u20e3", "\U0001F600\U0001F603\U0001F604",
    "I \u2764 NY", "\U0001F9D1\U0001F3FF\u200d\U0001F4BB", "\u00a9\u200d\u203c\u0301", "\U0001F1FB\U0001F1F3\U0001F1FA",
    "中文测试", "日本語のテキスト", "한국어 텍스트", "\u1100\u1161\u11a8 jamo", "مرحبا بالعالم", "سَلَامٌ", "สวัสดีครับ", "น้ำ ทำ",
    "नमस्ते दुनिया", "क्षत्रिय", "क्\u0958\u0301", "\u0600\u00b2\u0301", "שָׁלוֹם", "Привет мир", "Γειά σου κόσμε", "ᾍ ᾯ",
    "</s>", "<pad>", "<unk>", "<extra_id_0>", "<extra_id_47>", "<extra_id_48>", "<extra_id_", "<extra_id_1", "a</s>b",
    "</s></s>", "<pad><unk></s>", " </s> ", "x <extra_id_0> y", "<</s>>", "<s>", "</S>", "＜/s＞", "</s", "<pad", "pad>",
    "en: already prefixed", "vi: đã có tiền tố", "en:", "vi:",
    "https://example.com/path?q=1&r=2#frag", "http://localhost:8080/api/v1/users", "user.name+tag@example.co.uk",
    "def f(x): return x**2", "for (int i = 0; i < n; i++) { sum += a[i]; }", "SELECT * FROM users WHERE id = 42;",
    "git commit -m \"fix: bug\"", "C:\\Program Files\\App\\app.exe", "`npm install --save-dev`", "<div class=\"x\">Hi</div>",
    "3.14159", "1,234,567.89", "1.234.567,89", "-42", "2026-12-10", "10:30 AM", "100%", "$5.99", "€10", "₫50.000", "0x1F",
    "...", "!?!?", "???", "—", "–", "“quoted”", "‘single’", "«guillemets»", "(…)", "''", "\"\"", "!!!", "----", "____",
    "\u2581", "\u2581\u2581", "a\u2581b", "\u2581leading", "trailing\u2581", "a \u2581 b",
    "  leading", "trailing  ", " both ", "  ", "\t", "\n",
    "a" * 500, "Supercalifragilistic" * 25, "ệ" * 500, "x" * 499 + " y", "中" * 500, "\U0001F600" * 125,
    "iPhone", "macOS", "JavaScript", "camelCaseIdentifier", "snake_case_name", "ALLCAPS", "MiXeD CaSe", "McDonald's", "O'Neil",
]

PREPEND_SUPPLEMENTARY = [0x110BD, 0x110CD, 0x111C2, 0x111C3, 0x1193F, 0x11941, 0x11A3A, 0x11A84, 0x11A89, 0x11D46, 0x11F02, 0x113D1]
SUPPLEMENTARY_RANGES = [(0x10000, 0x10080), (0x11000, 0x11080), (0x1D400, 0x1D800), (0x1EE00, 0x1EF00), (0x1F100, 0x1F300),
                        (0x1F300, 0x1FB00), (0x1FBF0, 0x1FC00), (0x20000, 0x20010), (0x2F800, 0x2FA20), (0xE0000, 0xE0080),
                        (0xE0100, 0xE01F0), (0xF0000, 0xF0010), (0x10FFF0, 0x110000)]


def _read_jsonl(path: Path) -> list[dict] | None:
    """Rows of a JSONL file, or None when it is missing or a git-lfs pointer."""
    if not path.is_file():
        return None
    try:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except json.JSONDecodeError:
        return None


def general_validation() -> list[tuple[str, str]]:
    """(en, vi) General Validation pairs: Core's JSONL, else the sources recorded in evidence/phase04/mt_export_q4r."""
    rows = _read_jsonl(CORE / "data/processed/general_validation_en_vi/general_validation.jsonl")
    if rows and {"en", "vi"} <= rows[0].keys():
        return [(r["en"], r["vi"]) for r in rows]
    ev = APP / "evidence/phase04/mt_export_q4r"
    en = _read_jsonl(ev / "en_to_vi_general_validation.predictions.jsonl")
    vi = _read_jsonl(ev / "vi_to_en_general_validation.predictions.jsonl")
    if not en or not vi or [r["row_id"] for r in en] != [r["row_id"] for r in vi]:
        return []
    return [(a["source"], b["source"]) for a, b in zip(en, vi)]


def it_validation() -> list[tuple[str, str]]:
    """(en, vi) IT Validation pairs from Core (JSONL, else parquet)."""
    folder = CORE / "data/processed/it_en_vi"
    rows = _read_jsonl(folder / "validation.jsonl")
    if rows:
        return [(r["en_clean"], r["vi_clean"]) for r in rows]
    if (folder / "validation.parquet").is_file():
        import pandas as pd

        df = pd.read_parquet(folder / "validation.parquet", columns=["en_clean", "vi_clean"])
        return list(zip(df["en_clean"].tolist(), df["vi_clean"].tolist()))
    return []


def _chunks(units: list[str], size: int, sep: str = " ") -> list[str]:
    return [sep.join(units[i:i + size]) for i in range(0, len(units), size)]


def probe_texts(vocab_tokens: list[str], charsmap_singles: list[int]) -> dict[str, list[str]]:
    """Normalizer/BPE probes (without prefix): every code point, the grapheme-cluster rules that change what the
    Precompiled step maps, every vocabulary token, and seeded fuzz."""
    rnd = random.Random(20261210)
    valid = [cp for cp in range(0x1, 0x10000) if not 0xD800 <= cp <= 0xDFFF]
    supplementary = sorted({cp for a, b in SUPPLEMENTARY_RANGES for cp in range(a, b)} | set(PREPEND_SUPPLEMENTARY)
                           | set(range(0x10000, 0x110000, 97)))
    out: dict[str, list[str]] = {}
    out["probe_codepoints"] = _chunks([chr(c) for c in valid + supplementary], 128)
    # "²" has a charsmap entry: a following char that joins its cluster (Extend, ZWJ, SpacingMark) is dropped.
    out["probe_join"] = _chunks(["\u00b2" + chr(c) for c in valid if c >= 0x80], 128)
    # Entry chars + combining acute / + "a": Control (GB4) and Prepend (GB9b) decide whether the mark is dropped.
    out["probe_entry"] = _chunks([chr(c) + "\u0301" for c in charsmap_singles], 128) + _chunks([chr(c) + "a" for c in charsmap_singles], 128)
    # A Prepend char pulls "²" + U+0301 into a 6-byte cluster (mapped per char), otherwise "²́" maps to "2".
    out["probe_prepend"] = _chunks([chr(c) + "\u00b2\u0301" for c in valid if c >= 0x80] + [chr(c) + "\u00b2\u0301" for c in supplementary], 128)
    rules = []
    for cons in ["\u0958", "\u0959", "\u09dc", "\u09dd", "\u09df", "\u0b5c", "\u0b5d", "\u0a59", "\u0a33"]:
        for lead in ["\u0915\u094d", "\u0995\u09cd", "\u0b15\u0b4d", "\u0a15\u0a4d", "\u0915\u094d\u200d", "\u0915\u0901\u094d",
                     "\u0915\u094d\u0901", "\u0915\u093c\u094d", "\u0915\u200c\u094d", "\u1000\u1039", "\u0915"]:
            rules.append(lead + cons + "\u0301")  # GB9c: conjunct consonant joins the cluster
    for ep in ["\u00a9", "\u00ae", "\u203c", "\u2049", "\u2122", "\u2139", "\U0001F600", "\u24c2"]:
        for mid in ["\u200d", "\u0301\u200d", "\ufe0f\u200d", "\u200c\u200d", ""]:
            for ep2 in ["\u203c", "\u2049", "\u2122", "\u2139", "\u24c2", "\u3297"]:
                rules.append(ep + mid + ep2 + "\u0301")  # GB11: ExtPict Extend* ZWJ x ExtPict
    rules += ["\r\n\u0301", "\r\u0301", "\u1100\u1161\u0301", "\uac00\u11a8\u0301", "\U0001F1FB\U0001F1F3\U0001F1FA\u0301"]
    out["probe_rules"] = rules
    # GB11 per code point: after an Extended_Pictographic x, x ZWJ U+203C U+0301 is one 6+ byte cluster (mapped per
    # code point, the accent kept); otherwise the cluster U+203C U+0301 maps to "!!" as a whole and the accent is dropped.
    pict_area = [c for c in range(0xA0, 0x3400) if not 0xD800 <= c <= 0xDFFF] + list(range(0x1F000, 0x20000))
    out["probe_pictographic"] = _chunks([chr(c) + "\u200d\u203c\u0301" for c in pict_area], 128)
    pool = list("aeiouAEIOUxyz ,.") + ["\u0301", "\u0302", "\u0323", "\u0303", "\u0309", "\u031b", "\u0306", "\u200d", "\u200c",
            "\u200b", "\ufeff", "\u00a0", "\u3000", "\r", "\n", "\t", "\u00b2", "\uff21", "\ufb01", "\u2167", "\u1100", "\u1161",
            "\u11a8", "\uac00", "\U0001F1FB", "\U0001F1F3", "\U0001F44D", "\U0001F3FD", "\u2764", "\ufe0f", "\u0915", "\u094d",
            "\u0958", "\u0600", "\u0e33", "\u0e01", "\u0627", "\u064b", "\u4e2d", "\u2581", "\u0000", "\u0085", "\u2028", "\u00ad",
            "ệ", "ư", "đ", "Đ", "</s>", "<pad>", "<unk>", "<extra_id_0>", "<", ">", "  ", "   "]
    out["fuzz"] = ["".join(rnd.choice(pool) for _ in range(rnd.randint(1, 24))) for _ in range(2000)]
    out["vocab"] = _chunks([t.replace("\u2581", " ") for t in vocab_tokens], 64)
    pieces = [t.replace("\u2581", "") for t in vocab_tokens if t.replace("\u2581", "")]
    words = ["".join(rnd.choice(pieces) for _ in range(rnd.randint(2, 6))) for _ in range(5000)]
    out["bpe_fuzz"] = _chunks(words, 32)
    return out


def synthetic_id_lists(tok, vocab_size: int) -> list[list[int]]:
    """Generated-output shapes: leading decoder start, specials, unk, extra ids, leading spaces, the output prefix."""
    t = tok.convert_tokens_to_ids
    sp, vi, en, colon = t("\u2581"), t("\u2581vi"), t("\u2581en"), t(":")
    xin, chao, hello = t("\u2581Xin"), t("\u2581chào"), t("\u2581Hello")
    lists = [[], [0], [1], [2], [0, 1], [0, 0, 1], [2, 2, 2], [0, 2, 1], [50000], [50047], [50000, 50047, 50020],
             [0, vi, colon, xin, chao, 1], [vi, colon, xin, chao], [0, en, colon, hello, 1], [en, colon, hello],
             [0, vi, colon, sp, xin, 1], [colon], [colon, colon], [vi], [sp], [sp, sp], [sp, xin], [0, sp, sp, xin, 1],
             [xin, sp, sp, chao], [2, xin, 2, chao, 2], [0, 50047, xin, 1, chao, 1], [1, xin], [xin, 1, 1, 1], [0, 0, 0],
             [t("a"), t("\u2581a"), t("b")], [t("."), t(","), sp], [0, colon, vi, 1],
             [vocab_size], [xin, vocab_size, xin], [xin, 99999], [50047, vocab_size]]  # ids past the vocab are dropped
    rnd = random.Random(7)
    special = [0, 1, 2, 50000, 50047]
    for _ in range(300):
        lists.append([rnd.choice(special) if rnd.random() < 0.1 else rnd.randrange(vocab_size) for _ in range(rnd.randint(1, 40))])
    return lists


# ---------------------------------------------------------------- grapheme table for the Kotlin port

GRAPHEME_LINKERS_16 = {0x094D, 0x09CD, 0x0ACD, 0x0B4D, 0x0C4D, 0x0D4D}
GRAPHEME_INCB_SCRIPTS_16 = ("Devanagari", "Bengali", "Gujarati", "Oriya", "Telugu", "Malayalam")
# Extended_Pictographic of emoji-data.txt 16.0 (unchanged since 13.0). The `regex` module's newer data marks far fewer
# code points (e.g. not U+1F000..1F0FF); tokenizers 0.22 has exactly these 3537 (probe: x ZWJ U+203C U+0301).
EXTENDED_PICTOGRAPHIC_16 = [
    (0x00A9, 0x00A9), (0x00AE, 0x00AE), (0x203C, 0x203C), (0x2049, 0x2049), (0x2122, 0x2122), (0x2139, 0x2139),
    (0x2194, 0x2199), (0x21A9, 0x21AA), (0x231A, 0x231B), (0x2328, 0x2328), (0x2388, 0x2388), (0x23CF, 0x23CF),
    (0x23E9, 0x23F3), (0x23F8, 0x23FA), (0x24C2, 0x24C2), (0x25AA, 0x25AB), (0x25B6, 0x25B6), (0x25C0, 0x25C0),
    (0x25FB, 0x25FE), (0x2600, 0x2605), (0x2607, 0x2612), (0x2614, 0x2685), (0x2690, 0x2705), (0x2708, 0x2712),
    (0x2714, 0x2714), (0x2716, 0x2716), (0x271D, 0x271D), (0x2721, 0x2721), (0x2728, 0x2728), (0x2733, 0x2734),
    (0x2744, 0x2744), (0x2747, 0x2747), (0x274C, 0x274C), (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757),
    (0x2763, 0x2767), (0x2795, 0x2797), (0x27A1, 0x27A1), (0x27B0, 0x27B0), (0x27BF, 0x27BF), (0x2934, 0x2935),
    (0x2B05, 0x2B07), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50), (0x2B55, 0x2B55), (0x3030, 0x3030), (0x303D, 0x303D),
    (0x3297, 0x3297), (0x3299, 0x3299), (0x1F000, 0x1F0FF), (0x1F10D, 0x1F10F), (0x1F12F, 0x1F12F), (0x1F16C, 0x1F171),
    (0x1F17E, 0x1F17F), (0x1F18E, 0x1F18E), (0x1F191, 0x1F19A), (0x1F1AD, 0x1F1E5), (0x1F201, 0x1F20F), (0x1F21A, 0x1F21A),
    (0x1F22F, 0x1F22F), (0x1F232, 0x1F23A), (0x1F23C, 0x1F23F), (0x1F249, 0x1F3FA), (0x1F400, 0x1F53D), (0x1F546, 0x1F64F),
    (0x1F680, 0x1F6FF), (0x1F774, 0x1F77F), (0x1F7D5, 0x1F7FF), (0x1F80C, 0x1F80F), (0x1F848, 0x1F84F), (0x1F85A, 0x1F85F),
    (0x1F888, 0x1F88F), (0x1F8AE, 0x1F8FF), (0x1F90C, 0x1F93A), (0x1F93C, 0x1F945), (0x1F947, 0x1FAFF), (0x1FC00, 0x1FFFD),
]
# Grapheme_Cluster_Break=Prepend of Unicode 16.0 (newer data dropped U+11A3A; tokenizers 0.22 still has it).
GRAPHEME_PREPEND_16 = {*range(0x0600, 0x0606), 0x06DD, 0x070F, 0x0890, 0x0891, 0x08E2, 0x0D4E, 0x110BD, 0x110CD, 0x111C2,
                       0x111C3, 0x113D1, 0x1193F, 0x11941, 0x11A3A, *range(0x11A84, 0x11A8A), 0x11D46, 0x11F02}


def grapheme_classes() -> list[str]:
    """Per code point class letter for the Kotlin segmenter (Unicode 16.0, as unicode-segmentation 1.12 in tokenizers 0.22).

    Letters: O other, C control, R CR, N LF, E extend, X extend+InCB=Extend, K extend+InCB=Linker, Z ZWJ, I regional
    indicator, P prepend, S spacing mark, L/V/T Hangul jamo, H Hangul syllable (LV/LVT computed), G Extended_Pictographic,
    Q InCB=Consonant. Grapheme_Cluster_Break and InCB come from the `regex` module restricted to the code points assigned
    in Python's unicodedata 16.0.0 (regex may be newer); InCB uses the 16.0 definition (six scripts); Extended_Pictographic
    is EXTENDED_PICTOGRAPHIC_16. The probe fixture rows check the result against tokenizers itself.
    """
    import unicodedata

    import regex

    if unicodedata.unidata_version != "16.0.0":
        raise SystemExit(f"need Python with Unicode 16.0.0 (tokenizers 0.22), have {unicodedata.unidata_version}")
    names = ["Other", "Control", "CR", "LF", "Extend", "ZWJ", "Regional_Indicator", "Prepend", "SpacingMark", "L", "V", "T", "LV", "LVT"]
    gcb = {n: regex.compile(r"\p{GCB=%s}" % n) for n in names}
    pictographic = {cp for a, b in EXTENDED_PICTOGRAPHIC_16 for cp in range(a, b + 1)}
    ignorable = regex.compile(r"\p{Default_Ignorable_Code_Point}")
    linker, consonant, extend = (regex.compile(r"\p{InCB=%s}" % n) for n in ("Linker", "Consonant", "Extend"))
    scripts = [regex.compile(r"\p{Script=%s}" % s) for s in GRAPHEME_INCB_SCRIPTS_16]
    letters = {"Other": "O", "Control": "C", "CR": "R", "LF": "N", "ZWJ": "Z", "Regional_Indicator": "I", "Prepend": "P",
               "SpacingMark": "S", "L": "L", "V": "V", "T": "T", "LV": "H", "LVT": "H"}
    out = []
    for cp in range(0x110000):
        ch = chr(cp)
        if unicodedata.category(ch) == "Cn":  # unassigned in 16.0: Control if default-ignorable, else Other
            g, incb = ("Control" if ignorable.match(ch) else "Other"), None
        else:
            g = next(n for n in names if gcb[n].match(ch))
            if g == "Prepend" and cp not in GRAPHEME_PREPEND_16:
                raise SystemExit(f"U+{cp:04X}: Prepend in the regex data but not in Unicode 16.0")
            if cp in GRAPHEME_PREPEND_16:
                g = "Prepend"
            incb = None
            if linker.match(ch):
                incb = "Linker" if cp in GRAPHEME_LINKERS_16 else "Extend"
            elif consonant.match(ch):
                incb = "Consonant" if any(s.match(ch) for s in scripts) else None
            elif extend.match(ch):
                incb = "Extend"
        p = cp in pictographic
        if g == "Extend":
            letter = {"Linker": "K", "Extend": "X", None: "E"}[incb]
        elif g == "Other":
            if p and incb:
                raise SystemExit(f"U+{cp:04X}: pictographic and InCB={incb}")
            letter = "G" if p else ("Q" if incb == "Consonant" else "O")
            if incb not in (None, "Consonant"):
                raise SystemExit(f"U+{cp:04X}: Other with InCB={incb}")
        else:
            if p or (incb and not (g == "ZWJ" and incb == "Extend")):
                raise SystemExit(f"U+{cp:04X}: {g} with pictographic={p} InCB={incb}")
            letter = letters[g]
        if (letter == "H") != (0xAC00 <= cp <= 0xD7A3) or (letter == "H" and (g == "LV") != ((cp - 0xAC00) % 28 == 0)):
            raise SystemExit(f"U+{cp:04X}: Hangul syllable layout differs from the arithmetic rule")
        out.append(letter)
    return out


def grapheme_table() -> str:
    """Run-length table: "<hex start><letter>" per run, runs cover 0..10FFFF in order."""
    classes = grapheme_classes()
    runs = []
    for cp, letter in enumerate(classes):
        if cp == 0 or letter != classes[cp - 1]:
            runs.append(f"{cp:x}{letter}")
    return "".join(runs)


def kotlin_grapheme_table() -> str:
    table = grapheme_table()
    parts = [table[i:i + 100] for i in range(0, len(table), 100)]
    return "\n".join(f'            "{p}" +' for p in parts)[:-2]


# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", type=Path, default=CANDIDATE, help="Core candidate folder (tokenizer.json + HF files)")
    ap.add_argument("--out", type=Path, default=FIXTURES, help="fixture folder (default .cache/mt/fixtures)")
    ap.add_argument("--kotlin-grapheme-table", action="store_true", help="print the table embedded in T5Tokenizer.kt and exit")
    args = ap.parse_args()
    if args.kotlin_grapheme_table:
        print(kotlin_grapheme_table())
        return 0

    from tokenizers import Tokenizer
    from transformers import AutoTokenizer

    meta = export_tokenizer_files(args.candidate / "tokenizer.json", args.out / "t5_tokenizer")
    tok = AutoTokenizer.from_pretrained(args.candidate, local_files_only=True)  # as Core (T5TokenizerFast)
    if not tok.is_fast or tok.clean_up_tokenization_spaces:
        raise SystemExit("expected T5TokenizerFast without clean_up_tokenization_spaces")
    raw = Tokenizer.from_file(str(args.candidate / "tokenizer.json"))
    tj = json.loads((args.candidate / "tokenizer.json").read_text(encoding="utf-8"))
    vocab_tokens = sorted(tj["model"]["vocab"], key=tj["model"]["vocab"].get)
    charsmap_singles = _charsmap_single_keys(base64.b64decode(tj["normalizer"]["normalizers"][0]["precompiled_charsmap"]))

    groups: list[tuple[str, list[str]]] = []
    edge = EDGE_CASES + json.loads((HERE / "golden_prompts.json").read_text(encoding="utf-8"))["tokenizer_edge_cases"]
    groups.append(("edge", [PREFIX[lang] + t for t in edge for lang in ("en", "vi")]))
    prompts = json.loads((HERE / "golden_prompts.json").read_text(encoding="utf-8"))
    groups.append(("golden", [PREFIX["en"] + t for t in prompts["en_to_vi"]] + [PREFIX["vi"] + t for t in prompts["vi_to_en"]]))
    general = general_validation()
    groups.append(("general_validation", [PREFIX["en"] + en for en, _ in general] + [PREFIX["vi"] + vi for _, vi in general]))
    it = it_validation()[::4]
    groups.append(("it_validation", [PREFIX["en"] + en for en, _ in it] + [PREFIX["vi"] + vi for _, vi in it]))
    for i, (kind, texts) in enumerate(probe_texts(vocab_tokens, charsmap_singles).items()):
        groups.append((kind, [PREFIX["en" if (i + j) % 2 == 0 else "vi"] + t for j, t in enumerate(texts)]))

    rows, counts = [], {}
    for kind, texts in groups:
        enc = fixture_rows(tok, texts)
        diff = [r["text"] for r in enc if raw.encode(r["text"]).ids != r["ids"]]
        if diff:
            raise SystemExit(f"{kind}: AutoTokenizer and tokenizers.Tokenizer disagree on {len(diff)} texts, e.g. {diff[0]!r}")
        dec = decode_rows(tok, [r["ids"] for r in enc])
        rows += [r | {"kind": kind} for r in enc] + [r | {"kind": kind + "_decode"} for r in dec]
        counts[kind] = len(enc)
    synth = decode_rows(tok, synthetic_id_lists(tok, meta["vocab_size"]))
    rows += [r | {"kind": "synthetic_decode"} for r in synth]
    counts["synthetic_decode"] = len(synth)

    path = args.out / "t5_tokenizer.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    encode = sum(1 for r in rows if "ids" in r)
    print(json.dumps({"fixture_rows": len(rows), "encode_rows": encode, "decode_rows": len(rows) - encode, "by_kind": counts,
                      "general_validation_pairs": len(general), "it_validation_pairs_used": len(it),
                      "file": str(path), "bytes": path.stat().st_size}, indent=1))
    return 0


def _charsmap_single_keys(charsmap: bytes) -> list[int]:
    """Code points with their own charsmap entry (one-character keys of the double-array trie)."""
    import struct

    size = struct.unpack_from("<I", charsmap, 0)[0]
    units = struct.unpack_from(f"<{size // 4}I", charsmap, 4)

    def offset(u: int) -> int:
        return (u >> 10) << ((u & (1 << 9)) >> 6)

    found = []

    def walk(node: int, key: bytes) -> None:
        for c in range(1, 256):
            child = node ^ c
            if child >= len(units) or (units[child] & ((1 << 31) | 0xFF)) != c:
                continue
            k = key + bytes([c])
            if (units[child] >> 8) & 1:
                try:
                    s = k.decode("utf-8")
                except UnicodeDecodeError:
                    s = ""
                if len(s) == 1:
                    found.append(ord(s))
            if len(k) < 4:  # one code point is at most 4 bytes
                walk(child ^ offset(units[child]), k)

    walk(offset(units[0]), b"")
    return sorted(set(found))


if __name__ == "__main__":
    sys.exit(main())
