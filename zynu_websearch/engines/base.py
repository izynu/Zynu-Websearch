"""Base classes for search engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional

from ..types import EngineInfo, EngineKind, EngineGroup, SearchHit, SearchResponse
from ..config import CONFIG
from ..net import HttpClient
from ..breaker import BREAKERS, CircuitOpenError


@dataclass(frozen=True)
class EngineConfig:
    """Configuration for a search engine."""

    name: str
    kind: EngineKind
    groups: tuple[EngineGroup, ...]
    enabled: bool = True
    note: str = ""
    blocked_reason: Optional[str] = None
    base_url: str = ""
    rate_limit: float = 1.0  # requests per second


class SearchEngine(ABC):
    """Abstract base class for search engines."""

    def __init__(self, config: EngineConfig, client: HttpClient):
        self.config = config
        self.client = client
        self.breaker = BREAKERS.get(config.name)

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def info(self) -> EngineInfo:
        return EngineInfo(
            name=self.config.name,
            kind=self.config.kind,
            groups=self.config.groups,
            enabled=self.config.enabled,
            note=self.config.note,
            blocked_reason=self.config.blocked_reason,
        )

    @abstractmethod
    async def search(
        self,
        query: str,
        limit: int = 10,
        **kwargs,
    ) -> SearchResponse:
        """Execute a search query."""
        pass

    async def _search_with_breaker(
        self,
        query: str,
        limit: int = 10,
        **kwargs,
    ) -> SearchResponse:
        """Wrap search with circuit breaker."""
        try:
            return await self.breaker.acall(lambda: self.search(query, limit, **kwargs))
        except CircuitOpenError:
            return SearchResponse(
                query=query,
                results=(),
                engines_used=(self.name,),
                meta={"error": "circuit_open", "engine": self.name},
            )

    def _build_hits(
        self,
        raw_results: list[dict[str, Any]],
        query: str,
        limit: int,
    ) -> tuple[SearchHit, ...]:
        """Convert raw engine results to SearchHit objects."""
        hits = []
        for i, item in enumerate(raw_results[:limit]):
            hit = SearchHit(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("snippet", ""),
                engine=self.name,
                rank=i + 1,
                meta=item.get("meta", {}),
            )
            hits.append(hit)
        return tuple(hits)
