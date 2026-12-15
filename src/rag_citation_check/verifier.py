"""Core deterministic RAG citation and grounding verification engine."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from rag_citation_check.entities import entity_supported_by_source, extract_entities
from rag_citation_check.models import (
    AuditReport,
    BatchReport,
    CheckConfig,
    Chunk,
    EntityMatch,
    ExtractedEntity,
    Issue,
    IssueKind,
    Metrics,
    SentenceAudit,
    Severity,
)
from rag_citation_check.parser import parse_chunks_data, split_sentences
from rag_citation_check.text import compute_grounding_scores, content_tokens, is_factual_sentence


def _entity_issue_kind(kind: str) -> IssueKind:
    mapping = {
        "number": IssueKind.UNSUPPORTED_NUMBER,
        "percentage": IssueKind.UNSUPPORTED_PERCENTAGE,
        "date": IssueKind.UNSUPPORTED_DATE,
        "url": IssueKind.UNSUPPORTED_URL,
    }
    return mapping.get(kind, IssueKind.UNSUPPORTED_NUMBER)


def _entity_check_enabled(kind: str, config: CheckConfig) -> bool:
    if kind == "number":
        return config.require_numeric_match
    if kind == "percentage":
        return config.require_percentage_match
    if kind == "date":
        return config.require_date_match
    if kind == "url":
        return config.require_url_match
    return True


class CitationVerifier:
    """Offline, deterministic verifier for RAG answers with inline citations."""

    def __init__(self, config: CheckConfig | None = None) -> None:
        self.config = config or CheckConfig()

    def verify(
        self,
        answer: str,
        chunks: Sequence[Chunk] | Sequence[dict[str, Any]],
        *,
        case_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditReport:
        """Audit a single RAG answer against its retrieved source chunks."""
        resolved_chunks = (
            list(chunks)
            if chunks and isinstance(chunks[0], Chunk)
            else parse_chunks_data(list(chunks))
        )
        cfg = self.config

        chunk_lookup: dict[str, Chunk] = {}
        chunk_entities: dict[str, list[ExtractedEntity]] = {}
        known_ids: set[str] = set()

        for chunk in resolved_chunks:
            key = chunk.id if cfg.case_sensitive_ids else chunk.id.lower()
            chunk_lookup[key] = chunk
            chunk_entities[key] = extract_entities(chunk.searchable_text)
            known_ids.add(chunk.id)

        parsed_sentences = split_sentences(
            answer, known_ids=known_ids, case_sensitive=cfg.case_sensitive_ids
        )

        sentence_audits: list[SentenceAudit] = []
        all_issues: list[Issue] = []

        total_citations = 0
        unique_cited: set[str] = set()
        fabricated_citations = 0
        supported_citations_total = 0

        factual_sentences = 0
        cited_factual_sentences = 0
        uncited_factual_sentences = 0
        grounded_sentences = 0
        factual_with_supporting_citation = 0

        total_factual_entities = 0
        supported_factual_entities = 0

        for idx, parsed in enumerate(parsed_sentences):
            sent_issues: list[Issue] = []
            extracted = extract_entities(parsed.clean_text)
            factual = is_factual_sentence(parsed.clean_text, extracted)

            valid_cids: list[str] = []
            invalid_cids: list[str] = []

            for raw_cid in parsed.citations:
                total_citations += 1
                lookup_key = raw_cid if cfg.case_sensitive_ids else raw_cid.lower()
                unique_cited.add(lookup_key)
                if lookup_key in chunk_lookup:
                    valid_cids.append(chunk_lookup[lookup_key].id)
                else:
                    invalid_cids.append(raw_cid)
                    fabricated_citations += 1
                    sent_issues.append(
                        Issue(
                            kind=IssueKind.FABRICATED_CITATION,
                            severity=Severity.ERROR,
                            sentence_index=idx,
                            sentence=parsed.text,
                            message=(
                                f"Cited chunk ID '[{raw_cid}]' does not exist in retrieved sources."
                            ),
                            citation_ids=[raw_cid],
                        )
                    )

            entity_matches: list[EntityMatch] = []
            per_citation_scores: dict[str, float] = {}
            per_citation_lexical: dict[str, float] = {}
            supporting_cids: list[str] = []
            chunks_supporting_entities: set[str] = set()

            lexical_overlap = 0.0
            bigram_overlap = 0.0
            grounding_score = 0.0
            has_low_overlap = False
            has_entity_error = False

            if valid_cids:
                valid_chunks = [
                    chunk_lookup[cid if cfg.case_sensitive_ids else cid.lower()]
                    for cid in valid_cids
                ]
                combined_source = "\n".join(c.searchable_text for c in valid_chunks)
                lexical_overlap, bigram_overlap, grounding_score = compute_grounding_scores(
                    parsed.clean_text, combined_source
                )

                for chunk in valid_chunks:
                    c_lex, _, c_comp = compute_grounding_scores(
                        parsed.clean_text, chunk.searchable_text
                    )
                    per_citation_scores[chunk.id] = c_comp
                    per_citation_lexical[chunk.id] = c_lex

                # Verify extracted entities against the valid cited chunks.
                for ent in extracted:
                    matched_id: str | None = None
                    for chunk in valid_chunks:
                        ckey = chunk.id if cfg.case_sensitive_ids else chunk.id.lower()
                        if entity_supported_by_source(
                            ent,
                            chunk_entities[ckey],
                            chunk.searchable_text,
                            allow_normalized_numbers=cfg.allow_normalized_numbers,
                        ):
                            matched_id = chunk.id
                            chunks_supporting_entities.add(chunk.id)
                            break

                    is_supported = matched_id is not None
                    entity_matches.append(
                        EntityMatch(
                            kind=ent.kind,
                            raw=ent.raw,
                            normalized=ent.normalized,
                            supported=is_supported,
                            matched_chunk_id=matched_id,
                        )
                    )
                    if not is_supported and _entity_check_enabled(ent.kind, cfg):
                        has_entity_error = True
                        sent_issues.append(
                            Issue(
                                kind=_entity_issue_kind(ent.kind),
                                severity=Severity.ERROR,
                                sentence_index=idx,
                                sentence=parsed.text,
                                message=(
                                    f"Unsupported {ent.kind} '{ent.raw}' not found in cited "
                                    f"chunk(s) {', '.join(f'[{c}]' for c in valid_cids)}."
                                ),
                                citation_ids=list(valid_cids),
                                evidence=ent.raw,
                                details={"entity_kind": ent.kind, "normalized": ent.normalized},
                            )
                        )

                # Determine which individual cited chunks genuinely support the sentence.
                min_support_score = max(0.15, cfg.min_grounding_score * 0.6)
                min_support_lex = max(0.20, cfg.min_lexical_overlap * 0.6)
                has_tokens = bool(content_tokens(parsed.clean_text))

                for chunk in valid_chunks:
                    cid = chunk.id
                    if (
                        not has_tokens
                        or per_citation_scores[cid] >= min_support_score
                        or per_citation_lexical[cid] >= min_support_lex
                        or cid in chunks_supporting_entities
                    ):
                        supporting_cids.append(cid)
                    elif factual:
                        sent_issues.append(
                            Issue(
                                kind=IssueKind.WEAK_CITATION,
                                severity=Severity.WARNING,
                                sentence_index=idx,
                                sentence=parsed.text,
                                message=(
                                    f"Cited chunk '[{cid}]' has minimal overlap "
                                    f"(score={per_citation_scores[cid]:.2f}) with this sentence."
                                ),
                                citation_ids=[cid],
                                details={"grounding_score": round(per_citation_scores[cid], 4)},
                            )
                        )

                supported_citations_total += len(supporting_cids)

                # Check overall lexical / n-gram grounding for factual sentences.
                if (
                    factual
                    and has_tokens
                    and (
                        lexical_overlap < cfg.min_lexical_overlap
                        or grounding_score < cfg.min_grounding_score
                    )
                ):
                    has_low_overlap = True
                    sent_issues.append(
                        Issue(
                            kind=IssueKind.LOW_OVERLAP,
                            severity=Severity.ERROR,
                            sentence_index=idx,
                            sentence=parsed.text,
                            message=(
                                f"Low lexical grounding against cited chunk(s) "
                                f"{', '.join(f'[{c}]' for c in valid_cids)} "
                                f"(lexical={lexical_overlap:.2f}, score={grounding_score:.2f})."
                            ),
                            citation_ids=list(valid_cids),
                            details={
                                "lexical_overlap": round(lexical_overlap, 4),
                                "bigram_overlap": round(bigram_overlap, 4),
                                "grounding_score": round(grounding_score, 4),
                                "min_lexical_overlap": cfg.min_lexical_overlap,
                                "min_grounding_score": cfg.min_grounding_score,
                            },
                        )
                    )
            else:
                # No valid citations on this sentence (either uncited or all citations fabricated).
                for ent in extracted:
                    entity_matches.append(
                        EntityMatch(
                            kind=ent.kind,
                            raw=ent.raw,
                            normalized=ent.normalized,
                            supported=False,
                            matched_chunk_id=None,
                        )
                    )
                if factual and not parsed.citations:
                    sent_issues.append(
                        Issue(
                            kind=IssueKind.UNCITED_CLAIM,
                            severity=(
                                Severity.ERROR if cfg.flag_uncited_claims else Severity.WARNING
                            ),
                            sentence_index=idx,
                            sentence=parsed.text,
                            message="Factual claim has no inline citation.",
                        )
                    )

            if factual:
                factual_sentences += 1
                total_factual_entities += len(entity_matches)
                supported_factual_entities += sum(1 for e in entity_matches if e.supported)

                if parsed.citations:
                    cited_factual_sentences += 1
                else:
                    uncited_factual_sentences += 1

                if supporting_cids:
                    factual_with_supporting_citation += 1

                sentence_grounded = (
                    bool(valid_cids) and not has_low_overlap and not has_entity_error
                )
                if sentence_grounded:
                    grounded_sentences += 1
            else:
                sentence_grounded = not invalid_cids

            all_issues.extend(sent_issues)
            sentence_audits.append(
                SentenceAudit(
                    index=idx,
                    text=parsed.text,
                    clean_text=parsed.clean_text,
                    citations=list(parsed.citations),
                    valid_citations=valid_cids,
                    invalid_citations=invalid_cids,
                    supporting_citations=supporting_cids,
                    is_factual=factual,
                    grounded=sentence_grounded,
                    lexical_overlap=lexical_overlap,
                    bigram_overlap=bigram_overlap,
                    grounding_score=grounding_score,
                    per_citation_scores=per_citation_scores,
                    entities=entity_matches,
                    issues=sent_issues,
                )
            )

        groundedness_score = (
            grounded_sentences / factual_sentences if factual_sentences > 0 else 1.0
        )
        citation_precision = (
            supported_citations_total / total_citations if total_citations > 0 else 1.0
        )
        citation_recall = (
            factual_with_supporting_citation / factual_sentences if factual_sentences > 0 else 1.0
        )
        entity_grounding_rate = (
            supported_factual_entities / total_factual_entities
            if total_factual_entities > 0
            else 1.0
        )

        metrics = Metrics(
            total_sentences=len(sentence_audits),
            factual_sentences=factual_sentences,
            cited_factual_sentences=cited_factual_sentences,
            uncited_factual_sentences=uncited_factual_sentences,
            grounded_sentences=grounded_sentences,
            total_citations=total_citations,
            unique_cited_ids=len(unique_cited),
            fabricated_citations=fabricated_citations,
            supported_citations=supported_citations_total,
            groundedness_score=groundedness_score,
            citation_precision=citation_precision,
            citation_recall=citation_recall,
            entity_grounding_rate=entity_grounding_rate,
        )

        failure_reasons = self._evaluate_gates(metrics, all_issues)
        passed = len(failure_reasons) == 0
        exit_code = 0 if passed else 1

        return AuditReport(
            passed=passed,
            exit_code=exit_code,
            answer=answer,
            chunk_count=len(resolved_chunks),
            metrics=metrics,
            sentences=sentence_audits,
            issues=all_issues,
            failure_reasons=failure_reasons,
            case_id=case_id,
            metadata=dict(metadata) if metadata else {},
        )

    def verify_batch(
        self,
        cases: Sequence[tuple[str, Sequence[Chunk], str]],
        *,
        min_pass_rate: float = 1.0,
    ) -> BatchReport:
        """Audit a batch of (answer, chunks, case_id) tuples."""
        results = [self.verify(ans, ch, case_id=cid) for ans, ch, cid in cases]
        total = len(results)
        passed_cases = sum(1 for r in results if r.passed)
        failed_cases = total - passed_cases

        if total == 0:
            return BatchReport(
                passed=True,
                exit_code=0,
                total_cases=0,
                passed_cases=0,
                failed_cases=0,
                pass_rate=1.0,
                mean_groundedness=1.0,
                mean_citation_precision=1.0,
                mean_citation_recall=1.0,
                mean_entity_grounding_rate=1.0,
                total_issues=0,
                results=[],
            )

        pass_rate = passed_cases / total
        mean_groundedness = sum(r.metrics.groundedness_score for r in results) / total
        mean_precision = sum(r.metrics.citation_precision for r in results) / total
        mean_recall = sum(r.metrics.citation_recall for r in results) / total
        mean_entity = sum(r.metrics.entity_grounding_rate for r in results) / total
        total_issues = sum(len(r.issues) for r in results)

        passed = pass_rate >= min_pass_rate
        return BatchReport(
            passed=passed,
            exit_code=0 if passed else 1,
            total_cases=total,
            passed_cases=passed_cases,
            failed_cases=failed_cases,
            pass_rate=pass_rate,
            mean_groundedness=mean_groundedness,
            mean_citation_precision=mean_precision,
            mean_citation_recall=mean_recall,
            mean_entity_grounding_rate=mean_entity,
            total_issues=total_issues,
            results=results,
        )

    def _evaluate_gates(self, metrics: Metrics, issues: list[Issue]) -> list[str]:
        cfg = self.config
        reasons: list[str] = []

        error_count = sum(1 for i in issues if i.severity == Severity.ERROR)
        warning_count = sum(1 for i in issues if i.severity == Severity.WARNING)

        if metrics.fabricated_citations > 0:
            reasons.append(f"Detected {metrics.fabricated_citations} fabricated citation(s)")

        unsupported_entities = sum(
            1
            for i in issues
            if i.kind
            in {
                IssueKind.UNSUPPORTED_NUMBER,
                IssueKind.UNSUPPORTED_PERCENTAGE,
                IssueKind.UNSUPPORTED_DATE,
                IssueKind.UNSUPPORTED_URL,
            }
        )
        if unsupported_entities > 0:
            reasons.append(
                f"Detected {unsupported_entities} unsupported numeric/date/percentage/URL claim(s)"
            )

        low_overlap_count = sum(1 for i in issues if i.kind == IssueKind.LOW_OVERLAP)
        if low_overlap_count > 0:
            reasons.append(f"Detected {low_overlap_count} low-overlap cited sentence(s)")

        uncited_errors = sum(
            1 for i in issues if i.kind == IssueKind.UNCITED_CLAIM and i.severity == Severity.ERROR
        )
        if uncited_errors > 0:
            reasons.append(f"Detected {uncited_errors} uncited factual claim(s)")

        if metrics.groundedness_score < cfg.min_groundedness:
            reasons.append(
                f"Groundedness score {metrics.groundedness_score:.2%} is below "
                f"threshold {cfg.min_groundedness:.2%}"
            )
        if metrics.citation_precision < cfg.min_citation_precision:
            reasons.append(
                f"Citation precision {metrics.citation_precision:.2%} is below "
                f"threshold {cfg.min_citation_precision:.2%}"
            )
        if metrics.citation_recall < cfg.min_citation_recall:
            reasons.append(
                f"Citation recall {metrics.citation_recall:.2%} is below "
                f"threshold {cfg.min_citation_recall:.2%}"
            )

        if cfg.fail_on_warnings and warning_count > 0:
            reasons.append(f"Strict mode failed on {warning_count} warning(s)")

        if error_count > 0 and not reasons:
            reasons.append(f"Audit reported {error_count} error(s)")

        return reasons


def verify_answer(
    answer: str,
    chunks: Sequence[Chunk] | Sequence[dict[str, Any]],
    *,
    config: CheckConfig | None = None,
    case_id: str | None = None,
) -> AuditReport:
    """Convenience function to verify a single RAG answer against chunks."""
    return CitationVerifier(config=config).verify(answer, chunks, case_id=case_id)
