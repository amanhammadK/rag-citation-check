"""Deterministic lexical tokenization, stemming, overlap scoring, and claim detection."""

from __future__ import annotations

import re

from rag_citation_check.models import ExtractedEntity

STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "above",
        "after",
        "again",
        "against",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "before",
        "being",
        "below",
        "between",
        "both",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "down",
        "during",
        "each",
        "few",
        "for",
        "from",
        "further",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "just",
        "may",
        "me",
        "might",
        "more",
        "most",
        "must",
        "my",
        "myself",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "ours",
        "ourselves",
        "out",
        "over",
        "own",
        "per",
        "same",
        "shall",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "themselves",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "us",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
        "yourself",
        "yourselves",
    }
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*")
_URL_STRIP_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)

_META_PREFIX_RE = re.compile(
    r"^(?:"
    r"here(?:'s| is| are)\b|"
    r"below(?:'s| is| are)\b|"
    r"in summary\b|"
    r"to summarize\b|"
    r"let me know\b|"
    r"please let me know\b|"
    r"hope this helps\b|"
    r"feel free to\b|"
    r"sure[,!:]|"
    r"certainly[,!:]|"
    r"of course[,!:]|"
    r"thank you\b|"
    r"thanks\b"
    r")",
    re.IGNORECASE,
)

_ABSTENTION_RE = re.compile(
    r"\b(?:"
    r"not (?:mentioned|specified|stated) in (?:the )?"
    r"(?:provided |retrieved )?(?:sources?|documents?|chunks?|context|text)|"
    r"no information (?:is )?(?:available|provided|found)|"
    r"(?:could not|cannot|can't) find (?:any )?(?:information|details|evidence)|"
    r"(?:do|does) not (?:mention|contain|specify|provide|include) "
    r"(?:any )?(?:information|details)?|"
    r"insufficient information"
    r")\b",
    re.IGNORECASE,
)

_CONSONANTS = frozenset("bcdfghjklmnpqrstvwxyz")


def stem_token(token: str) -> str:
    """Lightweight deterministic inflectional normalizer for English tokens."""
    word = token.lower().strip("'")
    if len(word) <= 3 or not word.isalpha():
        return word

    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ied") and len(word) > 4:
        return word[:-3] + "y"

    if word.endswith("ing") and len(word) > 5:
        base = word[:-3]
        if len(base) >= 3 and base[-1] == base[-2] and base[-1] in _CONSONANTS:
            base = base[:-1]
        word = base
    elif word.endswith("ed") and len(word) > 4:
        base = word[:-2]
        if len(base) >= 3 and base[-1] == base[-2] and base[-1] in _CONSONANTS:
            base = base[:-1]
        word = base
    elif word.endswith(("sses", "ches", "shes", "xes", "zes")) and len(word) > 4:
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        word = word[:-1]

    if word.endswith("ly") and len(word) > 5:
        word = word[:-2]

    # Normalize silent trailing 'e' on longer stems so configure/configured/configuring align.
    if word.endswith("e") and len(word) > 4 and word[-2] not in "aeiouy":
        word = word[:-1]

    return word


def tokenize(text: str) -> list[str]:
    """Extract normalized word tokens, splitting hyphenated compounds into parts as well."""
    cleaned = _URL_STRIP_RE.sub(" ", text)
    tokens: list[str] = []
    for match in _TOKEN_RE.finditer(cleaned):
        raw = match.group(0).lower()
        if raw.endswith("'s"):
            raw = raw[:-2]
        if "-" in raw:
            parts = [p for p in raw.split("-") if p]
            if len(parts) > 1:
                tokens.extend(parts)
                continue
        if raw:
            tokens.append(raw)
    return tokens


def content_tokens(text: str) -> list[str]:
    """Return stemmed non-stopword tokens suitable for lexical grounding checks."""
    result: list[str] = []
    for tok in tokenize(text):
        if tok in STOPWORDS:
            continue
        if len(tok) == 1 and not tok.isdigit():
            continue
        stemmed = stem_token(tok)
        if stemmed and stemmed not in STOPWORDS:
            result.append(stemmed)
    return result


def token_bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    """Build ordered token bigrams."""
    if len(tokens) < 2:
        return set()
    return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}


def compute_grounding_scores(claim_text: str, source_text: str) -> tuple[float, float, float]:
    """Compute (lexical_overlap, bigram_overlap, composite_grounding_score).

    - lexical_overlap: fraction of unique stemmed content tokens in the claim
      that appear in the source chunk(s).
    - bigram_overlap: fraction of unique stemmed content bigrams (and full-token
      bigrams when available) in the claim that appear in the source chunk(s).
    - composite_grounding_score: weighted combination of unigram recall and
      bigram recall, bounded to [0.0, 1.0].
    """
    claim_content = content_tokens(claim_text)
    source_content = content_tokens(source_text)

    if not claim_content:
        return (1.0, 1.0, 1.0)
    if not source_content:
        return (0.0, 0.0, 0.0)

    claim_unique = set(claim_content)
    source_unique = set(source_content)
    matched_unigrams = claim_unique & source_unique
    lexical_overlap = len(matched_unigrams) / len(claim_unique)

    # Check both content-token bigrams (robust to intervening stopwords) and raw stemmed bigrams.
    claim_content_bi = token_bigrams(claim_content)
    source_content_bi = token_bigrams(source_content)

    claim_all_stemmed = [stem_token(t) for t in tokenize(claim_text)]
    source_all_stemmed = [stem_token(t) for t in tokenize(source_text)]
    claim_raw_bi = token_bigrams(claim_all_stemmed)
    source_raw_bi = token_bigrams(source_all_stemmed)

    if claim_content_bi:
        content_bi_recall = len(claim_content_bi & source_content_bi) / len(claim_content_bi)
    else:
        content_bi_recall = lexical_overlap

    if claim_raw_bi:
        raw_bi_recall = len(claim_raw_bi & source_raw_bi) / len(claim_raw_bi)
    else:
        raw_bi_recall = lexical_overlap

    bigram_overlap = max(content_bi_recall, raw_bi_recall)

    # Composite score prioritizes content-word recall while rewarding phrase continuity.
    composite = (0.75 * lexical_overlap) + (0.25 * bigram_overlap)
    composite = max(0.0, min(1.0, composite))
    return (lexical_overlap, bigram_overlap, composite)


def is_factual_sentence(clean_text: str, entities: list[ExtractedEntity]) -> bool:
    """Classify whether a sentence makes a factual claim requiring source grounding."""
    stripped = clean_text.strip()
    if not stripped:
        return False

    # Pure markdown heading lines without entities (e.g., "## Summary" or "Overview:")
    if stripped.startswith("#"):
        heading_body = stripped.lstrip("#").strip()
        if not entities and len(heading_body.split()) <= 6:
            return False

    # Questions are not factual assertions.
    if stripped.endswith("?"):
        return False

    # Explicit RAG abstentions ("I could not find this in the provided sources.")
    if not entities and _ABSTENTION_RE.search(stripped):
        return False

    # Short label/header lines ending in colon without verifiable entities.
    words = stripped.split()
    if stripped.endswith(":") and not entities and len(words) <= 6:
        return False

    # Conversational framing with no verifiable entities and short content.
    c_tokens = content_tokens(stripped)
    if _META_PREFIX_RE.match(stripped) and not entities and len(c_tokens) <= 5:
        return False

    # Any sentence carrying numbers, dates, percentages, or URLs is factual.
    if entities:
        return True

    # Very short fragments (e.g., "Done.", "Overview", "Next steps") are structural.
    return len(c_tokens) >= 3
