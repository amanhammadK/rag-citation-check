"""rag-citation-check: Deterministic offline RAG answer-to-source citation verifier."""

from rag_citation_check.models import (
    AuditReport,
    BatchReport,
    CheckConfig,
    Chunk,
    EntityMatch,
    Issue,
    IssueKind,
    Metrics,
    SentenceAudit,
    Severity,
)
from rag_citation_check.parser import (
    extract_citations,
    load_batch_jsonl,
    load_chunks,
    load_single_input,
    split_sentences,
)
from rag_citation_check.verifier import CitationVerifier, verify_answer

__version__ = "0.1.0"

__all__ = [
    "AuditReport",
    "BatchReport",
    "CheckConfig",
    "Chunk",
    "CitationVerifier",
    "EntityMatch",
    "Issue",
    "IssueKind",
    "Metrics",
    "SentenceAudit",
    "Severity",
    "__version__",
    "extract_citations",
    "load_batch_jsonl",
    "load_chunks",
    "load_single_input",
    "split_sentences",
    "verify_answer",
]
