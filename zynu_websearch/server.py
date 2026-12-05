"""MCP Server for Zynu-Websearch."""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from .config import CONFIG
from .net import HttpClient, Cache
from .aggregate import (
    search,
    check_engines,
    list_engines,
    server_info,
    expand_query,
    parse_engine_spec,
)
from .fetch import fetch, multi_fetch
from .types import SearchResponse

# Configure logging
logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
for noisy in ("httpx", "httpcore", "urllib3"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

# Global instances
_http_client: HttpClient | None = None
_cache: Cache | None = None


def get_client() -> HttpClient:
    """Get or create global HTTP client."""
    global _http_client
    if _http_client is None:
        _http_client = HttpClient(
            timeout=CONFIG.timeout,
            retries=CONFIG.retries,
            proxy=CONFIG.proxy,
        )
    return _http_client


def get_cache() -> Cache:
    """Get or create global cache."""
    global _cache
    if _cache is None:
        _cache = Cache(enabled=CONFIG.cache_enabled)
    return _cache


# Create MCP server
mcp = FastMCP("zynu-websearch")


@mcp.tool()
async def web_search(
    query: str,
    limit: int = 10,
    engines: str = "",
    site: str = "",
    exclude: str = "",
    max_per_domain: int = 0,
    strategy: str = "rrf",
    no_cache: bool = False,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """
    Search the web using multiple keyless engines with Reciprocal Rank Fusion.

    Args:
        query: Search query string
        limit: Maximum results to return (default: 10, max: 50)
        engines: Comma-separated engine names or group (web, news, code, academic, social, media, reference, indie, all, fast, api)
        site: Restrict results to domain (e.g., "github.com")
        exclude: Comma-separated domains to exclude
        max_per_domain: Maximum results per domain (0 = unlimited)
        strategy: Search strategy (rrf, fast, api)
        no_cache: Bypass cache
        timeout: Per-engine timeout in seconds

    Returns:
        Search results with fused ranking, agreement scores, and metadata
    """
    client = get_client()
    cache = get_cache()

    resp = await search(
        query=query,
        limit=limit,
        engines=engines,
        site=site,
        exclude=exclude,
        max_per_domain=max_per_domain,
        strategy=strategy,
        no_cache=no_cache,
        timeout=timeout,
        client=client,
        cache=cache,
    )
    return resp.as_dict()


@mcp.tool()
async def search_engine(
    engine: str,
    query: str,
    limit: int = 10,
    site: str = "",
) -> dict[str, Any]:
    """
    Run a single named search engine and return raw results.

    Args:
        engine: Engine name (brave, bing, duckduckgo, wikipedia, github, etc.)
        query: Search query
        limit: Maximum results
        site: Restrict to domain

    Returns:
        Raw results from the specified engine
    """
    client = get_client()
    from .engines import create_engines

    all_engines = await create_engines(client)
    if engine not in all_engines:
        return {"error": f"Engine not found: {engine}", "available": list(all_engines.keys())}

    eng = all_engines[engine]
    resp = await eng.search(query, limit=limit, site=site)
    return resp.as_dict()


@mcp.tool()
async def fetch_url(
    url: str,
    max_chars: int = 20000,
    fmt: str = "markdown",
    query: str = "",
) -> dict[str, Any]:
    """
    Fetch a URL and return content as markdown, text, or HTML.

    Args:
        url: URL to fetch
        max_chars: Maximum characters to return
        fmt: Output format (markdown, text, html)
        query: Optional query for passage-focused extraction

    Returns:
        Extracted content with metadata
    """
    client = get_client()
    resp = await fetch(url, max_chars=max_chars, fmt=fmt, query=query, client=client)
    return resp.as_dict()


@mcp.tool()
async def multi_fetch(
    urls: list[str],
    max_chars: int = 8000,
    fmt: str = "markdown",
    query: str = "",
    concurrency: int = 6,
) -> dict[str, Any]:
    """
    Fetch multiple URLs concurrently.

    Args:
        urls: List of URLs to fetch (max 12)
        max_chars: Maximum characters per URL
        fmt: Output format (markdown, text, html)
        query: Optional query for passage-focused extraction
        concurrency: Maximum concurrent fetches

    Returns:
        List of fetch results
    """
    client = get_client()
    urls = urls[:12]  # Hard limit
    results = await multi_fetch(
        urls, max_chars=max_chars, fmt=fmt, query=query, concurrency=concurrency
    )
    return {"results": [r.as_dict() for r in results]}


@mcp.tool()
async def list_engines_tool(verbose: bool = False) -> dict[str, Any]:
    """
    List all available search engines and groups.

    Args:
        verbose: Include configuration details

    Returns:
        Engine list with groups and disabled engines
    """
    import json
    return json.loads(list_engines(verbose))


@mcp.tool()
async def check_engines_tool(
    query: str = "python tutorial",
    timeout: float = 15.0,
) -> dict[str, Any]:
    """
    Health check all engines with timings.

    Args:
        query: Test query
        timeout: Per-engine timeout

    Returns:
        Health report for each engine
    """
    client = get_client()
    return json.loads(await check_engines(query, timeout, client))


@mcp.tool()
async def suggest(query: str) -> dict[str, Any]:
    """
    Get query autocomplete suggestions.

    Args:
        query: Partial query

    Returns:
        Suggested completions
    """
    # Use Brave's suggestion API
    client = get_client()
    try:
        url = f"https://api.search.brave.com/res/v1/suggest?q={query}"
        resp = await client.get(url)
        if resp.status_code == 200:
            data = resp.json()
            return {"suggestions": data.get("suggestions", [])}
    except Exception:
        pass
    return {"suggestions": []}


@mcp.tool()
async def expand_query_tool(query: str) -> dict[str, Any]:
    """
    Show routing and generate query variants.

    Args:
        query: Base query

    Returns:
        Engine routing and query variants
    """
    import json
    return json.loads(expand_query(query))


@mcp.tool()
async def server_info_tool() -> dict[str, Any]:
    """
    Get server version, cache stats, and limits.

    Returns:
        Server metadata
    """
    import json
    cache = get_cache()
    info = json.loads(server_info())
    info["cache_stats"] = cache.stats()
    info["limits"] = {
        "max_results": CONFIG.max_results,
        "max_download_mb": CONFIG.max_download / 1024 / 1024,
        "timeout": CONFIG.timeout,
        "concurrency": CONFIG.concurrency,
    }
    return info


def run(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the MCP server."""
    if transport == "stdio":
        mcp.run()
    elif transport in ("http", "sse"):
        import uvicorn
        from mcp.server.sse import SseServerTransport
        from starlette.applications import Starlette
        from starlette.routing import Route, Mount

        if transport == "http":
            # Streamable HTTP
            from mcp.server.streamable_http import create_streamable_http_server
            app = create_streamable_http_server(mcp._mcp_server)
        else:
            # SSE
            sse = SseServerTransport("/messages/")
            async def handle_sse(request):
                async with sse.connect_sse(request.scope, request.receive, request._send) as streams:
                    await mcp._mcp_server.run(streams[0], streams[1], mcp._mcp_server.create_initialization_options())
            app = Starlette(routes=[
                Route("/sse", handle_sse),
                Mount("/messages/", app=sse.handle_post_message),
            ])

        uvicorn.run(app, host=host, port=port, log_level="warning")
    else:
        raise ValueError(f"Unknown transport: {transport}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", default="stdio", choices=["stdio", "http", "sse"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    run(args.transport, args.host, args.port)
