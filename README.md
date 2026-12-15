# rag-citation-check

Deterministic offline citation and grounding verifier for Retrieval-Augmented Generation (RAG) outputs.

`rag-citation-check` audits generated answers containing inline citations (`[1]`, `[doc_a]`, `[1, 2]`, `[source: 3]`) against their retrieved JSON or JSONL source chunks without calling an LLM judge. It runs in milliseconds with zero runtime third-party dependencies (Python 3.10+ standard library only) and returns CI-friendly exit codes.

## What It Checks

- **Fabricated chunk IDs**: verifies every cited bracket identifier maps to an actual retrieved chunk.
- **Lexical and n-gram grounding**: measures stemmed content-token recall and bigram overlap between each factual sentence and its cited chunk(s).
- **Exact factual entities**: extracts and normalizes numbers (including currency and K/M/B magnitudes), version strings, percentages, dates (ISO, month-name, quarter, year with granularity rules), and URLs, confirming each appears in the cited evidence.
- **Uncited factual claims**: identifies declarative factual sentences lacking inline citations while ignoring conversational framing and explicit source-gap abstentions.
- **Aggregate RAG metrics**: computes groundedness, citation precision, citation recall, and entity grounding rate across single answers or JSONL evaluation datasets.

## Architecture

```text
  Answer text + Retrieved chunks (JSON / JSONL)
                       |
                       v
        +-----------------------------+
        |   parser.py                 |
        |   Sentence splitter         |
        |   Inline citation extractor |
        +--------------+--------------+
                       |
           +-----------+-----------+
           |                       |
           v                       v
  +------------------+    +----------------------+
  | text.py          |    | entities.py          |
  | Stemming         |    | URLs, dates, years   |
  | Unigram & bigram |    | Percentages, numbers |
  | overlap scoring  |    | & version strings    |
  +--------+---------+    +----------+-----------+
           |                         |
           +-----------+-------------+
                       |
                       v
        +-----------------------------+
        |   verifier.py               |
        |   Per-sentence grounding    |
        |   Gate thresholds & scores  |
        +--------------+--------------+
                       |
                       v
        +-----------------------------+
        |   reporter.py / cli.py      |
        |   Text | JSON | Markdown    |
        |   Exit codes: 0 / 1 / 2     |
        +-----------------------------+
```

## Installation

Requires Python 3.10 or newer. No external runtime packages are installed.

```bash
pip install git+https://github.com/amanhammadK/rag-citation-check.git
```

For local development:

```bash
git clone https://github.com/amanhammadK/rag-citation-check.git
cd rag-citation-check
pip install -e ".[dev]"
```

## Quick Start

### 1. Audit a single answer

```bash
rag-citation-check verify \
  --answer-file examples/answer.txt \
  --chunks examples/chunks.json
```

Sample output (exits with code `1`):

```text
RAG Citation Audit: FAIL
========================
Chunks loaded:        2
Sentences:            3 total (3 factual, 1 grounded, 1 uncited)
Citations:            3 total (3 unique, 2 supported, 1 fabricated)
Groundedness:         33.3%
Citation Precision:   66.7%
Citation Recall:      66.7%
Entity Grounding:     83.3%

Failure Reasons:
  - Detected 1 fabricated citation(s)
  - Detected 1 unsupported numeric/date/percentage/URL claim(s)
  - Detected 1 uncited factual claim(s)
  - Groundedness score 33.33% is below threshold 80.00%
  - Citation precision 66.67% is below threshold 80.00%
  - Citation recall 66.67% is below threshold 80.00%

Findings (3):
  [ERROR] S1 (fabricated_citation): Cited chunk ID '[99]' does not exist in retrieved sources.
  [ERROR] S1 (unsupported_percentage): Unsupported percentage '45%' not found in cited chunk(s) [1].
  [ERROR] S3 (uncited_claim): Factual claim has no inline citation.
```

### 2. Emit JSON or Markdown for CI pipelines

