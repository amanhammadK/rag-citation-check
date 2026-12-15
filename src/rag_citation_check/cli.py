"""Command-line interface for rag-citation-check."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from rag_citation_check import __version__
from rag_citation_check.entities import extract_entities
from rag_citation_check.models import CheckConfig
from rag_citation_check.parser import (
    load_batch_jsonl,
    load_chunks,
    load_single_input,
    split_sentences,
)
from rag_citation_check.reporter import (
    format_batch_text_report,
    format_json_report,
    format_markdown_report,
    format_text_report,
)
from rag_citation_check.text import is_factual_sentence
from rag_citation_check.verifier import CitationVerifier


def _add_threshold_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--min-groundedness",
        type=float,
        default=0.80,
        help="Minimum required groundedness score in [0.0, 1.0] (default: 0.80).",
    )
    parser.add_argument(
        "--min-precision",
        type=float,
        default=0.80,
        help="Minimum required citation precision in [0.0, 1.0] (default: 0.80).",
    )
    parser.add_argument(
        "--min-recall",
        type=float,
        default=0.80,
        help="Minimum required citation recall in [0.0, 1.0] (default: 0.80).",
    )
    parser.add_argument(
        "--min-lexical-overlap",
        type=float,
        default=0.25,
        help="Minimum content-word lexical overlap per cited sentence (default: 0.25).",
    )
    parser.add_argument(
        "--min-grounding-score",
        type=float,
        default=0.25,
        help="Minimum composite lexical/bigram grounding score per sentence (default: 0.25).",
    )
    parser.add_argument(
        "--allow-uncited",
        action="store_true",
        help="Downgrade uncited factual claims from error to warning.",
    )
    parser.add_argument(
        "--no-numeric-check",
        action="store_true",
        help="Disable numeric and percentage claim verification against cited chunks.",
    )
    parser.add_argument(
        "--no-date-check",
        action="store_true",
        help="Disable date and year verification against cited chunks.",
    )
    parser.add_argument(
        "--no-url-check",
        action="store_true",
        help="Disable URL verification against cited chunks.",
    )
    parser.add_argument(
        "--strict-numbers",
        action="store_true",
        help=(
            "Require exact numeric formatting instead of normalized equivalents "
            "(e.g. $1.5M vs 1500000)."
        ),
    )
    parser.add_argument(
        "--case-sensitive-ids",
        action="store_true",
        help="Match chunk IDs case-sensitively.",
    )
    parser.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Fail CI exit code when any warning (such as weak citations) is present.",
    )


def _config_from_args(args: argparse.Namespace) -> CheckConfig:
    for name in (
        "min_groundedness",
        "min_precision",
        "min_recall",
        "min_lexical_overlap",
        "min_grounding_score",
    ):
        value = getattr(args, name)
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"--{name.replace('_', '-')} must be between 0.0 and 1.0, got {value}")

    return CheckConfig(
        min_lexical_overlap=args.min_lexical_overlap,
        min_grounding_score=args.min_grounding_score,
        min_groundedness=args.min_groundedness,
        min_citation_precision=args.min_precision,
        min_citation_recall=args.min_recall,
        require_numeric_match=not args.no_numeric_check,
        require_percentage_match=not args.no_numeric_check,
        require_date_match=not args.no_date_check,
        require_url_match=not args.no_url_check,
        flag_uncited_claims=not args.allow_uncited,
        case_sensitive_ids=args.case_sensitive_ids,
        allow_normalized_numbers=not args.strict_numbers,
        fail_on_warnings=args.fail_on_warnings,
    )


def _read_answer_text(answer: str | None, answer_file: str | None) -> str:
    if answer is not None and answer_file is not None:
        raise ValueError("Provide either --answer or --answer-file, not both.")
    if answer is not None:
        return answer
    if answer_file == "-":
        return sys.stdin.read()
    if answer_file is not None:
        return Path(answer_file).read_text(encoding="utf-8")
    raise ValueError("Provide --answer, --answer-file, or --input.")


def _run_verify(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    case_id: str | None = None

    if args.input:
        if args.answer is not None or args.answer_file is not None or args.chunks is not None:
            raise ValueError("Do not combine --input with --answer, --answer-file, or --chunks.")
        answer_text, chunks, case_id = load_single_input(args.input)
    else:
        if not args.chunks:
            raise ValueError("Provide --chunks (or use --input for a combined JSON file).")
        answer_text = _read_answer_text(args.answer, args.answer_file)
        chunks = load_chunks(args.chunks)

    verifier = CitationVerifier(config=config)
    report = verifier.verify(answer_text, chunks, case_id=case_id)

    if args.format == "json":
        print(format_json_report(report))
    elif args.format == "markdown":
        print(format_markdown_report(report))
    else:
        print(format_text_report(report, verbose=args.verbose))

    return report.exit_code


def _run_batch(args: argparse.Namespace) -> int:
    config = _config_from_args(args)
    if not 0.0 <= args.min_pass_rate <= 1.0:
        raise ValueError(f"--min-pass-rate must be between 0.0 and 1.0, got {args.min_pass_rate}")

    if args.dataset == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(args.dataset).read_text(encoding="utf-8")

    cases = load_batch_jsonl(raw)
    verifier = CitationVerifier(config=config)
    batch_report = verifier.verify_batch(cases, min_pass_rate=args.min_pass_rate)

    if args.format == "json":
        print(format_json_report(batch_report))
    else:
        print(format_batch_text_report(batch_report, verbose=args.verbose))

    return batch_report.exit_code


def _run_inspect(args: argparse.Namespace) -> int:
    answer_text = _read_answer_text(args.answer, args.answer_file)
    sentences = split_sentences(answer_text)
    payload = []
    for idx, sent in enumerate(sentences):
        entities = extract_entities(sent.clean_text)
        factual = is_factual_sentence(sent.clean_text, entities)
        payload.append(
            {
                "index": idx,
                "text": sent.text,
                "clean_text": sent.clean_text,
                "is_factual": factual,
                "citations": sent.citations,
                "entities": [
                    {
                        "kind": e.kind,
                        "raw": e.raw,
                        "normalized": e.normalized,
                    }
                    for e in entities
                ],
            }
        )

    if args.format == "json":
        print(json.dumps({"sentences": payload}, indent=2, ensure_ascii=False))
    else:
        for item in payload:
            kind_label = "FACTUAL" if item["is_factual"] else "NON-FACTUAL"
            cites = ", ".join(f"[{c}]" for c in item["citations"]) if item["citations"] else "none"
            ents = (
                ", ".join(f"{e['kind']}:{e['raw']}->{e['normalized']}" for e in item["entities"])
                if item["entities"]
                else "none"
            )
            print(f"S{item['index'] + 1} [{kind_label}] cites={cites} entities={ents}")
            print(f"   {item['text']}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the root argparse CLI parser."""
    parser = argparse.ArgumentParser(
        prog="rag-citation-check",
        description=(
            "Deterministic offline verifier for RAG answers and inline citations. "
            "Detects fabricated chunk IDs, unsupported numbers/dates/percentages/URLs, "
            "low-overlap hallucinations, and uncited factual claims."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # verify subcommand
    verify_parser = subparsers.add_parser(
        "verify",
        help="Audit a single RAG answer against retrieved source chunks.",
    )
    verify_parser.add_argument("--answer", help="Inline answer text to audit.")
    verify_parser.add_argument(
        "--answer-file",
        help="Path to answer text file (or '-' to read from stdin).",
    )
    verify_parser.add_argument(
        "--chunks",
        help="Path to retrieved source chunks file (JSON or JSONL).",
    )
    verify_parser.add_argument(
        "--input",
        help="Path to a combined JSON file containing both 'answer' and 'chunks'.",
    )
    verify_parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Output format (default: text).",
    )
    verify_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include per-sentence breakdown and full sentence context in text output.",
    )
    _add_threshold_flags(verify_parser)
    verify_parser.set_defaults(func=_run_verify)

    # batch subcommand
    batch_parser = subparsers.add_parser(
        "batch",
        help="Audit a JSONL evaluation dataset of {id?, answer, chunks} records.",
    )
    batch_parser.add_argument(
        "--dataset",
        required=True,
        help="Path to JSONL evaluation file (or '-' to read from stdin).",
    )
    batch_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    batch_parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=1.0,
        help="Minimum fraction of passing cases required for exit code 0 (default: 1.0).",
    )
    batch_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include detailed findings for each failed case.",
    )
    _add_threshold_flags(batch_parser)
    batch_parser.set_defaults(func=_run_batch)

    # inspect subcommand
    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect sentence splitting, extracted citations, and verifiable entities.",
    )
    inspect_parser.add_argument("--answer", help="Inline answer text to inspect.")
    inspect_parser.add_argument(
        "--answer-file",
        help="Path to answer text file (or '-' to read from stdin).",
    )
    inspect_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    inspect_parser.set_defaults(func=_run_inspect)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit code (0=pass, 1=audit fail, 2=input error)."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    try:
        return int(args.func(args))
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
