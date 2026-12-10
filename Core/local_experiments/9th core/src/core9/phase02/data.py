"""Pure two-direction view of already authorized pairs; not a dataset/rights reader."""

from dataclasses import dataclass

from core9.phase01.storage import PipelineError, text
from .configuration import GROUPS


@dataclass(frozen=True)
class DirectedExample:
    pair_id: str
    group: str
    direction: str
    source: str
    target: str


def directed_examples(pairs):
    """Validate IDs/text before yielding; preserve bytes and group, no glossary or truncation.

    Caller must first validate finalized export/binding/rights/disjointness.
    Output order is stable EN→VI then VI→EN per pair; shuffle belongs to future sampler.
    """
    if not isinstance(pairs, (list, tuple)):
        raise PipelineError("Expected an explicit list/tuple of authorized pairs")
    seen = set()
    for row in pairs:
        if not isinstance(row, dict) or not {"pair_id", "group", "en", "vi"} <= row.keys():
            raise PipelineError("Pair missing ID/group/en/vi")
        for key in ("pair_id", "en", "vi"):
            text(row[key], key)
        if row["group"] not in GROUPS or row["pair_id"] in seen:
            raise PipelineError("Unknown group or duplicate pair_id")
        seen.add(row["pair_id"])
    for row in pairs:
        yield DirectedExample(row["pair_id"], row["group"], "en_to_vi",
                              "en: " + row["en"], "vi: " + row["vi"])
        yield DirectedExample(row["pair_id"], row["group"], "vi_to_en",
                              "vi: " + row["vi"], "en: " + row["en"])
