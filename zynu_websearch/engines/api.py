"""API-based search engines (JSON/XML APIs)."""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from ..types import SearchResponse
from ..net import HttpClient
from .base import SearchEngine, EngineConfig, EngineKind, EngineGroup


class WikipediaEngine(SearchEngine):
    """Wikipedia API search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="wikipedia",
            kind=EngineKind.API,
            groups=(EngineGroup.REFERENCE, EngineGroup.WEB, EngineGroup.FAST),
            base_url="https://en.wikipedia.org/w/api.php",
            note="Wikipedia search API",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": min(limit, 50),
            "format": "json",
            "srprop": "snippet",
        }
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("query", {}).get("search", []):
            title = item.get("title", "")
            pageid = item.get("pageid", "")
            snippet = item.get("snippet", "").replace("<span class=\"searchmatch\">", "").replace("</span>", "")
            url = f"https://en.wikipedia.org/?curid={pageid}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class WikiNewsEngine(SearchEngine):
    """Wikinews API search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="wikinews",
            kind=EngineKind.API,
            groups=(EngineGroup.NEWS, EngineGroup.REFERENCE),
            base_url="https://en.wikinews.org/w/api.php",
            note="Wikinews search API",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": min(limit, 50),
            "format": "json",
            "srprop": "snippet",
        }
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("query", {}).get("search", []):
            title = item.get("title", "")
            pageid = item.get("pageid", "")
            snippet = item.get("snippet", "").replace("<span class=\"searchmatch\">", "").replace("</span>", "")
            url = f"https://en.wikinews.org/?curid={pageid}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class WikiDataEngine(SearchEngine):
    """Wikidata API search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="wikidata",
            kind=EngineKind.API,
            groups=(EngineGroup.REFERENCE,),
            base_url="https://www.wikidata.org/w/api.php",
            note="Wikidata entity search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {
            "action": "wbsearchentities",
            "search": query,
            "language": "en",
            "limit": min(limit, 50),
            "format": "json",
        }
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("search", []):
            title = item.get("label", "")
            description = item.get("description", "")
            entity_id = item.get("id", "")
            url = f"https://www.wikidata.org/wiki/{entity_id}"
            snippet = description or "No description available"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class MwmblEngine(SearchEngine):
    """Mwmbl search API."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="mwmbl",
            kind=EngineKind.API,
            groups=(EngineGroup.WEB, EngineGroup.INDIE),
            base_url="https://api.mwmbl.org/search",
            note="Mwmbl open search API",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "limit": min(limit, 20)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("results", []):
            title = item.get("title", "")
            url = item.get("url", "")
            snippet = item.get("snippet", "")

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class GitHubEngine(SearchEngine):
    """GitHub code search API."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="github",
            kind=EngineKind.API,
            groups=(EngineGroup.CODE, EngineGroup.WEB),
            base_url="https://api.github.com/search/code",
            note="GitHub code search (rate limited)",
            rate_limit=0.1,  # Very strict rate limit
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "per_page": min(limit, 30)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url, headers={"Accept": "application/vnd.github.v3+json"})
        if resp.status_code == 403:
            # Rate limited
            return SearchResponse(
                query=query,
                results=(),
                engines_used=(self.name,),
                meta={"error": "rate_limited"},
            )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("items", []):
            title = item.get("name", "")
            url = item.get("html_url", "")
            repo = item.get("repository", {}).get("full_name", "")
            snippet = f"Repository: {repo}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class GitLabEngine(SearchEngine):
    """GitLab code search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="gitlab",
            kind=EngineKind.API,
            groups=(EngineGroup.CODE,),
            base_url="https://gitlab.com/api/v4/search",
            note="GitLab global search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"search": query, "scope": "blobs", "per_page": min(limit, 20)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data:
            title = item.get("filename", "")
            url = item.get("ref", "")
            project = item.get("project", {}).get("path_with_namespace", "")
            snippet = f"Project: {project}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class StackExchangeEngine(SearchEngine):
    """Stack Exchange API search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="stackexchange",
            kind=EngineKind.API,
            groups=(EngineGroup.CODE, EngineGroup.REFERENCE),
            base_url="https://api.stackexchange.com/2.3/search/advanced",
            note="Stack Overflow / Stack Exchange search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {
            "order": "desc",
            "sort": "relevance",
            "q": query,
            "site": "stackoverflow",
            "pagesize": min(limit, 30),
            "filter": "withbody",
        }
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("items", []):
            title = item.get("title", "")
            url = item.get("link", "")
            snippet = item.get("excerpt", "").replace("<span class=\"highlight\">", "").replace("</span>", "")

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class NpmEngine(SearchEngine):
    """npm package search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="npm",
            kind=EngineKind.API,
            groups=(EngineGroup.CODE,),
            base_url="https://registry.npmjs.org/-/v1/search",
            note="npm package registry search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"text": query, "size": min(limit, 50)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("objects", []):
            pkg = item.get("package", {})
            title = pkg.get("name", "")
            url = f"https://www.npmjs.com/package/{title}"
            snippet = pkg.get("description", "") or pkg.get("description", "No description")

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class CratesEngine(SearchEngine):
    """crates.io Rust crate search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="crates",
            kind=EngineKind.API,
            groups=(EngineGroup.CODE,),
            base_url="https://crates.io/api/v1/crates",
            note="Rust crate registry search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "per_page": min(limit, 50)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("crates", []):
            title = item.get("name", "")
            url = f"https://crates.io/crates/{title}"
            snippet = item.get("description", "") or "No description"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))
