"""Search aggregation with Reciprocal Rank Fusion."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Optional

from .config import CONFIG
from .net import HttpClient, Cache
from .engines import create_engines, ENGINE_SPECS, BLOCKED, ENGINE_ORDER, GROUPS, get_engine_info
from .engines.base import EngineGroup
from .types import (
    SearchHit, SearchResponse, EngineHealth, HealthReport, ServerInfo, EngineInfo
)
from .relevance import filter_relevant
from .urls import normalize_url, dedupe_urls


@dataclass
class SearchConfig:
    """Configuration for a search operation."""
    query: str
    limit: int = 10
    engines: str = ""  # Comma-separated or group name
    site: str = ""
    exclude: str = ""
    max_per_domain: int = 0
    strategy: str = "rrf"  # rrf, fast, api
    no_cache: bool = False
    timeout: float = 20.0


# Engine groups mapping
ENGINE_GROUPS: dict[str, list[str]] = {
    "web": ["brave", "bing", "yahoo", "duckduckgo", "wiby", "marginalia"],
    "news": ["bingnews", "gnews", "hn"],
    "code": ["github", "gitlab", "stackexchange", "npm", "crates"],
    "academic": ["wikipedia", "wikidata"],
    "social": ["hn", "lemmy"],
    "media": ["wikipedia", "wikinews"],
    "reference": ["wikipedia", "wikidata", "wikinews", "mwmbl"],
    "indie": ["wiby", "marginalia", "duckduckgo", "mwmbl"],
    "fast": ["brave", "bing", "duckduckgo", "bingnews", "gnews", "hn", "wikipedia"],
    "api": ["wikipedia", "wikinews", "wikidata", "mwmbl", "github", "gitlab",
            "stackexchange", "npm", "crates", "hn", "lemmy"],
    "all": [spec.config.name for spec in ENGINE_SPECS if spec.config.enabled],
}


def parse_engine_spec(spec: str) -> list[str]:
    """Parse engine specification string into list of engine names."""
    if not spec:
        return ENGINE_GROUPS["web"]  # Default

    parts = [p.strip() for p in spec.split(",")]
    engines = []

    for part in parts:
        if part in ENGINE_GROUPS:
            engines.extend(ENGINE_GROUPS[part])
        else:
            engines.append(part)

    # Deduplicate preserving order
    seen = set()
    result = []
    for e in engines:
        if e not in seen:
            seen.add(e)
            result.append(e)
    return result


async def search(
    query: str,
    limit: int = 10,
    engines: str = "",
    site: str = "",
    exclude: str = "",
    max_per_domain: int = 0,
    strategy: str = "rrf",
    no_cache: bool = False,
    timeout: float = 20.0,
    client: HttpClient | None = None,
    cache: Cache | None = None,
) -> SearchResponse:
    """
    Execute search across multiple engines with RRF fusion.
    """
    start_time = time.time()
    config = SearchConfig(
        query=query,
        limit=min(limit, CONFIG.max_results),
        engines=engines,
        site=site,
        exclude=exclude,
        max_per_domain=max_per_domain,
        strategy=strategy,
        no_cache=no_cache,
        timeout=timeout,
    )

    # Check cache
    cache_key = None
    if not no_cache and cache and cache.enabled:
        cache_key = (
            config.query, config.limit, config.engines, config.site,
            config.exclude, config.max_per_domain, config.strategy, config.timeout
        )
        cached = await cache.get(*cache_key)
        if cached:
            cached.cache_hit = True
            return cached

    # Create client if needed
    owns_client = client is None
    if owns_client:
        async with HttpClient(
            timeout=config.timeout,
            retries=CONFIG.retries,
            proxy=CONFIG.proxy,
        ) as client:
            return await _search_impl(config, client, cache, cache_key, start_time)
    else:
        return await _search_impl(config, client, cache, cache_key, start_time)


async def _search_impl(
    config: SearchConfig,
    client: HttpClient,
    cache: Cache | None,
    cache_key: tuple | None,
    start_time: float,
) -> SearchResponse:
    # Parse engine selection
    engine_names = parse_engine_spec(config.engines)

    # Create engine instances
    all_engines = await create_engines(client)
    selected_engines = {name: all_engines[name] for name in engine_names if name in all_engines}

    if not selected_engines:
        return SearchResponse(
            query=config.query,
            results=(),
            engines_used=(),
            meta={"error": "no_engines_available"},
        )

    # Execute searches in parallel
    search_tasks = []
    for name, engine in selected_engines.items():
        search_tasks.append(_safe_search(engine, config))

    engine_results = await asyncio.gather(*search_tasks, return_exceptions=True)

    # Collect results per engine
    results_by_engine: dict[str, list[SearchHit]] = {}
    engines_used = []

    for name, result in zip(selected_engines.keys(), engine_results):
        if isinstance(result, SearchResponse) and result.results:
            results_by_engine[name] = list(result.results)
            engines_used.append(name)
        elif isinstance(result, Exception):
            # Engine failed, circuit breaker handles it
            pass

    if not results_by_engine:
        return SearchResponse(
            query=config.query,
            results=(),
            engines_used=tuple(engines_used),
            meta={"error": "all_engines_failed"},
        )

    # Fuse results with Reciprocal Rank Fusion
    fused_hits = reciprocal_rank_fusion(results_by_engine, config.limit)

    # Apply site filter
    if config.site:
        fused_hits = [h for h in fused_hits if config.site in h.url]

    # Apply exclude filter
    if config.exclude:
        exclude_domains = [d.strip() for d in config.exclude.split(",")]
        fused_hits = [h for h in fused_hits if not any(d in h.url for d in exclude_domains)]

    # Apply per-domain limit
    if config.max_per_domain > 0:
        domain_counts: dict[str, int] = defaultdict(int)
        filtered = []
        for hit in fused_hits:
            domain = normalize_url(hit.url).split("/")[0]  # Get domain
            if domain_counts[domain] < config.max_per_domain:
                filtered.append(hit)
                domain_counts[domain] += 1
        fused_hits = filtered

    # Limit results
    fused_hits = fused_hits[:config.limit]

    # Relevance filtering
    response = SearchResponse(
        query=config.query,
        results=tuple(fused_hits),
        engines_used=tuple(engines_used),
        elapsed_ms=int((time.time() - start_time) * 1000),
    )

    response = filter_relevant(response, config.query)

    # Cache result (only if not empty due to engine failures)
    if cache and cache.enabled and cache_key and response.results:
        await cache.set(response, CONFIG.search_ttl, *cache_key)

    return response


async def _safe_search(engine, config: SearchConfig) -> SearchResponse:
    """Execute search with error handling."""
    try:
        return await engine.search(
            config.query,
            limit=config.limit * 2,  # Request more for fusion
            site=config.site,
        )
    except Exception:
        # Return empty response on error
        return SearchResponse(
            query=config.query,
            results=(),
            engines_used=(engine.name,),
            meta={"error": "engine_error"},
        )


def reciprocal_rank_fusion(
    results_by_engine: dict[str, list[SearchHit]],
    limit: int,
    k: int = 60,
) -> list[SearchHit]:
    """
    Reciprocal Rank Fusion (RRF) to combine ranked results.

    Score = sum(1 / (k + rank)) for each engine that returned the result.
    """
    # Group by normalized URL
    url_groups: dict[str, list[tuple[SearchHit, str]]] = defaultdict(list)

    for engine_name, hits in results_by_engine.items():
        for rank, hit in enumerate(hits, 1):
            norm_url = normalize_url(hit.url)
            url_groups[norm_url].append((hit, engine_name))

    # Calculate RRF scores
    fused = []
    for norm_url, occurrences in url_groups.items():
        # Use the best-ranked occurrence as base
        base_hit, base_engine = min(occurrences, key=lambda x: x[1].rank)

        # Calculate RRF score
        score = sum(1.0 / (k + hit.rank) for hit, _ in occurrences)

        # Track agreement
        engines = [eng for _, eng in occurrences]
        independent_engines = count_independent_engines(engines)

        fused_hit = SearchHit(
            title=base_hit.title,
            url=base_hit.url,
            snippet=base_hit.snippet,
            engine=base_engine,
            rank=base_hit.rank,
            score=score,
            meta=base_hit.meta,
            agreement=len(occurrences),
            also_in=tuple(sorted(set(engines) - {base_engine})),
            independent=independent_engines,
        )
        fused.append(fused_hit)

    # Sort by score descending
    fused.sort(key=lambda h: h.score, reverse=True)

    # Assign new ranks
    for i, hit in enumerate(fused):
        hit.rank = i + 1

    return fused


# Engine index families for independent counting
INDEX_FAMILIES = {
    "brave": "brave",
    "bing": "bing",
    "yahoo": "bing",  # Yahoo uses Bing index
    "duckduckgo": "bing",  # DDG uses Bing index
    "wiby": "wiby",
    "marginalia": "marginalia",
    "wikipedia": "wikipedia",
    "wikinews": "wikinews",
    "wikidata": "wikidata",
    "mwmbl": "mwmbl",
    "bingnews": "bing",
    "gnews": "google",
    "github": "github",
    "gitlab": "gitlab",
    "stackexchange": "stackexchange",
    "npm": "npm",
    "crates": "crates",
    "hn": "hn",
    "lemmy": "lemmy",
}


def count_independent_engines(engines: list[str]) -> int:
    """Count unique index families."""
    families = {INDEX_FAMILIES.get(e, e) for e in engines}
    return len(families)


async def check_engines(
    query: str = "python tutorial",
    timeout: float = 15.0,
    client: HttpClient | None = None,
) -> str:
    """Health check all engines and return JSON report."""
    start_time = time.time()
    owns_client = client is None
    if owns_client:
        async with HttpClient(timeout=timeout, retries=0) as client:
            return await _check_engines_impl(query, timeout, client, start_time)
    else:
        return await _check_engines_impl(query, timeout, client, start_time)


async def _check_engines_impl(
    query: str,
    timeout: float,
    client: HttpClient,
    start_time: float,
) -> str:
    all_engines = await create_engines(client)

    async def check_one(name: str, engine) -> EngineHealth:
        try:
            resp = await engine.search(query, limit=5)
            top = resp.results[0].title if resp.results else ""
            return EngineHealth(
                engine=name,
                ok=True,
                count=len(resp.results),
                seconds=resp.elapsed_ms / 1000,
                top_result=top,
            )
        except Exception as e:
            return EngineHealth(
                engine=name,
                ok=False,
                count=0,
                seconds=0,
                error=str(e)[:100],
            )

    tasks = [check_one(name, eng) for name, eng in all_engines.items()]
    results = await asyncio.gather(*tasks)

    ok_count = sum(1 for r in results if r.ok)
    report = HealthReport(
        query=query,
        engines=tuple(results),
        ok=ok_count,
        total=len(results),
        elapsed_ms=int((time.time() - start_time) * 1000),
    )

    import json
    return json.dumps(report.as_dict())


def list_engines(verbose: bool = False) -> str:
    """List all engines and groups."""
    import json

    engines = []
    for name in ENGINE_ORDER:
        info = get_engine_info(name)
        if info:
            engines.append(info)

    blocked = [{"name": k, "reason": v} for k, v in BLOCKED.items()]

    groups = {}
    for g in GROUPS:
        members = [n for n in ENGINE_ORDER if get_engine_info(n) and g in get_engine_info(n)["groups"]]
        groups[g] = members

    result = {
        "engines": engines,
        "groups": groups,
        "blocked": blocked,
    }

    if verbose:
        from . import config
        result["config"] = {k: getattr(config.CONFIG, k) for k in dir(config.CONFIG) if k.isupper()}

    return json.dumps(result, indent=2)


def server_info() -> str:
    """Get server info."""
    import json
    from . import __version__

    info = ServerInfo(version=__version__)
    return json.dumps(info.as_dict())


def expand_query(query: str) -> str:
    """Show routing and generate query variants."""
    import json

    engine_names = parse_engine_spec("")
    variants = [
        query,
        f"{query} tutorial",
        f"{query} guide",
        f"{query} documentation",
        f"how to {query}",
        f"{query} examples",
        f"{query} best practices",
    ]

    return json.dumps({
        "query": query,
        "default_engines": engine_names,
        "variants": variants,
        "routing": {
            "web": ENGINE_GROUPS["web"],
            "news": ENGINE_GROUPS["news"],
            "code": ENGINE_GROUPS["code"],
            "academic": ENGINE_GROUPS["academic"],
        },
    }, indent=2)
