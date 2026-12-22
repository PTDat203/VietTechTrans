"""How often the app marks glossary terms in its translations (DR-12), measured on Validation outputs only.

The app looks up Core 9's glossary in each translation it shows (Dịch nhanh, Hội thoại) and underlines the terms it
marks; tapping one opens a note with the term's translation and definitions. This tool replays that on the Student v2
app outputs recorded in ``evidence/phase04/mt_core9_q44_b16c``: the main Core's Phase 03 Validation (General Validation
997 rows + Selection Validation 15,252 rows, both directions, 32,498 rows). Core 9's own validation set is not in the
repository (DR-11 §10); no test data is used:

- displayed text = ``marian_ref.collapse_repeats(app_prediction)`` (R11, as OutputCleanup in the app);
- lookup = Core's matcher ``core9.phase03.lookup`` on each line, target language of the direction (vi for en_to_vi);
  a faster equivalent is used for the full run and checked equal to Core's own function on a seeded sample;
- display policy = ``TermDisplay.doubtOf`` of ``app/.../mt/glossary/TermMarks.kt``: a Core caveat entry (handoff §6),
  an English word with a transport sense in the glossary (platform, transfer) or a Vietnamese entry of one lower-case
  word is listed in the Dịch nhanh terms card but not underlined.

Outputs in ``evidence/phase04/glossary_marks_v1/``:

- ``stats.json``: rows with a match / a mark, marks and unmarked matches by reason, top terms, per direction and role,
  the parity check against Core's matcher, inputs with their SHA-256;
- ``review_sample.tsv``: 100 seeded rows, stratified per direction (30 with a mark, 10 with only unmarked matches, 10
  without any match), every match of Core's matcher with its position, for a reviewer to count right / extra / missed
  matches and, separately, the entries whose meaning fits the sentence (Core's Phase 4 criterion).

The counts are an upper bound of what the app underlines: the tool does not apply the app's input rules (R03/R04 keep a
typed term without calling the model) or R12 (a rejected output is not shown).

The tool only reads. Core is imported read-only (no bytecode written in Core).

Run from AppProduct:  ..\\.venv\\Scripts\\python.exe -I tools\\mt\\glossary_marks_stats.py
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True
APP = Path(__file__).resolve().parents[2]
REPO = APP.parent
CORE9 = REPO / "Core" / "local_experiments" / "9th core"
sys.path.insert(0, str(CORE9 / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core9.phase03.lookup import folded_spans, lookup as core_lookup  # noqa: E402
from marian_ref import collapse_repeats  # noqa: E402

GLOSSARY = APP / "app" / "src" / "main" / "assets" / "mt" / "glossary.json"
MANIFEST = APP / "app" / "src" / "main" / "assets" / "mt" / "manifest.json"
EXPORT = APP / "evidence" / "phase04" / "mt_core9_q44_b16c"
OUT = APP / "evidence" / "phase04" / "glossary_marks_v1"
FILES = [f"{d}_{r}_validation.predictions.jsonl" for d in ("en_to_vi", "vi_to_en") for r in ("general", "selection")]
TARGET = {"en_to_vi": "vi", "vi_to_en": "en"}
SEED = 20261220
SAMPLE_PER_DIRECTION = 50
PARITY_SAMPLE = 2000

# TermDisplay.CORE_CAVEATS (TermMarks.kt), spelled as in bundle v50/r02.
CORE_CAVEATS = {("vi", "tệp"), ("en", "resolution"), ("vi", "bản ghi"), ("vi", "vé"), ("en", "ticket")}
# TermDisplay.NON_IT_SENSES (TermMarks.kt).
NON_IT_SENSES = {("en", "platform"), ("en", "transfer")}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def doubt_of(entry: dict) -> str | None:
    """TermDisplay.doubtOf: null (marked), CORE_CAVEAT, NON_IT_SENSE or SYLLABLE."""
    if (entry["language"], entry["term"]) in CORE_CAVEATS:
        return "CORE_CAVEAT"
    if (entry["language"], entry["term"]) in NON_IT_SENSES:
        return "NON_IT_SENSE"
    t = unicodedata.normalize("NFC", entry["term"].strip())
    if entry["language"] == "vi" and t and all(c.isalpha() and c.islower() for c in t):
        return "SYLLABLE"
    return None


class FastLookup:
    """Core's lookup (same folding, boundaries and longest-first selection), with the terms folded once and indexed
    by their first folded character instead of a str.find per entry. Checked equal to Core's function."""

    def __init__(self, entries: list[dict]):
        self.by_lang: dict[str, dict[str, list[tuple[str, dict]]]] = {}
        for e in entries:
            term, _ = folded_spans(e["term"])
            self.by_lang.setdefault(e["language"], {}).setdefault(term[0], []).append((term, e))

    @staticmethod
    def _word(c: str) -> bool:
        return c.isalnum() or c == "_"

    def lookup(self, text: str, language: str) -> list[dict]:
        folded, offsets = folded_spans(text)
        index = self.by_lang.get(language, {})
        matches = []
        for start, c in enumerate(folded):
            for term, e in index.get(c, ()):
                if not folded.startswith(term, start):
                    continue
                end = start + len(term)
                left = start > 0 and (self._word(folded[start - 1]) or folded[start - 1] in "+#")
                right = end < len(folded) and (self._word(folded[end]) or folded[end] in "+#")
                if not left and not right:
                    matches.append({"start": offsets[start][0], "end": offsets[end - 1][1], "entry": e})
        kept = []
        for m in sorted(matches, key=lambda x: (-(x["end"] - x["start"]), x["start"], x["entry"]["term"])):
            if not any(m["start"] < k["end"] and k["start"] < m["end"] for k in kept):
                kept.append(m)
        return sorted(kept, key=lambda x: x["start"])


