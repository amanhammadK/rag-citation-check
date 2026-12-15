"""Tests for citation parsing, sentence segmentation, and chunk loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from rag_citation_check.parser import (
    extract_citations,
    load_batch_jsonl,
    load_chunks,
    load_single_input,
    split_sentences,
)


def test_extract_citations_various_formats() -> None:
    text = "Latency fell by 18% [1, 2] after enabling cache [doc_a] and retries [source: 3]."
    cites, clean = extract_citations(text, known_ids={"1", "2", "3", "doc_a"})
    assert cites == ["1", "2", "doc_a", "3"]
    assert clean == "Latency fell by 18% after enabling cache and retries."


def test_extract_citations_expands_numeric_ranges() -> None:
    cites, clean = extract_citations("See rollout benchmarks [1-3].", known_ids={"1", "2", "3"})
    assert cites == ["1", "2", "3"]
    assert clean == "See rollout benchmarks."


def test_extract_citations_preserves_markdown_links_and_ignores_prose_brackets() -> None:
    text = (
        "Read the [API Reference](https://docs.example.com/api) [optional] "
        "which notes [sic] a 30s timeout [doc_1]."
    )
    cites, clean = extract_citations(text, known_ids={"doc_1"})
    assert cites == ["doc_1"]
    assert "https://docs.example.com/api" in clean
    assert "[doc_1]" not in clean


def test_split_sentences_handles_abbreviations_decimals_urls_and_trailing_citations() -> None:
    answer = (
        "Dr. Lin reported v2.4.1 reduced p99 latency to 14.5ms at https://status.acme.dev/v2. [1] "
        "Inc. teams in the U.S. deployed it on March 4, 2025 [doc_2]."
    )
    sentences = split_sentences(answer, known_ids={"1", "doc_2"})
    assert len(sentences) == 2
    assert sentences[0].citations == ["1"]
    assert "14.5ms" in sentences[0].clean_text
    assert sentences[1].citations == ["doc_2"]
    assert "March 4, 2025" in sentences[1].clean_text


def test_split_sentences_handles_markdown_bullets() -> None:
    answer = (
        "Key changes:\n- Retry backoff defaults to 250ms [1].\n- Maximum payload size is 5MB [2]."
    )
    sentences = split_sentences(answer, known_ids={"1", "2"})
    assert len(sentences) == 3
    assert sentences[1].citations == ["1"]
    assert sentences[2].citations == ["2"]


def test_load_chunks_json_variants_and_jsonl(tmp_path: Path) -> None:
    list_file = tmp_path / "list.json"
    list_file.write_text(
        '[{"id": "c1", "text": "Alpha text."}, {"chunk_id": "c2", "content": "Beta."}]',
        encoding="utf-8",
    )
    chunks = load_chunks(list_file)
    assert [(c.id, c.text) for c in chunks] == [("c1", "Alpha text."), ("c2", "Beta.")]

    dict_file = tmp_path / "map.json"
    dict_file.write_text(
        '{"doc_a": "First passage.", "doc_b": {"text": "Second.", "title": "T"}}', encoding="utf-8"
    )
    mapped = load_chunks(dict_file)
    assert mapped[0].id == "doc_a"
    assert mapped[1].title == "T"

    jsonl_file = tmp_path / "chunks.jsonl"
    jsonl_file.write_text(
        '{"id": 1, "text": "One."}\n{"id": 2, "text": "Two."}\n', encoding="utf-8"
    )
    jsonl_chunks = load_chunks(jsonl_file)
    assert [c.id for c in jsonl_chunks] == ["1", "2"]


def test_load_single_input_and_malformed_errors(tmp_path: Path) -> None:
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_single_input(bad_json)

    missing_chunks = tmp_path / "missing.json"
    missing_chunks.write_text('{"answer": "Hello"}', encoding="utf-8")
    with pytest.raises(ValueError, match="chunks"):
        load_single_input(missing_chunks)

    with pytest.raises(ValueError, match="Invalid JSON on line 2"):
        load_batch_jsonl('{"answer": "ok", "chunks": []}\n{broken')
