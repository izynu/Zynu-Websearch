"""URL utilities: normalization, deduplication, redirect handling."""

from __future__ import annotations

import re
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

# Tracking parameters to strip for deduplication
TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "utm_reader", "utm_place", "gclid", "fbclid", "msclkid",
    "ref", "ref_src", "ref_url", "source", "medium", "campaign",
    "mc_cid", "mc_eid", "_hsenc", "_hsmi", "feature", "channel",
    "wt_mc_id", "cmpid", "emc", "trk", "ved", "usg", "opi", "cshid",
    "ackid", "awc", "dclid", "gbraid", "wbraid", "yclid",
    "refid", "share_id", "shared_from", "src", "s", "origin",
})


def normalize_url(url: str) -> str:
    """Normalize URL for deduplication: strip tracking params, lowercase host."""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url

    # Lowercase host
    netloc = parsed.netloc.lower()

    # Strip tracking query parameters
    query_params = parse_qs(parsed.query, keep_blank_values=True)
    filtered = {
        k: v for k, v in query_params.items()
        if k.lower() not in TRACKING_PARAMS
    }

    # Rebuild query string
    new_query = urlencode(filtered, doseq=True) if filtered else ""

    # Reconstruct URL without fragment
    return urlunparse((
        parsed.scheme.lower(),
        netloc,
        parsed.path.rstrip("/") or "/",
        parsed.params,
        new_query,
        "",  # fragment
    ))


def dedupe_urls(urls: list[str]) -> list[str]:
    """Deduplicate URLs preserving order of first occurrence."""
    seen = set()
    result = []
    for url in urls:
        norm = normalize_url(url)
        if norm not in seen:
            seen.add(norm)
            result.append(url)
    return result


# Redirect wrapper patterns to decode
REDIRECT_PATTERNS = [
    # Bing redirect wrapper
    (re.compile(r"^https?://(?:www\.)?bing\.com/ck/a\?!.*[&?]u=([^&]+)"), 1),
    # DuckDuckGo redirect wrapper
    (re.compile(r"^https?://(?:duckduckgo|duckduckgo\.com)/y\.js\?.*[&?]uddg=([^&]+)"), 1),
    # Yahoo redirect wrapper
    (re.compile(r"^https?://r\.search\.yahoo\.com/_ylt=.*[&?]RU=([^&]+)"), 1),
    (re.compile(r"^https?://r\.search\.yahoo\.com/_ylu=.*[&?]RU=([^&]+)"), 1),
    # Google News wrapper
    (re.compile(r"^https?://news\.google\.com/rss/articles/.*[&?]url=([^&]+)"), 1),
    (re.compile(r"^https?://news\.google\.com/read/.*[&?]url=([^&]+)"), 1),
]


def decode_redirect(url: str) -> str:
    """Decode known redirect wrappers to final destination."""
    for pattern, group in REDIRECT_PATTERNS:
        match = pattern.match(url)
        if match:
            try:
                from urllib.parse import unquote
                return unquote(match.group(group))
            except Exception:
                pass
    return url


def is_valid_http_url(url: str) -> bool:
    """Check if URL is a valid HTTP/HTTPS URL."""
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def strip_fragment(url: str) -> str:
    """Remove URL fragment."""
    parsed = urlparse(url)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path,
                       parsed.params, parsed.query, ""))
