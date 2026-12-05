"""Relevance filtering for search results."""

from __future__ import annotations

import re
from typing import Any

from ..types import SearchHit, SearchResponse
from ..config import CONFIG


# Stop words for query term extraction
STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "he", "in", "is", "it", "its", "of", "on", "that", "the",
    "to", "was", "were", "will", "with", "the", "this", "but", "they",
    "have", "had", "what", "when", "where", "who", "which", "why", "how",
    "can", "could", "should", "would", "may", "might", "must", "shall",
    "do", "does", "did", "done", "doing", "been", "being", "get", "got",
    "go", "going", "went", "come", "came", "see", "saw", "seen", "know",
    "knew", "known", "think", "thought", "want", "wanted", "need", "needed",
})


def extract_terms(query: str) -> set[str]:
    """Extract meaningful terms from a query."""
    # Split on non-word characters, lowercase
    words = re.findall(r"\b\w+\b", query.lower())
    # Filter stop words and short terms
    return {w for w in words if len(w) > 2 and w not in STOP_WORDS}


def term_overlap(query_terms: set[str], text: str) -> float:
    """Calculate term overlap ratio between query and text."""
    if not query_terms:
        return 1.0

    text_words = set(re.findall(r"\b\w+\b", text.lower()))
    if not text_words:
        return 0.0

    overlap = query_terms & text_words
    return len(overlap) / len(query_terms)


def is_relevant(hit: SearchHit, query: str, threshold: float = 0.15) -> bool:
    """Check if a search hit is relevant to the query."""
    if not CONFIG.relevance_filter:
        return True

    query_terms = extract_terms(query)
    if not query_terms:
        return True

    # Check title and snippet
    title_overlap = term_overlap(query_terms, hit.title)
    snippet_overlap = term_overlap(query_terms, hit.snippet)

    # Use max of title and snippet overlap
    max_overlap = max(title_overlap, snippet_overlap)

    return max_overlap >= threshold


def filter_relevant(
    response: SearchResponse,
    query: str,
    threshold: float = 0.15,
) -> SearchResponse:
    """Filter out off-topic results."""
    if not CONFIG.relevance_filter:
        return response

    query_terms = extract_terms(query)
    if not query_terms:
        return response

    relevant = []
    filtered = 0

    for hit in response.results:
        if is_relevant(hit, query, threshold):
            relevant.append(hit)
        else:
            filtered += 1

    # If all results filtered, return error-like response
    if not relevant and response.results:
        return SearchResponse(
            query=response.query,
            results=(),
            engines_used=response.engines_used,
            filtered_off_topic=len(response.results),
            cache_hit=response.cache_hit,
            elapsed_ms=response.elapsed_ms,
            meta={**response.meta, "error": "all_results_off_topic"},
        )

    return SearchResponse(
        query=response.query,
        results=tuple(relevant),
        engines_used=response.engines_used,
        filtered_off_topic=filtered,
        cache_hit=response.cache_hit,
        elapsed_ms=response.elapsed_ms,
        meta=response.meta,
    )
