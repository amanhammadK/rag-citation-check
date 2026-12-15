"""Parsing utilities for sentences, inline citations, and JSON/JSONL inputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag_citation_check.models import Chunk

# Markdown link: [label](https://...) -- should NOT be treated as a citation bracket.
_MD_LINK_RE = re.compile(r"\[([^\[\]]+)\]\((https?://[^)\s]+)\)")

# Candidate inline citation bracket: [1], [doc_a], [1, 2], [chunk-03; doc_b], [source: 4]
_BRACKET_RE = re.compile(r"\[([^\[\]\n]{1,80})\]")

# Common editorial/non-citation bracket tokens to ignore.
_IGNORED_BRACKET_WORDS: frozenset[str] = frozenset(
    {
        "sic",
        "note",
        "todo",
        "tbd",
        "redacted",
        "omitted",
        "emphasis added",
        "citation needed",
        "x",
        " ",
    }
)

# Valid single citation ID token (after stripping optional prefix like "source:", "doc ", "ref:")
_PREFIX_RE = re.compile(r"^(?:source|src|ref|chunk|doc|id)\s*[:#]\s*", re.IGNORECASE)
_PREFIX_SPACE_NUM_RE = re.compile(r"^(?:source|src|ref|chunk|doc)\s+(\d+)$", re.IGNORECASE)
_VALID_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{0,63}$")
_INT_RANGE_RE = re.compile(r"^(\d+)\s*[-–]\s*(\d+)$")

# Abbreviations that should not trigger a sentence boundary.
_ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "dr",
        "mr",
        "mrs",
        "ms",
        "prof",
        "sr",
        "jr",
        "inc",
        "ltd",
        "corp",
        "co",
        "st",
        "vs",
        "e.g",
        "i.e",
        "etc",
        "u.s",
        "u.k",
        "no",
        "fig",
        "eq",
        "sec",
        "vol",
        "jan",
        "feb",
        "mar",
        "apr",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
    }
)

_LEADING_BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


@dataclass(frozen=True)
class ParsedSentence:
    """A segmented sentence with extracted citation IDs and cleaned text."""

    text: str
    clean_text: str
    citations: list[str]


def _is_likely_citation_token(token: str) -> bool:
    """Return True if a trimmed bracket token looks like a chunk citation ID."""
    low = token.lower().strip()
    if not low or low in _IGNORED_BRACKET_WORDS:
        return False
    # Multi-word phrases with spaces (except "source 1" etc.) are not citation IDs.
    if " " in low and not _PREFIX_SPACE_NUM_RE.match(low) and not _PREFIX_RE.match(low):
        return False
    cleaned = _normalize_citation_token(token)
    if not cleaned:
        return False
    # Require either a digit, underscore, hyphen, colon, slash, or dot in non-numeric IDs
    # OR exact match will still be checked if caller supplies known IDs.
    return bool(_VALID_ID_RE.match(cleaned))


def _normalize_citation_token(token: str) -> str:
    stripped = token.strip()
    space_num = _PREFIX_SPACE_NUM_RE.match(stripped)
    if space_num:
        return space_num.group(1)
    stripped = _PREFIX_RE.sub("", stripped).strip()
    return stripped


def extract_citations(
    text: str,
    known_ids: set[str] | None = None,
    *,
    case_sensitive: bool = False,
) -> tuple[list[str], str]:
    """Extract inline citation IDs from text and return (citations, cleaned_text).

    Preserves markdown links by converting `[label](url)` to `label url` before
    scanning bracketed citations so link text is not mistaken for a chunk ID and
    the URL remains visible to entity verification.
    """
    # Step 1: unwrap markdown links so [text](url) -> text (url)
    unwrapped = _MD_LINK_RE.sub(r"\1 (\2)", text)

    known_lookup: set[str] = set()
    if known_ids is not None:
        known_lookup = known_ids if case_sensitive else {k.lower() for k in known_ids}

    citations: list[str] = []
    seen: set[str] = set()
    spans_to_strip: list[tuple[int, int]] = []

    for match in _BRACKET_RE.finditer(unwrapped):
        inner = match.group(1).strip()
        if not inner:
            continue
        inner_low = inner.lower()
        if inner_low in _IGNORED_BRACKET_WORDS:
            continue

        # Check if the entire bracket content matches a known ID verbatim first.
        check_key = inner if case_sensitive else inner_low
        if known_ids is not None and check_key in known_lookup:
            if check_key not in seen:
                seen.add(check_key)
                citations.append(inner)
            spans_to_strip.append(match.span())
            continue

        # Split comma/semicolon-separated multi-citation brackets like [1, 2] or [doc_a; doc_b].
        parts = [p.strip() for p in re.split(r"[,;]", inner) if p.strip()]
        if not parts:
            continue

        extracted_here: list[str] = []
        valid_bracket = True

        for part in parts:
            part_key = part if case_sensitive else part.lower()
            if known_ids is not None and part_key in known_lookup:
                extracted_here.append(part)
                continue

            # Expand numeric ranges like [1-3] when not an exact known ID.
            range_match = _INT_RANGE_RE.match(part)
            if range_match:
                start_n = int(range_match.group(1))
                end_n = int(range_match.group(2))
                if 0 < start_n < end_n <= start_n + 20:
                    extracted_here.extend(str(n) for n in range(start_n, end_n + 1))
                    continue

            if not _is_likely_citation_token(part):
                valid_bracket = False
                break

            normalized = _normalize_citation_token(part)
            # If it's a single plain English word (no digits/separators) and not a known ID,
            # only treat as a citation when it looks like a short code or explicit ref prefix.
            if (
                normalized.isalpha()
                and not _PREFIX_RE.match(part)
                and (
                    known_ids is None
                    or (normalized if case_sensitive else normalized.lower()) not in known_lookup
                )
                and len(normalized) > 2
            ):
                # Plain alphabetic words like [optional] or [deprecated] are usually prose brackets,
                # unless prefixed (e.g. [ref:intro]) or matched in known chunk IDs.
                valid_bracket = False
                break

            extracted_here.append(normalized)

        if valid_bracket and extracted_here:
            for cid in extracted_here:
                dedup_key = cid if case_sensitive else cid.lower()
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    citations.append(cid)
            spans_to_strip.append(match.span())

    # Remove recognized citation brackets from clean_text
    if not spans_to_strip:
        clean_text = re.sub(r"\s+", " ", unwrapped).strip()
        return (citations, clean_text)

    out_parts: list[str] = []
    cursor = 0
    for start, end in spans_to_strip:
        out_parts.append(unwrapped[cursor:start])
        cursor = end
    out_parts.append(unwrapped[cursor:])
    clean_text = "".join(out_parts)
    # Clean up extra spaces before punctuation after stripping brackets
    clean_text = re.sub(r"\s+([.,;:!?])", r"\1", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text).strip()
    return (citations, clean_text)


def _is_abbreviation_before(text: str, dot_index: int) -> bool:
    """Return True if the period at dot_index terminates a known abbreviation."""
    j = dot_index - 1
    while j >= 0 and (text[j].isalpha() or text[j] == "."):
        j -= 1
    token = text[j + 1 : dot_index].lower().strip(".")
    return token in _ABBREVIATIONS


def _split_paragraph_into_sentences(paragraph: str) -> list[str]:
    """Split a single paragraph into sentences without breaking URLs, decimals, or citations."""
    text = paragraph.strip()
    if not text:
        return []

    sentences: list[str] = []
    start = 0
    n = len(text)
    i = 0
    bracket_depth = 0
    paren_depth = 0

    while i < n:
        ch = text[i]
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        elif ch in ".!?" and bracket_depth == 0 and paren_depth == 0:
            # Skip decimal numbers (e.g., 3.14) and dotted versions/hostnames (docs.python.org)
            if ch == "." and i + 1 < n and text[i + 1].isalnum():
                i += 1
                continue
            # Skip abbreviations (e.g., Dr., Inc., e.g.)
            if ch == "." and _is_abbreviation_before(text, i):
                i += 1
                continue
            # Consume consecutive terminal punctuation (e.g., "...") and closing quotes
            end = i + 1
            while end < n and text[end] in ".!?\"'”’":
                end += 1
            # Attach immediately trailing citations like "Revenue rose 12%. [1][2]"
            tail = end
            while tail < n:
                ws_end = tail
                while ws_end < n and text[ws_end] == " ":
                    ws_end += 1
                if ws_end < n and text[ws_end] == "[":
                    close = text.find("]", ws_end + 1)
                    if close != -1 and (close - ws_end) <= 82:
                        # Ensure it is not a markdown link starting a new sentence
                        if close + 1 < n and text[close + 1] == "(":
                            break
                        tail = close + 1
                        continue
                break
            end = tail

            # Require whitespace or end-of-string after boundary
            if end == n or text[end].isspace():
                segment = text[start:end].strip()
                if segment:
                    sentences.append(segment)
                start = end
                while start < n and text[start].isspace():
                    start += 1
                i = start
                continue
        i += 1

    remainder = text[start:].strip()
    if remainder:
        sentences.append(remainder)
    return sentences


def split_sentences(
    answer: str,
    known_ids: set[str] | None = None,
    *,
    case_sensitive: bool = False,
) -> list[ParsedSentence]:
    """Segment an answer into sentences and extract inline citations for each."""
    parsed: list[ParsedSentence] = []
    # Split on newlines first so headings, paragraphs, and bullet lists remain distinct.
    raw_lines = [line.strip() for line in answer.splitlines() if line.strip()]

    for line in raw_lines:
        stripped_line = _LEADING_BULLET_RE.sub("", line).strip()
        if not stripped_line:
            continue
        for sent in _split_paragraph_into_sentences(stripped_line):
            citations, clean_text = extract_citations(
                sent, known_ids=known_ids, case_sensitive=case_sensitive
            )
            parsed.append(ParsedSentence(text=sent, clean_text=clean_text, citations=citations))

    return parsed


def _coerce_chunk(item: Any, fallback_index: int) -> Chunk:
    """Convert a JSON object or string into a Chunk."""
    if isinstance(item, Chunk):
        return item
    if isinstance(item, str):
        return Chunk(id=str(fallback_index), text=item)
    if not isinstance(item, dict):
        raise ValueError(
            f"Expected chunk object at index {fallback_index}, got {type(item).__name__}"
        )

    raw_id = None
    for key in ("id", "chunk_id", "doc_id", "source_id", "key"):
        if key in item and item[key] is not None and str(item[key]).strip() != "":
            raw_id = str(item[key]).strip()
            break
    if raw_id is None:
        raw_id = str(fallback_index)

    raw_text = None
    for key in ("text", "content", "body", "passage", "chunk"):
        if key in item and item[key] is not None:
            raw_text = str(item[key])
            break
    if raw_text is None:
        raise ValueError(
            f"Chunk '{raw_id}' is missing a text field "
            "(expected one of: text, content, body, passage, chunk)"
        )

    title = str(item["title"]) if item.get("title") is not None else None
    source = str(item["source"]) if item.get("source") is not None else None
    metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    return Chunk(id=raw_id, text=raw_text, title=title, source=source, metadata=metadata)


def parse_chunks_data(data: Any) -> list[Chunk]:
    """Parse chunks from a list, wrapper dict, or id->text mapping."""
    if isinstance(data, list):
        return [_coerce_chunk(item, idx + 1) for idx, item in enumerate(data)]

    if isinstance(data, dict):
        for container_key in ("chunks", "documents", "sources", "contexts", "passages"):
            if container_key in data and isinstance(data[container_key], list):
                return [
                    _coerce_chunk(item, idx + 1) for idx, item in enumerate(data[container_key])
                ]

        # Single chunk object?
        if any(k in data for k in ("text", "content", "body", "passage", "chunk")):
            return [_coerce_chunk(data, 1)]

        # Mapping of id -> text or id -> chunk dict
        chunks: list[Chunk] = []
        for idx, (cid, value) in enumerate(data.items(), start=1):
            if isinstance(value, str):
                chunks.append(Chunk(id=str(cid), text=value))
            elif isinstance(value, dict):
                merged = {"id": str(cid), **value}
                chunks.append(_coerce_chunk(merged, idx))
            else:
                raise ValueError(f"Unsupported chunk value for key '{cid}': {type(value).__name__}")
        return chunks

    raise ValueError(f"Unsupported chunks container type: {type(data).__name__}")


def load_chunks(path: str | Path) -> list[Chunk]:
    """Load retrieved source chunks from a JSON or JSONL file."""
    file_path = Path(path)
    raw = file_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []

    if file_path.suffix.lower() == ".jsonl":
        items = _parse_jsonl_text(raw)
        return [_coerce_chunk(item, idx + 1) for idx, item in enumerate(items)]

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback to JSONL if multi-line JSON objects are provided without .jsonl suffix.
        items = _parse_jsonl_text(raw)
        return [_coerce_chunk(item, idx + 1) for idx, item in enumerate(items)]

    return parse_chunks_data(data)


def _parse_jsonl_text(raw: str) -> list[Any]:
    records: list[Any] = []
    for line_no, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            records.append(json.loads(stripped))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_no}: {exc.msg}") from exc
    return records


def load_single_input(path: str | Path) -> tuple[str, list[Chunk], str | None]:
    """Load a combined JSON file containing `answer` and `chunks`."""
    raw = Path(path).read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError("Input JSON file is empty")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON input: {exc.msg}") from exc

    if not isinstance(data, dict):
        raise ValueError("Combined input must be a JSON object with 'answer' and 'chunks'")
    if "answer" not in data or not isinstance(data["answer"], str):
        raise ValueError("Combined input must contain a string 'answer' field")

    chunks_raw = None
    for key in ("chunks", "documents", "sources", "contexts", "passages"):
        if key in data:
            chunks_raw = data[key]
            break
    if chunks_raw is None:
        raise ValueError("Combined input must contain a 'chunks' (or 'documents'/'sources') field")

    chunks = parse_chunks_data(chunks_raw)
    case_id = str(data["id"]) if data.get("id") is not None else None
    return (data["answer"], chunks, case_id)


def load_batch_jsonl(raw_text: str) -> list[tuple[str, list[Chunk], str]]:
    """Parse a JSONL evaluation dataset of `{id?, answer, chunks}` records."""
    records = _parse_jsonl_text(raw_text)
    cases: list[tuple[str, list[Chunk], str]] = []
    for idx, rec in enumerate(records, start=1):
        if not isinstance(rec, dict):
            raise ValueError(f"Batch record {idx} must be a JSON object")
        if "answer" not in rec or not isinstance(rec["answer"], str):
            raise ValueError(f"Batch record {idx} is missing a string 'answer' field")
        chunks_raw = None
        for key in ("chunks", "documents", "sources", "contexts", "passages"):
            if key in rec:
                chunks_raw = rec[key]
                break
        if chunks_raw is None:
            raise ValueError(f"Batch record {idx} is missing a 'chunks' field")
        case_id = str(rec["id"]) if rec.get("id") is not None else f"case-{idx}"
        cases.append((rec["answer"], parse_chunks_data(chunks_raw), case_id))
    return cases
