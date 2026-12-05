"""HTML-based search engines (scraping SERPs)."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from bs4 import BeautifulSoup

from ..types import SearchResponse
from ..net import HttpClient
from .base import SearchEngine, EngineConfig, EngineKind, EngineGroup


class DuckDuckGoEngine(SearchEngine):
    """DuckDuckGo HTML scraper (lite.duckduckgo.com)."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="duckduckgo",
            kind=EngineKind.HTML,
            groups=(EngineGroup.WEB, EngineGroup.INDIE, EngineGroup.FAST),
            base_url="https://lite.duckduckgo.com/lite/",
            note="HTML lite version, no JS required",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url, headers={"Accept": "text/html"})
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        # Lite DDG uses table rows
        for link in soup.select("table tr td:nth-of-type(2) a"):
            title = link.get_text(strip=True)
            href = link.get("href", "")
            if not href or not title:
                continue

            # Decode DDG redirect
            if href.startswith("/y.js?"):
                match = re.search(r"uddg=([^&]+)", href)
                if match:
                    href = urllib.parse.unquote(match.group(1))

            # Find snippet in next cell
            snippet = ""
            parent_tr = link.find_parent("tr")
            if parent_tr:
                snippet_td = parent_tr.select_one("td:nth-of-type(3)")
                if snippet_td:
                    snippet = snippet_td.get_text(strip=True)

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class BingEngine(SearchEngine):
    """Bing HTML scraper."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="bing",
            kind=EngineKind.HTML,
            groups=(EngineGroup.WEB, EngineGroup.FAST),
            base_url="https://www.bing.com/search",
            note="Standard Bing web search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "count": min(limit, 50)}
        # Don't send market params - they break results from datacenter IPs
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        for item in soup.select(".b_algo"):
            link = item.select_one("h2 a")
            if not link:
                continue

            title = link.get_text(strip=True)
            href = link.get("href", "")

            # Decode Bing redirect wrapper
            if href.startswith("/ck/a?"):
                match = re.search(r"[&?]u=([^&]+)", href)
                if match:
                    href = urllib.parse.unquote(match.group(1))

            snippet_elem = item.select_one(".b_caption p, .b_snippet")
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class YahooEngine(SearchEngine):
    """Yahoo HTML scraper (Bing-powered)."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="yahoo",
            kind=EngineKind.HTML,
            groups=(EngineGroup.WEB,),
            base_url="https://search.yahoo.com/search",
            note="Yahoo search (Bing backend)",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"p": query, "n": min(limit, 50)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        for item in soup.select("#web .algo, .Sr .algo"):
            link = item.select_one("h3 a, h2 a, .title a")
            if not link:
                continue

            title = link.get_text(strip=True)
            href = link.get("href", "")

            # Decode Yahoo redirect
            if "r.search.yahoo.com" in href:
                match = re.search(r"[&?]RU=([^&]+)", href)
                if match:
                    href = urllib.parse.unquote(match.group(1))

            snippet_elem = item.select_one(".compText, .abstract, p")
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class BraveEngine(SearchEngine):
    """Brave Search HTML scraper."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="brave",
            kind=EngineKind.HTML,
            groups=(EngineGroup.WEB, EngineGroup.FAST),
            base_url="https://search.brave.com/search",
            note="Brave Search - independent index",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "count": min(limit, 20)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        for item in soup.select(".snippet, .result, [data-testid='result']"):
            link = item.select_one("a.result-header, h3 a, .title a")
            if not link:
                continue

            title = link.get_text(strip=True)
            href = link.get("href", "")

            snippet_elem = item.select_one(".snippet-description, .description, p")
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class WibyEngine(SearchEngine):
    """Wiby.me - searches independent/small websites."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="wiby",
            kind=EngineKind.HTML,
            groups=(EngineGroup.INDIE, EngineGroup.WEB),
            base_url="https://wiby.me/search",
            note="Independent web search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"query": query}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        for item in soup.select(".result, .search-result"):
            link = item.select_one("a")
            if not link:
                continue

            title = link.get_text(strip=True)
            href = link.get("href", "")

            snippet_elem = item.select_one(".snippet, .description")
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class MarginaliaEngine(SearchEngine):
    """Marginalia.nu - small web search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="marginalia",
            kind=EngineKind.HTML,
            groups=(EngineGroup.INDIE, EngineGroup.WEB),
            base_url="https://search.marginalia.nu/search",
            note="Small web search engine",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results = []

        for item in soup.select(".result, .search-result"):
            link = item.select_one("a")
            if not link:
                continue

            title = link.get_text(strip=True)
            href = link.get("href", "")

            snippet_elem = item.select_one(".snippet, .description")
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

            results.append({
                "title": title,
                "url": href,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))
