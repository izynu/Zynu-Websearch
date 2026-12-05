"""Core data types for Zynu-Websearch."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class EngineKind(str, Enum):
    """Classification of search engine type."""

    HTML = "html"      # Scrapes HTML SERP
    API = "api"        # JSON/XML API
    RSS = "rss"        # RSS/Atom feed
    HYBRID = "hybrid"  # Multiple strategies


class EngineGroup(str, Enum):
    """Predefined engine groups for convenient selection."""

    WEB = "web"
    NEWS = "news"
    CODE = "code"
    ACADEMIC = "academic"
    SOCIAL = "social"
    MEDIA = "media"
    REFERENCE = "reference"
    INDIE = "indie"
    ALL = "all"
    FAST = "fast"


@dataclass(frozen=True)
class EngineInfo:
    """Metadata about a search engine."""

    name: str
    kind: EngineKind
    groups: tuple[EngineGroup, ...]
    enabled: bool
    note: str = ""
    blocked_reason: Optional[str] = None


@dataclass(frozen=True)
class SearchHit:
    """A single search result."""

    title: str
    url: str
    snippet: str
    engine: str
    rank: int
    score: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    # Agreement tracking (for RRF fusion)
    agreement: int = 1
    also_in: tuple[str, ...] = ()
    independent: int = 1


@dataclass(frozen=True)
class SearchResponse:
    """Response from a search operation."""

    query: str
    results: tuple[SearchHit, ...]
    engines_used: tuple[str, ...]
    filtered_off_topic: int = 0
    cache_hit: bool = False
    elapsed_ms: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "results": [
                {
                    "title": r.title,
                    "url": r.url,
                    "snippet": r.snippet,
                    "engine": r.engine,
                    "rank": r.rank,
                    "score": r.score,
                    "meta": r.meta,
                    "agreement": r.agreement,
                    "also_in": r.also_in,
                    "independent": r.independent,
                }
                for r in self.results
            ],
            "engines_used": list(self.engines_used),
            "filtered_off_topic": self.filtered_off_topic,
            "cache_hit": self.cache_hit,
            "elapsed_ms": self.elapsed_ms,
            "meta": self.meta,
        }


@dataclass(frozen=True)
class FetchResponse:
    """Response from a page fetch operation."""

    url: str
    content: str
    format: str  # markdown, text, html
    title: Optional[str] = None
    passages: tuple[str, ...] = ()
    passage_matched: bool = False
    total_chars: int = 0
    truncated: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "content": self.content,
            "format": self.format,
            "title": self.title,
            "passages": list(self.passages),
            "passage_matched": self.passage_matched,
            "total_chars": self.total_chars,
            "truncated": self.truncated,
            "meta": self.meta,
        }


@dataclass(frozen=True)
class EngineHealth:
    """Health check result for a single engine."""

    engine: str
    ok: bool
    count: int
    seconds: float
    top_result: str = ""
    error: str = ""


@dataclass(frozen=True)
class HealthReport:
    """Aggregate health check report."""

    query: str
    engines: tuple[EngineHealth, ...]
    ok: int
    total: int
    elapsed_ms: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "engines": [
                {
                    "engine": e.engine,
                    "ok": e.ok,
                    "count": e.count,
                    "seconds": e.seconds,
                    "top": e.top_result,
                    "error": e.error,
                }
                for e in self.engines
            ],
            "ok": self.ok,
            "total": self.total,
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass(frozen=True)
class ServerInfo:
    """Server metadata for introspection."""

    version: str
    name: str = "zynu-websearch"
    cache_stats: dict[str, Any] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "cache_stats": self.cache_stats,
            "limits": self.limits,
        }
