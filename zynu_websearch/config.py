"""Configuration for Zynu-Websearch via environment variables."""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Config:
    """Runtime configuration loaded from environment."""

    # Request timeouts (seconds)
    timeout: float = float(os.getenv("ZYNU_WEBSEARCH_TIMEOUT", "20"))
    fetch_timeout: float = float(os.getenv("ZYNU_WEBSEARCH_FETCH_TIMEOUT", "30"))

    # Retry behavior
    retries: int = int(os.getenv("ZYNU_WEBSEARCH_RETRIES", "2"))

    # Concurrency
    concurrency: int = int(os.getenv("ZYNU_WEBSEARCH_CONCURRENCY", "8"))

    # Caching
    cache_enabled: bool = os.getenv("ZYNU_WEBSEARCH_CACHE", "1") == "1"
    search_ttl: int = int(os.getenv("ZYNU_WEBSEARCH_SEARCH_TTL", "300"))
    fetch_ttl: int = int(os.getenv("ZYNU_WEBSEARCH_FETCH_TTL", "900"))

    # Result limits
    max_results: int = int(os.getenv("ZYNU_WEBSEARCH_MAX_RESULTS", "50"))
    max_download: int = int(os.getenv("ZYNU_WEBSEARCH_MAX_DOWNLOAD", str(5 * 1024 * 1024)))
    max_pdf: int = int(os.getenv("ZYNU_WEBSEARCH_MAX_PDF", str(5 * 1024 * 1024)))

    # Network
    allow_private: bool = os.getenv("ZYNU_WEBSEARCH_ALLOW_PRIVATE", "0") == "1"
    proxy: Optional[str] = os.getenv("ZYNU_WEBSEARCH_PROXY") or None
    relevance_filter: bool = os.getenv("ZYNU_WEBSEARCH_RELEVANCE_FILTER", "1") == "1"

    # User agent rotation
    user_agents: tuple[str, ...] = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) "
        "Gecko/20100101 Firefox/121.0",
    )

    # Redirects
    max_redirects: int = int(os.getenv("ZYNU_WEBSEARCH_MAX_REDIRECTS", "5"))

    # Rate limiting per host (requests per second)
    rate_limits: dict[str, float] = field(default_factory=lambda: {
        "arxiv.org": 0.33,
        "pubmed.ncbi.nlm.nih.gov": 0.33,
        "api.openverse.org": 1.0,
        "commons.wikimedia.org": 1.0,
        "archive.org": 0.5,
    })


CONFIG = Config()
