"""Network layer: HTTP client with retries, rate limiting, and caching."""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from .config import CONFIG
from .safety import validate_url, validate_redirect_chain, SafetyError


@dataclass
class RateLimiter:
    """Token bucket rate limiter per host."""

    rates: dict[str, float] = field(default_factory=dict)
    buckets: dict[str, tuple[float, float]] = field(default_factory=dict)  # host -> (tokens, last_update)

    def __post_init__(self):
        self.rates = dict(CONFIG.rate_limits)

    def _refill(self, host: str) -> float:
        now = time.monotonic()
        tokens, last = self.buckets.get(host, (self.rates.get(host, float('inf')), now))
        rate = self.rates.get(host, float('inf'))
        if rate == float('inf'):
            return float('inf')
        elapsed = now - last
        tokens = min(rate, tokens + elapsed * rate)
        self.buckets[host] = (tokens, now)
        return tokens

    async def acquire(self, host: str) -> None:
        """Wait until a token is available for this host."""
        rate = self.rates.get(host, float('inf'))
        if rate == float('inf'):
            return

        while True:
            tokens = self._refill(host)
            if tokens >= 1:
                self.buckets[host] = (tokens - 1, time.monotonic())
                return
            await asyncio.sleep(0.1)


@dataclass
class CacheEntry:
    """Cache entry with TTL."""
    data: Any
    expires: float


class Cache:
    """Simple TTL cache."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._store: dict[str, CacheEntry] = {}
        self._lock = asyncio.Lock()

    def _key(self, *parts: Any) -> str:
        content = json.dumps(parts, sort_keys=True, default=str)
        return hashlib.sha256(content.encode()).hexdigest()[:32]

    async def get(self, *parts: Any) -> Any | None:
        if not self.enabled:
            return None
        key = self._key(*parts)
        async with self._lock:
            entry = self._store.get(key)
            if entry and entry.expires > time.time():
                return entry.data
            elif entry:
                del self._store[key]
        return None

    async def set(self, data: Any, ttl: int, *parts: Any) -> None:
        if not self.enabled:
            return
        key = self._key(*parts)
        async with self._lock:
            self._store[key] = CacheEntry(data=data, expires=time.time() + ttl)

    async def clear(self) -> None:
        async with self._lock:
            self._store.clear()

    def stats(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "entries": len(self._store),
        }


class HttpClient:
    """HTTP client with retries, rate limiting, and safety checks."""

    def __init__(
        self,
        timeout: float = 20.0,
        retries: int = 2,
        proxy: Optional[str] = None,
        user_agents: Optional[tuple[str, ...]] = None,
    ):
        self.timeout = httpx.Timeout(timeout)
        self.retries = retries
        self.proxy = proxy
        self.user_agents = user_agents or CONFIG.user_agents
        self.rate_limiter = RateLimiter()
        self._client: Optional[httpx.AsyncClient] = None
        self._client_lock = asyncio.Lock()

    async def _ensure_client(self) -> httpx.AsyncClient:
        """Lazily create the HTTP client."""
        if self._client is None:
            async with self._client_lock:
                if self._client is None:
                    limits = httpx.Limits(max_connections=CONFIG.concurrency, max_keepalive_connections=20)
                    self._client = httpx.AsyncClient(
                        timeout=self.timeout,
                        limits=limits,
                        proxy=self.proxy,
                        follow_redirects=False,
                    )
        return self._client

    async def aclose(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @asynccontextmanager
    async def lifespan(self):
        """Context manager for client lifecycle."""
        try:
            yield self
        finally:
            await self.aclose()

    def _headers(self, extra: Optional[dict[str, str]] = None) -> dict[str, str]:
        headers = {
            "User-Agent": random.choice(self.user_agents),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }
        if extra:
            headers.update(extra)
        return headers

    async def _request_with_retries(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> httpx.Response:
        """Execute request with retry logic."""
        client = await self._ensure_client()
        last_error = None

        for attempt in range(self.retries + 1):
            try:
                await self.rate_limiter.acquire(urlparse(url).hostname or "")
                resp = await client.request(method, url, **kwargs)
                return resp
            except (httpx.TimeoutException, httpx.NetworkError) as e:
                last_error = e
                if attempt < self.retries:
                    await asyncio.sleep(0.5 * (attempt + 1) + random.uniform(0, 0.5))
                continue
            except httpx.HTTPStatusError as e:
                if e.response.status_code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    await asyncio.sleep(0.5 * (attempt + 1) + random.uniform(0, 0.5))
                    continue
                raise

        raise last_error or RuntimeError("Request failed after retries")

    async def get(
        self,
        url: str,
        headers: Optional[dict[str, str]] = None,
        max_bytes: Optional[int] = None,
        validate_redirects: bool = True,
    ) -> httpx.Response:
        """GET request with safety validation and optional redirect following."""
        # Initial validation
        hostname, safe_url = validate_url(url)

        if validate_redirects:
            final_url = await validate_redirect_chain(self, safe_url)
        else:
            final_url = safe_url

        # Stream response to enforce max download size
        resp = await self._request_with_retries(
            "GET",
            final_url,
            headers=self._headers(headers),
        )

        if max_bytes:
            # Read with size limit
            content = b""
            async for chunk in resp.aiter_bytes():
                content += chunk
                if len(content) > max_bytes:
                    resp.close()
                    raise SafetyError(f"Response exceeds max size ({max_bytes} bytes)", url)
            # Return a response-like object with the content
            return httpx.Response(
                resp.status_code,
                content=content,
                headers=resp.headers,
                request=resp.request,
            )

        return resp

    async def get_text(
        self,
        url: str,
        headers: Optional[dict[str, str]] = None,
        max_chars: Optional[int] = None,
    ) -> str:
        """GET request returning text with optional size limit."""
        resp = await self.get(url, headers=headers, max_bytes=max_chars * 2 if max_chars else None)
        resp.raise_for_status()
        text = resp.text
        if max_chars and len(text) > max_chars:
            return text[:max_chars]
        return text

    async def head(self, url: str, headers: Optional[dict[str, str]] = None) -> httpx.Response:
        """HEAD request for redirect validation."""
        client = await self._ensure_client()
        return await client.head(url, headers=self._headers(headers), follow_redirects=False)
