"""End-to-end verification tests for CitationVerifier."""

from __future__ import annotations

from rag_citation_check import (
    CheckConfig,
    Chunk,
    CitationVerifier,
    IssueKind,
    Severity,
    verify_answer,
)


def _sample_chunks() -> list[Chunk]:
    return [
        Chunk(
            id="1",
            text=(
                "The payment gateway migrated to PostgreSQL 16 on 2025-02-18, "
                "reducing p99 checkout latency by 34% to 120ms."
            ),
            title="Gateway Migration Postmortem",
        ),
        Chunk(
            id="doc_b",
            text=(
                "API rate limits default to 600 requests per minute per workspace. "
                "Enterprise documentation is published at https://docs.example.com/rate-limits."
            ),
        ),
    ]


def test_grounded_answer_passes_with_full_scores() -> None:
    answer = (
        "The payment gateway migrated to PostgreSQL 16 on February 18, 2025, "
        "which cut p99 checkout latency by 34% down to 120ms [1]. "
        "Workspaces default to 600 requests per minute as documented at "
        "https://docs.example.com/rate-limits [doc_b]."
    )
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is True
    assert report.exit_code == 0
    assert report.metrics.groundedness_score == 1.0
    assert report.metrics.citation_precision == 1.0
    assert report.metrics.citation_recall == 1.0
    assert report.metrics.entity_grounding_rate == 1.0
    assert report.issues == []


def test_fabricated_chunk_id_is_detected() -> None:
    answer = "The payment gateway migrated to PostgreSQL 16 on 2025-02-18 [1][99]."
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is False
    assert report.exit_code == 1
    assert report.metrics.fabricated_citations == 1
    assert report.metrics.citation_precision == 0.5
    assert any(i.kind == IssueKind.FABRICATED_CITATION for i in report.issues)


def test_unsupported_numeric_and_percentage_claims_fail() -> None:
    answer = (
        "The payment gateway migrated to PostgreSQL 16 on 2025-02-18, "
        "reducing p99 checkout latency by 55% to 80ms [1]."
    )
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is False
    kinds = {i.kind for i in report.issues}
    assert IssueKind.UNSUPPORTED_PERCENTAGE in kinds
    assert IssueKind.UNSUPPORTED_NUMBER in kinds
    assert report.metrics.groundedness_score == 0.0


def test_unsupported_date_and_url_fail() -> None:
    answer = (
        "The migration finished on March 20, 2025 [1]. "
        "Rate limits are documented at https://docs.example.com/pricing [doc_b]."
    )
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is False
    kinds = {i.kind for i in report.issues}
    assert IssueKind.UNSUPPORTED_DATE in kinds
    assert IssueKind.UNSUPPORTED_URL in kinds


def test_low_overlap_hallucination_against_valid_chunk_fails() -> None:
    answer = "Quantum photonic routers replaced copper backbones in orbital satellites [1]."
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is False
    assert any(i.kind == IssueKind.LOW_OVERLAP for i in report.issues)
    assert report.sentences[0].grounded is False


def test_uncited_factual_claim_flagged_by_default_and_configurable() -> None:
    answer = (
        "The payment gateway migrated to PostgreSQL 16 on 2025-02-18 [1]. "
        "Failover clusters run across three European availability zones."
    )
    strict_report = verify_answer(answer, _sample_chunks())
    assert strict_report.passed is False
    assert strict_report.metrics.uncited_factual_sentences == 1
    assert strict_report.metrics.citation_recall == 0.5
    uncited = [i for i in strict_report.issues if i.kind == IssueKind.UNCITED_CLAIM]
    assert len(uncited) == 1
    assert uncited[0].severity == Severity.ERROR

    relaxed_cfg = CheckConfig(
        flag_uncited_claims=False,
        min_groundedness=0.5,
        min_citation_recall=0.5,
    )
    relaxed_report = verify_answer(answer, _sample_chunks(), config=relaxed_cfg)
    assert relaxed_report.passed is True
    uncited_relaxed = [i for i in relaxed_report.issues if i.kind == IssueKind.UNCITED_CLAIM]
    assert uncited_relaxed[0].severity == Severity.WARNING


def test_conversational_meta_and_abstention_sentences_are_not_penalized() -> None:
    answer = (
        "Here is a summary:\n"
        "The payment gateway migrated to PostgreSQL 16 on February 18, 2025 [1].\n"
        "The provided sources do not mention pricing tiers.\n"
        "Let me know if you need more details?"
    )
    report = verify_answer(answer, _sample_chunks())
    assert report.passed is True
    assert report.metrics.total_sentences == 4
    assert report.metrics.factual_sentences == 1
    assert report.metrics.uncited_factual_sentences == 0


def test_multi_citation_joint_support_vs_weak_irrelevant_citation() -> None:
    # Both chunks contribute facts -> precision = 1.0
    joint_answer = (
        "Checkout latency fell to 120ms after the PostgreSQL 16 migration, "
        "while workspace API rate limits remain at 600 requests per minute [1, doc_b]."
    )
    joint_report = verify_answer(joint_answer, _sample_chunks())
    assert joint_report.passed is True
    assert joint_report.metrics.citation_precision == 1.0

    # doc_b is irrelevant to a pure PostgreSQL migration claim -> precision drops & warning emitted
    weak_answer = (
        "The payment gateway migrated to PostgreSQL 16 on 2025-02-18 "
        "and cut checkout latency by 34% [1, doc_b]."
    )
    weak_report = verify_answer(weak_answer, _sample_chunks())
    assert weak_report.metrics.citation_precision == 0.5
    assert any(i.kind == IssueKind.WEAK_CITATION for i in weak_report.issues)
    assert weak_report.passed is False  # precision 0.5 < default 0.8


def test_case_sensitive_chunk_ids_option() -> None:
    answer = "API rate limits default to 600 requests per minute [DOC_B]."
    insensitive = verify_answer(
        answer, _sample_chunks(), config=CheckConfig(case_sensitive_ids=False)
    )
    assert insensitive.passed is True

    sensitive = verify_answer(answer, _sample_chunks(), config=CheckConfig(case_sensitive_ids=True))
    assert sensitive.passed is False
    assert sensitive.metrics.fabricated_citations == 1


def test_stemming_handles_inflected_paraphrases() -> None:
    chunks = [
        Chunk(
            id="k1",
            text="Operators configure automated retries when upstream latencies spike.",
        )
    ]
    answer = "Automated retrying is configured whenever upstream latency spikes [k1]."
    report = verify_answer(answer, chunks)
    assert report.passed is True
    assert report.sentences[0].lexical_overlap >= 0.7


def test_verify_batch_aggregates_metrics_and_pass_rate() -> None:
    chunks = _sample_chunks()
    cases = [
        ("API rate limits default to 600 requests per minute [doc_b].", chunks, "pass-case"),
        ("API rate limits default to 9000 requests per minute [doc_b].", chunks, "fail-case"),
    ]
    verifier = CitationVerifier()
    strict_batch = verifier.verify_batch(cases, min_pass_rate=1.0)
    assert strict_batch.passed is False
    assert strict_batch.exit_code == 1
    assert strict_batch.passed_cases == 1
    assert strict_batch.failed_cases == 1
    assert strict_batch.pass_rate == 0.5

    lenient_batch = verifier.verify_batch(cases, min_pass_rate=0.5)
    assert lenient_batch.passed is True
    assert lenient_batch.exit_code == 0
