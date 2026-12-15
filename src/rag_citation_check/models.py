"""Data models for rag-citation-check."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class IssueKind(str, Enum):
    """Categories of citation and grounding issues."""

    FABRICATED_CITATION = "fabricated_citation"
    LOW_OVERLAP = "low_overlap"
    UNSUPPORTED_NUMBER = "unsupported_number"
    UNSUPPORTED_PERCENTAGE = "unsupported_percentage"
    UNSUPPORTED_DATE = "unsupported_date"
    UNSUPPORTED_URL = "unsupported_url"
    UNCITED_CLAIM = "uncited_claim"
    WEAK_CITATION = "weak_citation"


class Severity(str, Enum):
    """Issue severity levels."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Chunk:
    """A single retrieved source chunk."""

    id: str
    text: str
    title: str | None = None
    source: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def searchable_text(self) -> str:
        """Combined text used for lexical and entity verification."""
        parts = [self.text]
        if self.title:
            parts.append(self.title)
        if self.source:
            parts.append(self.source)
        return "\n".join(parts)


@dataclass(frozen=True)
class CheckConfig:
    """Configurable thresholds and verification toggles."""

    min_lexical_overlap: float = 0.25
    min_grounding_score: float = 0.25
    min_groundedness: float = 0.80
    min_citation_precision: float = 0.80
    min_citation_recall: float = 0.80
    require_numeric_match: bool = True
    require_percentage_match: bool = True
    require_date_match: bool = True
    require_url_match: bool = True
    flag_uncited_claims: bool = True
    case_sensitive_ids: bool = False
    allow_normalized_numbers: bool = True
    fail_on_warnings: bool = False


@dataclass(frozen=True)
class ExtractedEntity:
    """An extracted verifiable entity from text."""

    kind: str  # "number" | "percentage" | "date" | "url"
    raw: str
    normalized: str
    start: int
    end: int
    numeric_value: float | None = None
    is_version: bool = False


@dataclass(frozen=True)
class EntityMatch:
    """Verification outcome for a single extracted entity."""

    kind: str
    raw: str
    normalized: str
    supported: bool
    matched_chunk_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "raw": self.raw,
            "normalized": self.normalized,
            "supported": self.supported,
            "matched_chunk_id": self.matched_chunk_id,
        }


@dataclass(frozen=True)
class Issue:
    """A concrete verification finding tied to a sentence."""

    kind: IssueKind
    severity: Severity
    sentence_index: int
    sentence: str
    message: str
    citation_ids: list[str] = field(default_factory=list)
    evidence: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind.value,
            "severity": self.severity.value,
            "sentence_index": self.sentence_index,
            "sentence": self.sentence,
            "message": self.message,
            "citation_ids": list(self.citation_ids),
        }
        if self.evidence is not None:
            payload["evidence"] = self.evidence
        if self.details:
            payload["details"] = dict(self.details)
        return payload


@dataclass(frozen=True)
class SentenceAudit:
    """Detailed verification result for a single sentence in the answer."""

    index: int
    text: str
    clean_text: str
    citations: list[str]
    valid_citations: list[str]
    invalid_citations: list[str]
    supporting_citations: list[str]
    is_factual: bool
    grounded: bool
    lexical_overlap: float
    bigram_overlap: float
    grounding_score: float
    per_citation_scores: dict[str, float]
    entities: list[EntityMatch]
    issues: list[Issue]

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "text": self.text,
            "clean_text": self.clean_text,
            "citations": list(self.citations),
            "valid_citations": list(self.valid_citations),
            "invalid_citations": list(self.invalid_citations),
            "supporting_citations": list(self.supporting_citations),
            "is_factual": self.is_factual,
            "grounded": self.grounded,
            "lexical_overlap": round(self.lexical_overlap, 4),
            "bigram_overlap": round(self.bigram_overlap, 4),
            "grounding_score": round(self.grounding_score, 4),
            "per_citation_scores": {k: round(v, 4) for k, v in self.per_citation_scores.items()},
            "entities": [e.to_dict() for e in self.entities],
            "issues": [i.to_dict() for i in self.issues],
        }


@dataclass(frozen=True)
class Metrics:
    """Aggregate audit metrics for an answer."""

    total_sentences: int
    factual_sentences: int
    cited_factual_sentences: int
    uncited_factual_sentences: int
    grounded_sentences: int
    total_citations: int
    unique_cited_ids: int
    fabricated_citations: int
    supported_citations: int
    groundedness_score: float
    citation_precision: float
    citation_recall: float
    entity_grounding_rate: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_sentences": self.total_sentences,
            "factual_sentences": self.factual_sentences,
            "cited_factual_sentences": self.cited_factual_sentences,
            "uncited_factual_sentences": self.uncited_factual_sentences,
            "grounded_sentences": self.grounded_sentences,
            "total_citations": self.total_citations,
            "unique_cited_ids": self.unique_cited_ids,
            "fabricated_citations": self.fabricated_citations,
            "supported_citations": self.supported_citations,
            "groundedness_score": round(self.groundedness_score, 4),
            "citation_precision": round(self.citation_precision, 4),
            "citation_recall": round(self.citation_recall, 4),
            "entity_grounding_rate": round(self.entity_grounding_rate, 4),
        }


@dataclass(frozen=True)
class AuditReport:
    """Complete verification report for a single answer."""

    passed: bool
    exit_code: int
    answer: str
    chunk_count: int
    metrics: Metrics
    sentences: list[SentenceAudit]
    issues: list[Issue]
    failure_reasons: list[str]
    case_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "passed": self.passed,
            "exit_code": self.exit_code,
            "chunk_count": self.chunk_count,
            "metrics": self.metrics.to_dict(),
            "failure_reasons": list(self.failure_reasons),
            "issues": [i.to_dict() for i in self.issues],
            "sentences": [s.to_dict() for s in self.sentences],
        }
        if self.case_id is not None:
            payload["case_id"] = self.case_id
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        return payload


@dataclass(frozen=True)
class BatchReport:
    """Aggregate report for auditing a dataset of RAG outputs."""

    passed: bool
    exit_code: int
    total_cases: int
    passed_cases: int
    failed_cases: int
    pass_rate: float
    mean_groundedness: float
    mean_citation_precision: float
    mean_citation_recall: float
    mean_entity_grounding_rate: float
    total_issues: int
    results: list[AuditReport]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "exit_code": self.exit_code,
            "total_cases": self.total_cases,
            "passed_cases": self.passed_cases,
            "failed_cases": self.failed_cases,
            "pass_rate": round(self.pass_rate, 4),
            "mean_groundedness": round(self.mean_groundedness, 4),
            "mean_citation_precision": round(self.mean_citation_precision, 4),
            "mean_citation_recall": round(self.mean_citation_recall, 4),
            "mean_entity_grounding_rate": round(self.mean_entity_grounding_rate, 4),
            "total_issues": self.total_issues,
            "results": [r.to_dict() for r in self.results],
        }
