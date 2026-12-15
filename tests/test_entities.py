"""Tests for deterministic entity extraction and matching."""

from __future__ import annotations

from rag_citation_check.entities import entity_supported_by_source, extract_entities


def test_extract_and_match_numbers_with_magnitudes() -> None:
    claim_ents = extract_entities("Annual revenue reached $1.5M across 1,200 enterprise seats.")
    source = "The company posted 1500000 in annual revenue with 1200 enterprise seats."
    source_ents = extract_entities(source)

    num_ents = [e for e in claim_ents if e.kind == "number"]
    assert len(num_ents) == 2
    assert all(entity_supported_by_source(e, source_ents, source) for e in num_ents)

    # Strict formatting rejects normalized mismatch ($1.5M != 1500000)
    assert not entity_supported_by_source(
        num_ents[0], source_ents, source, allow_normalized_numbers=False
    )


def test_version_strings_do_not_falsely_match_float_equivalents() -> None:
    claim_ents = extract_entities("Requires Python v3.10 or newer.")
    source = "Tested on Python v3.1 only."
    source_ents = extract_entities(source)

    ver_ents = [e for e in claim_ents if e.is_version]
    assert len(ver_ents) == 1
    assert not entity_supported_by_source(ver_ents[0], source_ents, source)

    source_ok = "Tested on Python 3.10 in CI."
    assert entity_supported_by_source(ver_ents[0], extract_entities(source_ok), source_ok)


def test_percentage_extraction_and_matching() -> None:
    claim_ents = extract_entities("Cache hit rate improved by 14.5 percent.")
    source = "Observed a 14.5% cache hit rate gain."
    source_ents = extract_entities(source)

    pct = [e for e in claim_ents if e.kind == "percentage"]
    assert len(pct) == 1
    assert pct[0].normalized == "14.5%"
    assert entity_supported_by_source(pct[0], source_ents, source)

    wrong_source = "Observed a 15% cache hit rate gain."
    assert not entity_supported_by_source(pct[0], extract_entities(wrong_source), wrong_source)


def test_date_normalization_and_granularity_matching() -> None:
    # Full date matches ISO format
    claim_full = extract_entities("The patch shipped on March 14, 2025.")
    source_iso = "Release 2025-03-14 shipped the security patch."
    source_ents = extract_entities(source_iso)

    dates = [e for e in claim_full if e.kind == "date"]
    assert len(dates) == 1
    assert dates[0].normalized == "2025-03-14"
    assert entity_supported_by_source(dates[0], source_ents, source_iso)

    # Coarser year claim is supported by full ISO date in source
    claim_year = extract_entities("The patch shipped in 2025.")
    year_ent = [e for e in claim_year if e.kind == "date"][0]
    assert entity_supported_by_source(year_ent, source_ents, source_iso)

    # More specific full date claim is NOT supported by year-only source
    source_year_only = "The patch shipped sometime in 2025."
    assert not entity_supported_by_source(
        dates[0], extract_entities(source_year_only), source_year_only
    )


def test_url_normalization_and_mismatch_detection() -> None:
    claim_ents = extract_entities("Configure hooks at https://www.docs.acme.io/guides/hooks/.")
    source_ok = "See http://docs.acme.io/guides/hooks for hook configuration."
    source_bad = "See https://docs.acme.io/guides/billing for billing."

    url_ent = [e for e in claim_ents if e.kind == "url"][0]
    assert entity_supported_by_source(url_ent, extract_entities(source_ok), source_ok)
    assert not entity_supported_by_source(url_ent, extract_entities(source_bad), source_bad)
