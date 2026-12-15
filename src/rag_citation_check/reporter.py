"""Human-readable, Markdown, and JSON formatters for audit reports."""

from __future__ import annotations

import json

from rag_citation_check.models import AuditReport, BatchReport


def format_json_report(report: AuditReport | BatchReport, *, indent: int = 2) -> str:
    """Serialize an AuditReport or BatchReport to formatted JSON."""
    return json.dumps(report.to_dict(), indent=indent, ensure_ascii=False)


def format_text_report(report: AuditReport, *, verbose: bool = False) -> str:
    """Render a concise terminal report for a single answer audit."""
    status = "PASS" if report.passed else "FAIL"
    m = report.metrics
    header = f"RAG Citation Audit: {status}"
    if report.case_id:
        header += f" [{report.case_id}]"

    lines = [
        header,
        "=" * len(header),
        f"Chunks loaded:        {report.chunk_count}",
        f"Sentences:            {m.total_sentences} total ({m.factual_sentences} factual, "
        f"{m.grounded_sentences} grounded, {m.uncited_factual_sentences} uncited)",
        f"Citations:            {m.total_citations} total ({m.unique_cited_ids} unique, "
        f"{m.supported_citations} supported, {m.fabricated_citations} fabricated)",
        f"Groundedness:         {m.groundedness_score:.1%}",
        f"Citation Precision:   {m.citation_precision:.1%}",
        f"Citation Recall:      {m.citation_recall:.1%}",
        f"Entity Grounding:     {m.entity_grounding_rate:.1%}",
    ]

    if report.failure_reasons:
        lines.append("")
        lines.append("Failure Reasons:")
        for reason in report.failure_reasons:
            lines.append(f"  - {reason}")

    if report.issues:
        lines.append("")
        lines.append(f"Findings ({len(report.issues)}):")
        for issue in report.issues:
            sev = issue.severity.value.upper()
            lines.append(
                f"  [{sev}] S{issue.sentence_index + 1} ({issue.kind.value}): {issue.message}"
            )
            if verbose:
                lines.append(f"         Sentence: {issue.sentence}")

    if verbose and report.sentences:
        lines.append("")
        lines.append("Sentence Breakdown:")
        for s in report.sentences:
            tag = "GROUNDED" if s.grounded else "UNGROUNDED"
            if not s.is_factual:
                tag = "NON-FACTUAL"
            cites = ", ".join(f"[{c}]" for c in s.citations) if s.citations else "none"
            lines.append(
                f"  S{s.index + 1} [{tag}] cites={cites} "
                f"lex={s.lexical_overlap:.2f} bi={s.bigram_overlap:.2f} "
                f"score={s.grounding_score:.2f}"
            )
            lines.append(f"      {s.text}")

    return "\n".join(lines)


def format_markdown_report(report: AuditReport) -> str:
    """Render a Markdown summary suitable for CI job summaries or PR comments."""
    status = "PASS" if report.passed else "FAIL"
    m = report.metrics
    title = f"## RAG Citation Check: {status}"
    if report.case_id:
        title += f" (`{report.case_id}`)"

    lines = [
        title,
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        (
            f"| Groundedness | {m.groundedness_score:.1%} "
            f"({m.grounded_sentences}/{m.factual_sentences}) |"
        ),
        (
            f"| Citation Precision | {m.citation_precision:.1%} "
            f"({m.supported_citations}/{m.total_citations}) |"
        ),
        f"| Citation Recall | {m.citation_recall:.1%} |",
        f"| Entity Grounding | {m.entity_grounding_rate:.1%} |",
        f"| Fabricated Citations | {m.fabricated_citations} |",
        f"| Uncited Factual Claims | {m.uncited_factual_sentences} |",
    ]

    if report.failure_reasons:
        lines.extend(["", "### Failure Reasons", ""])
        for reason in report.failure_reasons:
            lines.append(f"- {reason}")

    if report.issues:
        lines.extend(
            [
                "",
                "### Findings",
                "",
                "| Sentence | Severity | Kind | Message |",
                "| :---: | :---: | :--- | :--- |",
            ]
        )
        for issue in report.issues:
            msg = issue.message.replace("|", "\\|")
            lines.append(
                f"| S{issue.sentence_index + 1} | `{issue.severity.value}` | "
                f"`{issue.kind.value}` | {msg} |"
            )

    return "\n".join(lines)


def format_batch_text_report(batch: BatchReport, *, verbose: bool = False) -> str:
    """Render a concise terminal report for a batch JSONL audit."""
    status = "PASS" if batch.passed else "FAIL"
    header = f"RAG Citation Batch Audit: {status}"
    lines = [
        header,
        "=" * len(header),
        f"Cases:                    {batch.total_cases} total "
        f"({batch.passed_cases} passed, {batch.failed_cases} failed)",
        f"Pass Rate:                {batch.pass_rate:.1%}",
        f"Mean Groundedness:        {batch.mean_groundedness:.1%}",
        f"Mean Citation Precision:  {batch.mean_citation_precision:.1%}",
        f"Mean Citation Recall:     {batch.mean_citation_recall:.1%}",
        f"Mean Entity Grounding:    {batch.mean_entity_grounding_rate:.1%}",
        f"Total Findings:           {batch.total_issues}",
    ]

    failed = [r for r in batch.results if not r.passed]
    if failed:
        lines.append("")
        lines.append(f"Failed Cases ({len(failed)}):")
        for res in failed:
            cid = res.case_id or "unnamed"
            reasons = "; ".join(res.failure_reasons)
            lines.append(
                f"  - {cid}: groundedness={res.metrics.groundedness_score:.1%}, "
                f"precision={res.metrics.citation_precision:.1%}, "
                f"recall={res.metrics.citation_recall:.1%} | {reasons}"
            )
            if verbose:
                for issue in res.issues:
                    lines.append(
                        f"      [{issue.severity.value.upper()}] S{issue.sentence_index + 1} "
                        f"({issue.kind.value}): {issue.message}"
                    )

    return "\n".join(lines)
