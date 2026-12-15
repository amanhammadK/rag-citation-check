"""Tests for CLI subcommands, exit codes, and report formatters."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rag_citation_check.cli import main


def _write_fixture_chunks(tmp_path: Path) -> Path:
    chunks_path = tmp_path / "chunks.json"
    chunks_path.write_text(
        json.dumps(
            [
                {
                    "id": "c1",
                    "text": "Deployment v2.3.0 launched on 2025-05-10 with 99.95% uptime.",
                },
                {
                    "id": "c2",
                    "text": "Runbooks are hosted at https://ops.example.org/runbooks/deploy.",
                },
            ]
        ),
        encoding="utf-8",
    )
    return chunks_path


def test_cli_verify_pass_text_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    chunks_path = _write_fixture_chunks(tmp_path)
    answer = (
        "Deployment v2.3.0 launched on May 10, 2025 with 99.95% uptime [c1]. "
        "Runbooks live at https://ops.example.org/runbooks/deploy [c2]."
    )

    code = main(["verify", "--answer", answer, "--chunks", str(chunks_path), "--verbose"])
    assert code == 0
    out = capsys.readouterr().out
    assert "RAG Citation Audit: PASS" in out
    assert "Sentence Breakdown:" in out

    code_json = main(
        ["verify", "--answer", answer, "--chunks", str(chunks_path), "--format", "json"]
    )
    assert code_json == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["metrics"]["groundedness_score"] == 1.0


def test_cli_verify_fail_markdown_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chunks_path = _write_fixture_chunks(tmp_path)
    answer = "Deployment v2.3.0 launched on May 10, 2025 with 95.0% uptime [c1][c99]."

    code = main(
        ["verify", "--answer", answer, "--chunks", str(chunks_path), "--format", "markdown"]
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "## RAG Citation Check: FAIL" in out
    assert "fabricated_citation" in out
    assert "unsupported_percentage" in out


def test_cli_verify_combined_input_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    combined = tmp_path / "case.json"
    combined.write_text(
        json.dumps(
            {
                "id": "eval-42",
                "answer": "Runbooks are hosted at https://ops.example.org/runbooks/deploy [c2].",
                "chunks": [
                    {
                        "id": "c2",
                        "text": "Runbooks are hosted at https://ops.example.org/runbooks/deploy.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    code = main(["verify", "--input", str(combined), "--format", "json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["case_id"] == "eval-42"
    assert payload["passed"] is True


def test_cli_batch_command_exit_codes_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dataset = tmp_path / "eval.jsonl"
    records = [
        {
            "id": "q1",
            "answer": "Deployment v2.3.0 launched on 2025-05-10 with 99.95% uptime [c1].",
            "chunks": [
                {"id": "c1", "text": "Deployment v2.3.0 launched on 2025-05-10 with 99.95% uptime."}
            ],
        },
        {
            "id": "q2",
            "answer": "Deployment v2.3.0 launched on 2025-05-10 with 12% uptime [c9].",
            "chunks": [
                {"id": "c1", "text": "Deployment v2.3.0 launched on 2025-05-10 with 99.95% uptime."}
            ],
        },
    ]
    dataset.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    code_fail = main(["batch", "--dataset", str(dataset), "--verbose"])
    assert code_fail == 1
    out = capsys.readouterr().out
    assert "RAG Citation Batch Audit: FAIL" in out
    assert "q2" in out

    code_pass = main(
        ["batch", "--dataset", str(dataset), "--min-pass-rate", "0.5", "--format", "json"]
    )
    assert code_pass == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["total_cases"] == 2
    assert payload["passed_cases"] == 1


def test_cli_inspect_subcommand(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "inspect",
            "--answer",
            "Revenue rose 12% in Q1 2025 [1].",
            "--format",
            "json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["sentences"]) == 1
    sent = payload["sentences"][0]
    assert sent["citations"] == ["1"]
    kinds = {e["kind"] for e in sent["entities"]}
    assert kinds == {"percentage", "date"}


def test_cli_input_errors_return_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing file
    code_missing = main(
        ["verify", "--answer", "Hello [1].", "--chunks", str(tmp_path / "does_not_exist.json")]
    )
    assert code_missing == 2
    assert "error:" in capsys.readouterr().err

    # Invalid threshold out of range
    chunks_path = _write_fixture_chunks(tmp_path)
    code_bad_thresh = main(
        [
            "verify",
            "--answer",
            "Deployment v2.3.0 launched [c1].",
            "--chunks",
            str(chunks_path),
            "--min-groundedness",
            "1.5",
        ]
    )
    assert code_bad_thresh == 2
    assert "error:" in capsys.readouterr().err
