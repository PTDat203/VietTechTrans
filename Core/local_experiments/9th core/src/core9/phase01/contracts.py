"""Data shapes; runtime checks live at the synthetic processing boundaries."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Group = Literal["general", "it_communication", "it_technical"]
HoldoutSplit = Literal["validation", "test"]
GROUPS = ("general", "it_communication", "it_technical")
SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class SourceLocator:
    project_ref: str
    source_ref: str
    ordinal: int
    rights_evidence_ref: str
    attribution_ref: str | None = None


@dataclass(frozen=True)
class PairRecord:
    pair_id: str
    en: str
    vi: str
    group: Group
    data_type: Literal["real", "ai"]
    development_use: bool
    permitted_uses: tuple[str, ...]
    source: SourceLocator
    context: str | None = None


@dataclass(frozen=True)
class HoldoutCandidate:
    source_checkpoint_sha256: str
    seed: int
    validation: tuple[PairRecord, ...]
    test: tuple[PairRecord, ...]
    purpose: str
    quotas: dict
    evidence: dict[str, str]


@dataclass(frozen=True)
class HoldoutBinding:
    """Local binding only. It carries no holdout text into generation."""

    membership_ref: Path
    membership_sha256: str
    normalization_version: str


@dataclass(frozen=True)
class GenerationRequest:
    """Send only these fields plus the rubric; Python keeps hashes in the local job."""

    batch_id: str
    group: Group
    requested_pairs: int


@dataclass(frozen=True)
class GeneratedPair:
    en: str
    vi: str
    group: Group


@dataclass(frozen=True)
class GeneratedBatch:
    """AI payload only; validate batch_id against the assigned request, not as a lookup."""

    batch_id: str
    pairs: tuple[GeneratedPair, ...]


@dataclass(frozen=True)
class BatchCounts:
    """Unknown output counts remain None; requested quantity is not output."""

    generated: int | None
    mechanical: int | None
    holdout_overlap: int | None
    duplicate_train: int | None
    screened_out: int | None
    accepted: int | None
    ai_unprocessed: int | None


@dataclass(frozen=True)
class BatchOutcome:
    batch_id: str
    status: Literal["committed", "discarded", "pending"]
    counts: BatchCounts
