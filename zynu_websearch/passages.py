"""Query-focused passage extraction from fetched content."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass
class Passage:
    """A relevant passage from a document."""
    text: str
    start_char: int
    end_char: int
    score: float


def extract_passages(
    text: str,
    query: str,
    max_chars: int = 8000,
    max_passages: int = 5,
    context_chars: int = 200,
) -> tuple[list[Passage], bool]:
    """
    Extract passages relevant to the query.

    Returns (passages, any_match) where any_match indicates if query matched anything.
    """
    query_terms = set(re.findall(r"\b\w+\b", query.lower()))
    query_terms = {t for t in query_terms if len(t) > 2}

    if not query_terms or not text:
        return [], False

    # Split into paragraphs
    paragraphs = re.split(r"\n\s*\n", text)
    passages = []
    total_chars = 0
    any_match = False

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # Score paragraph by term overlap
        para_lower = para.lower()
        para_terms = set(re.findall(r"\b\w+\b", para_lower))
        overlap = query_terms & para_terms
        score = len(overlap) / len(query_terms) if query_terms else 0

        if score > 0:
            any_match = True

        if score > 0.1 or len(passages) < max_passages:
            passages.append(Passage(
                text=para,
                start_char=total_chars,
                end_char=total_chars + len(para),
                score=score,
            ))

        total_chars += len(para) + 2  # Account for newlines

        if total_chars > max_chars * 2:  # Don't process entire huge docs
            break

    # Sort by score descending
    passages.sort(key=lambda p: p.score, reverse=True)
    passages = passages[:max_passages]

    # Sort back by document order
    passages.sort(key=lambda p: p.start_char)

    # Trim to max_chars total
    result = []
    char_count = 0
    for p in passages:
        if char_count + len(p.text) > max_chars:
            # Truncate this passage
            remaining = max_chars - char_count
            if remaining > 100:
                result.append(Passage(
                    text=p.text[:remaining] + "...",
                    start_char=p.start_char,
                    end_char=p.start_char + remaining,
                    score=p.score,
                ))
            break
        result.append(p)
        char_count += len(p.text)

    return result, any_match


def merge_passages(passages: list[Passage], separator: str = "\n\n") -> str:
    """Merge passages into a single text block."""
    return separator.join(p.text for p in passages)
