"""Deterministic extraction and matching of numbers, percentages, dates, and URLs."""

from __future__ import annotations

import math
import re
from urllib.parse import urlparse

from rag_citation_check.models import ExtractedEntity

_MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_MAGNITUDE_MULTIPLIERS: dict[str, float] = {
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "million": 1e6,
    "b": 1e9,
    "bn": 1e9,
    "billion": 1e9,
    "t": 1e12,
    "trillion": 1e12,
}

_URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"'\)\]]+",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"\b(1[89]\d{2}|20\d{2}|2100)-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b")

_SLASH_DATE_RE = re.compile(
    r"\b(0?[1-9]|1[0-2])/(0?[1-9]|[12]\d|3[01])/(1[89]\d{2}|20\d{2}|2100)\b"
)

_MONTH_PATTERN = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)

_MONTH_DAY_YEAR_RE = re.compile(
    rf"\b({_MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,\s*|\s+)(1[89]\d{{2}}|20\d{{2}}|2100)\b",
    re.IGNORECASE,
)

_DAY_MONTH_YEAR_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_PATTERN})\.?(?:,\s*|\s+)(1[89]\d{{2}}|20\d{{2}}|2100)\b",
    re.IGNORECASE,
)

_MONTH_YEAR_RE = re.compile(
    rf"\b({_MONTH_PATTERN})\.?\s+(1[89]\d{{2}}|20\d{{2}}|2100)\b",
    re.IGNORECASE,
)

_QUARTER_YEAR_RE = re.compile(
    r"\b(Q[1-4])\s+(1[89]\d{2}|20\d{2}|2100)\b",
    re.IGNORECASE,
)

_STANDALONE_YEAR_RE = re.compile(
    r"(?<![$€£¥\w.])(19\d{2}|20\d{2})"
    r"(?!\w|\.\d|\s*(?:ms|s|kb|mb|gb|tb|px|%|percent|pct|usd|eur|gbp|dollars)\b)",
    re.IGNORECASE,
)

_PERCENTAGE_RE = re.compile(
    r"(?<![\w$€£¥])([-+]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(%|percent\b|per\s+cent\b|pct\b)",
    re.IGNORECASE,
)

# Multi-segment version strings (e.g. 3.10.2, v2.4, v1.0.0)
_VERSION_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:v(\d+\.\d+(?:\.\d+)*)|(\d+\.\d+\.\d+(?:\.\d+)*))(?![A-Za-z0-9_.])",
    re.IGNORECASE,
)

# General numbers, currency amounts, magnitudes (e.g. $4.2M, 1,200, 250ms, 3.14)
_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_.])"
    r"(?:[$€£¥]\s*)?"
    r"([-+]?\d+(?:,\d{3})*(?:\.\d+)?)"
    r"(?:\s*(thousand|million|billion|trillion|bn|[kKmMbBtT])(?![A-Za-z]))?",
    re.IGNORECASE,
)


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(not (end <= s or start >= e) for s, e in spans)


def normalize_url(raw_url: str) -> str:
    """Normalize URL for deterministic comparison."""
    cleaned = raw_url.rstrip(".,;:!?)'\"")
    if cleaned.lower().startswith("www."):
        cleaned = "https://" + cleaned
    parsed = urlparse(cleaned)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{host}{path}{query}"


def _format_float(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.6g}"