```bash
rag-citation-check verify \
  --answer-file examples/answer.txt \
  --chunks examples/chunks.json \
  --format json

rag-citation-check verify \
  --answer-file examples/answer.txt \
  --chunks examples/chunks.json \
  --format markdown >> "$GITHUB_STEP_SUMMARY"
```

### 3. Batch-audit a JSONL eval set

Each line in the JSONL file contains `{"id": "...", "answer": "...", "chunks": [...]}`:

```bash
rag-citation-check batch \
  --dataset evals/rag_outputs.jsonl \
  --min-pass-rate 0.95 \
  --format json
```

### 4. Inspect parsed sentences and entities

```bash
rag-citation-check inspect \
  --answer "Revenue rose 12% to $1.5M in Q1 2025 [1]." \
  --format json
```

### 5. Python API

```python
from rag_citation_check import CheckConfig, Chunk, verify_answer

chunks = [
    Chunk(
        id="1",
        text="Checkout p99 latency dropped 34% to 120ms after the 2025-02-18 migration.",
    )
]
answer = "Checkout p99 latency dropped 34% to 120ms on February 18, 2025 [1]."

report = verify_answer(answer, chunks, config=CheckConfig(min_groundedness=0.9))
print(report.passed, report.metrics.groundedness_score)
```

## CLI Reference

### Subcommands

| Subcommand | Purpose |
| :--- | :--- |
| `verify` | Audit a single answer against a JSON/JSONL chunk file or combined `--input` JSON. |
| `batch` | Audit a JSONL dataset of `{id?, answer, chunks}` records and enforce `--min-pass-rate`. |
| `inspect` | Print segmented sentences, extracted citation IDs, and extracted entities for debugging. |

### Key Flags

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--answer` / `--answer-file` | - | Inline answer string or path (`-` for stdin). |
| `--chunks` | - | Path to retrieved chunks (JSON array, wrapper object, id-to-text map, or JSONL). |
| `--input` | - | Combined JSON object with both `answer` and `chunks` fields (`verify` only). |
| `--dataset` | - | Path to JSONL evaluation file (`batch` only, `-` for stdin). |
| `--format` | `text` | Output format: `text`, `json`, or `markdown` (`verify`). |
| `--min-groundedness` | `0.80` | Minimum fraction of grounded factual sentences. |
| `--min-precision` | `0.80` | Minimum fraction of citations that exist and support their sentence. |
| `--min-recall` | `0.80` | Minimum fraction of factual sentences backed by a supporting citation. |
| `--min-lexical-overlap` | `0.25` | Minimum stemmed content-word overlap per cited sentence. |
| `--min-grounding-score` | `0.25` | Minimum composite unigram/bigram score per cited sentence. |
| `--min-pass-rate` | `1.0` | Minimum fraction of passing cases (`batch` only). |
| `--allow-uncited` | `false` | Downgrade uncited factual claims from error to warning. |
| `--no-numeric-check` | `false` | Skip number and percentage verification. |
| `--no-date-check` | `false` | Skip date and year verification. |
| `--no-url-check` | `false` | Skip URL verification. |
| `--strict-numbers` | `false` | Require exact numeric string formatting instead of normalized equivalents. |
| `--case-sensitive-ids` | `false` | Match chunk IDs with case sensitivity. |
| `--fail-on-warnings` | `false` | Exit non-zero if any warning (such as weak citations) is emitted. |
| `-v`, `--verbose` | `false` | Include per-sentence scores and full sentence text in terminal output. |

### Exit Codes

| Exit Code | Meaning |
| :---: | :--- |
| `0` | All verification gates and thresholds passed. |
| `1` | One or more verification errors or threshold checks failed. |
| `2` | Invalid CLI arguments, missing files, or malformed JSON/JSONL input. |

## Development

```bash
ruff format --check src tests
ruff check src tests
pytest -q
python -m rag_citation_check --help
```

## License

MIT. See [LICENSE](LICENSE).
