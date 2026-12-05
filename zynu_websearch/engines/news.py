"""RSS/Atom feed based news engines."""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime
from typing import Any
from xml.etree import ElementTree as ET

from ..types import SearchResponse
from ..net import HttpClient
from .base import SearchEngine, EngineConfig, EngineKind, EngineGroup


class BingNewsEngine(SearchEngine):
    """Bing News RSS feed."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="bingnews",
            kind=EngineKind.RSS,
            groups=(EngineGroup.NEWS, EngineGroup.FAST),
            base_url="https://www.bing.com/news/search",
            note="Bing News via RSS",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "format": "rss"}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        results = self._parse_rss(resp.text, query, limit)
        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))

    def _parse_rss(self, xml_text: str, query: str, limit: int) -> list[dict[str, Any]]:
        results = []
        try:
            root = ET.fromstring(xml_text)
            # Bing News RSS uses standard RSS 2.0
            for item in root.findall(".//item")[:limit]:
                title = item.findtext("title", "").strip()
                link = item.findtext("link", "").strip()
                description = item.findtext("description", "").strip()

                # Decode Bing News redirect wrapper
                if "apiclick.aspx" in link:
                    match = re.search(r"[&?]u=([^&]+)", link)
                    if match:
                        import urllib.parse
                        link = urllib.parse.unquote(match.group(1))

                # Clean description
                description = re.sub(r"<[^>]+>", "", description)
                description = re.sub(r"\s+", " ", description).strip()

                if title and link:
                    results.append({
                        "title": title,
                        "url": link,
                        "snippet": description[:300],
                    })
        except Exception:
            pass
        return results


class GNewsEngine(SearchEngine):
    """Google News RSS feed."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="gnews",
            kind=EngineKind.RSS,
            groups=(EngineGroup.NEWS, EngineGroup.FAST),
            base_url="https://news.google.com/rss/search",
            note="Google News RSS",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()

        results = self._parse_rss(resp.text, query, limit)
        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))

    def _parse_rss(self, xml_text: str, query: str, limit: int) -> list[dict[str, Any]]:
        results = []
        try:
            root = ET.fromstring(xml_text)
            for item in root.findall(".//item")[:limit]:
                title = item.findtext("title", "").strip()
                link = item.findtext("link", "").strip()
                description = item.findtext("description", "").strip()
                pub_date = item.findtext("pubDate", "").strip()

                # Google News links are JS wrappers - keep original and add publisher URL
                publisher_url = ""
                # Try to extract from description which often has the real link
                pub_match = re.search(r'url=([^&"\']+)', description)
                if pub_match:
                    publisher_url = urllib.parse.unquote(pub_match.group(1))

                # Clean description
                description = re.sub(r"<[^>]+>", "", description)
                description = re.sub(r"\s+", " ", description).strip()

                meta = {}
                if publisher_url:
                    meta["google_news_url"] = link
                    meta["publisher_url"] = publisher_url
                    link = publisher_url

                if title and link:
                    results.append({
                        "title": title,
                        "url": link,
                        "snippet": description[:300],
                        "meta": meta,
                    })
        except Exception:
            pass
        return results


class HNEngine(SearchEngine):
    """Hacker News Algolia API (not RSS but fits news category)."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="hn",
            kind=EngineKind.API,
            groups=(EngineGroup.NEWS, EngineGroup.SOCIAL, EngineGroup.FAST),
            base_url="https://hn.algolia.com/api/v1/search",
            note="Hacker News search via Algolia",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"query": query, "tags": "story", "hitsPerPage": min(limit, 50)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("hits", []):
            title = item.get("title", "")
            url = item.get("url", "") or f"https://news.ycombinator.com/item?id={item.get('objectID', '')}"
            points = item.get("points", 0)
            author = item.get("author", "")
            snippet = f"{points} points by {author}"

            if item.get("story_text"):
                snippet += f" — {item['story_text'][:200]}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))


class LemmyEngine(SearchEngine):
    """Lemmy (federated Reddit alternative) search."""

    def __init__(self, client: HttpClient):
        config = EngineConfig(
            name="lemmy",
            kind=EngineKind.API,
            groups=(EngineGroup.SOCIAL,),
            base_url="https://lemmy.world/api/v3/search",
            note="Lemmy federated search",
        )
        super().__init__(config, client)

    async def search(self, query: str, limit: int = 10, **kwargs) -> SearchResponse:
        params = {"q": query, "type": "posts", "limit": min(limit, 50)}
        url = f"{self.config.base_url}?{urllib.parse.urlencode(params)}"

        resp = await self.client.get(url)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("posts", []):
            post = item.get("post", {})
            community = item.get("community", {})
            creator = item.get("creator", {})

            title = post.get("name", "")
            post_id = post.get("id", "")
            url = f"https://lemmy.world/post/{post_id}"
            snippet = f"c/{community.get('name', '')} by @{creator.get('name', '')}"
            if post.get("body"):
                snippet += f" — {post['body'][:200]}"

            results.append({
                "title": title,
                "url": url,
                "snippet": snippet,
            })

        hits = self._build_hits(results, query, limit)
        return SearchResponse(query=query, results=hits, engines_used=(self.name,))