def marks(find, text: str, language: str) -> list[dict]:
    """Glossary.marks: the matcher on each line, offsets into the whole text (code points here)."""
    out, offset = [], 0
    for line in text.split("\n"):
        for m in find(line, language):
            out.append({"start": offset + m["start"], "end": offset + m["end"], "entry": m["entry"],
                        "doubt": doubt_of(m["entry"])})
        offset += len(line) + 1
    return out


def key_of(m: dict) -> tuple:
    return m["start"], m["end"], m["entry"]["language"], m["entry"]["term"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))["glossary"]
    glossary_sha = sha256(GLOSSARY)
    if glossary_sha != manifest["sha256"]:
        print(f"glossary.json SHA-256 {glossary_sha} != manifest {manifest['sha256']}", file=sys.stderr)
        return 1
    bundle = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    entries = bundle["entries"]
    fast = FastLookup(entries)

    rows = []
    for name in FILES:
        direction, role = name.split("_validation")[0].rsplit("_", 1)
        with (EXPORT / name).open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                text = collapse_repeats(r["app_prediction"])
                lang = TARGET[direction]
                row = {"key": r["key"], "direction": direction, "role": role, "language": lang, "text": text,
                       "r11_changed": text != r["app_prediction"], "marks": marks(fast.lookup, text, lang)}
                if row["r11_changed"]:
                    # Core's contract looks up B itself; the app looks up the text it shows (after R11).
                    on_b = marks(fast.lookup, r["app_prediction"], lang)
                    row["entries_differ_from_b"] = (sorted({(m["entry"]["language"], m["entry"]["term"]) for m in on_b})
                                                    != sorted({(m["entry"]["language"], m["entry"]["term"]) for m in row["marks"]}))
                rows.append(row)

    # Parity: the fast matcher against Core's own function, on a seeded sample plus every row with a match of the
    # rarer kinds (multi-line text, R11 change).
    rng = random.Random(SEED)
    sample = rng.sample(range(len(rows)), min(PARITY_SAMPLE, len(rows)))
    sample += [i for i, r in enumerate(rows) if "\n" in r["text"] or r["r11_changed"]]
    sample = sorted(set(sample))
    differ = []
    for i in sample:
        r = rows[i]
        core = marks(lambda t, lang: core_lookup(t, lang, entries)["matches"], r["text"], r["language"])
        if [key_of(m) for m in core] != [key_of(m) for m in r["marks"]]:
            differ.append(r["key"])
    if differ:
        print(f"fast matcher differs from Core's on {len(differ)} rows, e.g. {differ[:3]}", file=sys.stderr)
        return 1

    def summarize(part: list[dict]) -> dict:
        n_marked = collections.Counter()
        n_listed = collections.Counter()
        reasons = collections.Counter()
        for r in part:
            for m in r["marks"]:
                k = f'{m["entry"]["language"]}:{m["entry"]["term"]} -> {m["entry"]["translation"]}'
                if m["doubt"] is None:
                    n_marked[k] += 1
                else:
                    n_listed[k] += 1
                    reasons[m["doubt"]] += 1
        return {
            "rows": len(part),
            "rows_with_match": sum(bool(r["marks"]) for r in part),
            "rows_with_mark": sum(any(m["doubt"] is None for m in r["marks"]) for r in part),
            "rows_only_unmarked": sum(bool(r["marks"]) and all(m["doubt"] for m in r["marks"]) for r in part),
            "marks": sum(n_marked.values()),
            "unmarked_matches": sum(n_listed.values()),
            "unmarked_by_reason": dict(sorted(reasons.items())),
            "distinct_marked_entries": len(n_marked),
            "top_marked": n_marked.most_common(25),
            "top_unmarked": n_listed.most_common(15),
        }

    groups = collections.defaultdict(list)
    for r in rows:
        groups[f'{r["direction"]}/{r["role"]}'].append(r)
    stats = {
        "stage": "phase04_app_glossary_marks_v1",
        "what": "DR-12 term marking replayed on Student v2 app outputs (Validation only)",
        "inputs": {
            "glossary": {"path": "AppProduct/app/src/main/assets/mt/glossary.json", "sha256": glossary_sha,
                         "version": bundle.get("version"), "entries": len(entries),
                         "complete": bundle.get("complete"), "manifest_revision": manifest.get("revision")},
            "outputs": {f"AppProduct/evidence/phase04/mt_core9_q44_b16c/{n}": sha256(EXPORT / n) for n in FILES},
            "matcher": "Core/local_experiments/9th core/src/core9/phase03/lookup.py",
            "display_policy": "AppProduct/app/src/main/kotlin/vn/viettechtrans/app/mt/glossary/TermMarks.kt",
        },
        "displayed_text": "collapse_repeats(app_prediction) (R11); lookup per line in the target language",
        "parity_with_core_matcher": {"rows_checked": len(sample), "rows_differing": 0, "seed": SEED},
        "r11_changed_rows": sum(r["r11_changed"] for r in rows),
        "r11_rows_with_other_entries_than_on_b": sum(bool(r.get("entries_differ_from_b")) for r in rows),
        "r11_rows_with_any_match": sum(bool(r["r11_changed"] and r["marks"]) for r in rows),
        "upper_bound": "R03/R04 (kept literal) and R12 (rejected output) of the app are not applied",
        "all": summarize(rows),
        "by_part": {k: summarize(v) for k, v in sorted(groups.items())},
        "precision_recall": "not measured: needs the reviewer's marks in review_sample.tsv",
    }

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "stats.json").write_bytes((json.dumps(stats, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    # Review sample, stratified per direction so that matches are numerous enough to count right / extra matches, with
    # rows without any match to look for misses. Population sizes are written to stats.json to weight the strata.
    strata = [("marked", 30, lambda r: any(m["doubt"] is None for m in r["marks"])),
              ("only_unmarked", 10, lambda r: bool(r["marks"]) and all(m["doubt"] for m in r["marks"])),
              ("no_match", 10, lambda r: not r["marks"])]
    rng = random.Random(SEED + 1)
    lines = ["\t".join(["key", "direction", "stratum", "translation_shown",
                        "matches (start-end \"text\" -> glossary translation [marked | listed:reason])",
                        "span_ok", "span_extra", "missed", "meaning_ok", "note"])]
    population = {}
    for direction in ("en_to_vi", "vi_to_en"):
        part = [r for r in rows if r["direction"] == direction]
        for name, n, keep in strata:
            pool = [r for r in part if keep(r)]
            population[f"{direction}/{name}"] = {"rows": len(pool), "sampled": min(n, len(pool))}
            for r in sorted(rng.sample(pool, min(n, len(pool))), key=lambda x: x["key"]):
                t_ = r["text"]
                found = "; ".join(f'{m["start"]}-{m["end"]} "{t_[m["start"]:m["end"]]}" -> {m["entry"]["translation"]} '
                                  f'[{"marked" if m["doubt"] is None else "listed:" + m["doubt"]}]' for m in r["marks"])
                cells = [r["key"], direction, name, t_, found, "", "", "", "", ""]
                lines.append("\t".join(c.replace("\t", " ").replace("\n", " / ") for c in cells))
    (args.out / "review_sample.tsv").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    stats["review_sample"] = {"seed": SEED + 1, "strata": population}
    (args.out / "stats.json").write_bytes((json.dumps(stats, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    a = stats["all"]
    print(f"GLOSSARY_MARKS rows={a['rows']} with_match={a['rows_with_match']} with_mark={a['rows_with_mark']} "
          f"marks={a['marks']} unmarked={a['unmarked_matches']} {a['unmarked_by_reason']} "
          f"parity_rows={len(sample)} differing=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