def extract_entities(text: str) -> list[ExtractedEntity]:
    """Extract URLs, dates, percentages, and numbers without overlapping spans."""
    entities: list[ExtractedEntity] = []
    used_spans: list[tuple[int, int]] = []

    # 1. URLs
    for match in _URL_RE.finditer(text):
        raw = match.group(0).rstrip(".,;:!?)'\"")
        if not raw:
            continue
        start = match.start()
        end = start + len(raw)
        if _overlaps(start, end, used_spans):
            continue
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="url",
                raw=raw,
                normalized=normalize_url(raw),
                start=start,
                end=end,
            )
        )

    # 2. Dates (ordered from most specific to least specific)
    for match in _ISO_DATE_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="date",
                raw=match.group(0),
                normalized=f"{year:04d}-{month:02d}-{day:02d}",
                start=start,
                end=end,
            )
        )

    for match in _SLASH_DATE_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        month, day, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="date",
                raw=match.group(0),
                normalized=f"{year:04d}-{month:02d}-{day:02d}",
                start=start,
                end=end,
            )
        )

    for match in _MONTH_DAY_YEAR_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        month = _MONTH_MAP[match.group(1).lower()]
        day = int(match.group(2))
        year = int(match.group(3))
        if 1 <= day <= 31:
            used_spans.append((start, end))
            entities.append(
                ExtractedEntity(
                    kind="date",
                    raw=match.group(0),
                    normalized=f"{year:04d}-{month:02d}-{day:02d}",
                    start=start,
                    end=end,
                )
            )

    for match in _DAY_MONTH_YEAR_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        day = int(match.group(1))
        month = _MONTH_MAP[match.group(2).lower()]
        year = int(match.group(3))
        if 1 <= day <= 31:
            used_spans.append((start, end))
            entities.append(
                ExtractedEntity(
                    kind="date",
                    raw=match.group(0),
                    normalized=f"{year:04d}-{month:02d}-{day:02d}",
                    start=start,
                    end=end,
                )
            )

    for match in _MONTH_YEAR_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        month = _MONTH_MAP[match.group(1).lower()]
        year = int(match.group(2))
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="date",
                raw=match.group(0),
                normalized=f"{year:04d}-{month:02d}",
                start=start,
                end=end,
            )
        )

    for match in _QUARTER_YEAR_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        quarter = match.group(1).upper()
        year = int(match.group(2))
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="date",
                raw=match.group(0),
                normalized=f"{year:04d}-{quarter}",
                start=start,
                end=end,
            )
        )

    for match in _STANDALONE_YEAR_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        year = int(match.group(1))
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="date",
                raw=match.group(0),
                normalized=f"{year:04d}",
                start=start,
                end=end,
            )
        )

    # 3. Percentages
    for match in _PERCENTAGE_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        num_str = match.group(1).replace(",", "")
        try:
            value = float(num_str)
        except ValueError:
            continue
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="percentage",
                raw=match.group(0).strip(),
                normalized=f"{_format_float(value)}%",
                start=start,
                end=end,
                numeric_value=value,
            )
        )

    # 4. Version numbers (preserved as exact dotted strings)
    for match in _VERSION_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        ver = match.group(1) or match.group(2)
        if not ver:
            continue
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="number",
                raw=match.group(0),
                normalized=f"v{ver}",
                start=start,
                end=end,
                is_version=True,
            )
        )

    # 5. General numbers / currencies / magnitudes
    for match in _NUMBER_RE.finditer(text):
        start, end = match.span()
        if _overlaps(start, end, used_spans):
            continue
        num_str = match.group(1).replace(",", "")
        mag = match.group(2)
        try:
            value = float(num_str)
        except ValueError:
            continue
        if mag:
            mult = _MAGNITUDE_MULTIPLIERS.get(mag.lower())
            if mult is not None:
                value *= mult
        used_spans.append((start, end))
        entities.append(
            ExtractedEntity(
                kind="number",
                raw=match.group(0).strip(),
                normalized=_format_float(value),
                start=start,
                end=end,
                numeric_value=value,
            )
        )

    entities.sort(key=lambda e: e.start)
    return entities


def _date_matches(claim_date: str, source_date: str) -> bool:
    """Return True if source_date supports claim_date.

    Exact matches pass; coarser dates in the claim (e.g. '2025' or '2025-03')
    are supported by more specific source dates (e.g. '2025-03-14').
    """
    if claim_date == source_date:
        return True
    if len(claim_date) == 4 and source_date.startswith(claim_date):
        return True
    return len(claim_date) == 7 and claim_date[5] != "Q" and source_date.startswith(claim_date)


def _url_matches(claim_url: str, source_url: str) -> bool:
    if claim_url == source_url:
        return True
    # Allow source full URL to support bare domain mention if claim has no path.
    return "/" not in claim_url and (
        source_url == claim_url or source_url.startswith(claim_url + "/")
    )


def entity_supported_by_source(
    entity: ExtractedEntity,
    source_entities: list[ExtractedEntity],
    source_text: str,
    *,
    allow_normalized_numbers: bool = True,
) -> bool:
    """Check whether a single claim entity is supported by a source chunk."""
    if entity.kind == "url":
        for src in source_entities:
            if src.kind == "url" and _url_matches(entity.normalized, src.normalized):
                return True
        return entity.normalized in source_text.lower()

    if entity.kind == "date":
        for src in source_entities:
            if src.kind == "date" and _date_matches(entity.normalized, src.normalized):
                return True
        return False

    if entity.kind == "percentage":
        for src in source_entities:
            if src.kind != "percentage":
                continue
            if not allow_normalized_numbers:
                if entity.raw.replace(",", "").lower() == src.raw.replace(",", "").lower():
                    return True
            elif (
                entity.numeric_value is not None
                and src.numeric_value is not None
                and math.isclose(
                    entity.numeric_value, src.numeric_value, rel_tol=1e-6, abs_tol=1e-9
                )
            ):
                return True
        return False

    if entity.kind == "number":
        if entity.is_version:
            ver_core = entity.normalized.lstrip("v")
            for src in source_entities:
                if src.is_version and src.normalized == entity.normalized:
                    return True
            return bool(
                re.search(rf"(?<![0-9.])v?{re.escape(ver_core)}(?![0-9.])", source_text, re.I)
            )

        if not allow_normalized_numbers:
            raw_clean = entity.raw.replace(",", "").strip().lower()
            for src in source_entities:
                if src.kind == "number" and src.raw.replace(",", "").strip().lower() == raw_clean:
                    return True
            return False

        for src in source_entities:
            if (
                src.kind == "number"
                and not src.is_version
                and entity.numeric_value is not None
                and src.numeric_value is not None
                and math.isclose(
                    entity.numeric_value, src.numeric_value, rel_tol=1e-6, abs_tol=1e-9
                )
            ):
                return True
            # Allow a standalone 4-digit number to match a date year if appropriate?
            # No: years are already extracted as kind="date", keeping types cleanly separated.
        return False

    return False
