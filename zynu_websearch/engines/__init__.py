"""Search engine registry for Zynu-Websearch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .api import (
    CratesEngine,
    GitHubEngine,
    GitLabEngine,
    MwmblEngine,
    NpmEngine,
    StackExchangeEngine,
    WikiDataEngine,
    WikiNewsEngine,
    WikipediaEngine,
)
from .base import EngineConfig, EngineGroup, EngineKind, SearchEngine
from .html import (
    BraveEngine,
    DuckDuckGoEngine,
    MarginaliaEngine,
    WibyEngine,
    YahooEngine,
    BingEngine,
)
from .news import (
    BingNewsEngine,
    GNewsEngine,
    HNEngine,
    LemmyEngine,
)
from ..net import HttpClient


@dataclass(frozen=True)
class EngineSpec:
    """Specification for an engine including factory."""
    cls: type[SearchEngine]
    config: EngineConfig


# Engine registry - order matters for default selection
ENGINE_SPECS: list[EngineSpec] = [
    # Web (HTML) - primary engines
    EngineSpec(BraveEngine, EngineConfig(
        name="brave", kind=EngineKind.HTML,
        groups=(EngineGroup.WEB, EngineGroup.FAST), enabled=True,
        note="Brave Search - independent index",
    )),
    EngineSpec(BingEngine, EngineConfig(
        name="bing", kind=EngineKind.HTML,
        groups=(EngineGroup.WEB, EngineGroup.FAST), enabled=True,
        note="Bing web search",
    )),
    EngineSpec(YahooEngine, EngineConfig(
        name="yahoo", kind=EngineKind.HTML,
        groups=(EngineGroup.WEB,), enabled=True,
        note="Yahoo search (Bing backend)",
    )),
    EngineSpec(DuckDuckGoEngine, EngineConfig(
        name="duckduckgo", kind=EngineKind.HTML,
        groups=(EngineGroup.WEB, EngineGroup.INDIE, EngineGroup.FAST), enabled=True,
        note="DuckDuckGo lite (no JS)",
    )),
    EngineSpec(WibyEngine, EngineConfig(
        name="wiby", kind=EngineKind.HTML,
        groups=(EngineGroup.INDIE, EngineGroup.WEB), enabled=True,
        note="Independent web search",
    )),
    EngineSpec(MarginaliaEngine, EngineConfig(
        name="marginalia", kind=EngineKind.HTML,
        groups=(EngineGroup.INDIE, EngineGroup.WEB), enabled=True,
        note="Small web search engine",
    )),

    # Web (API)
    EngineSpec(WikipediaEngine, EngineConfig(
        name="wikipedia", kind=EngineKind.API,
        groups=(EngineGroup.REFERENCE, EngineGroup.WEB, EngineGroup.FAST), enabled=True,
        note="Wikipedia search API",
    )),
    EngineSpec(WikiNewsEngine, EngineConfig(
        name="wikinews", kind=EngineKind.API,
        groups=(EngineGroup.NEWS, EngineGroup.REFERENCE), enabled=True,
        note="Wikinews search API",
    )),
    EngineSpec(WikiDataEngine, EngineConfig(
        name="wikidata", kind=EngineKind.API,
        groups=(EngineGroup.REFERENCE,), enabled=True,
        note="Wikidata entity search",
    )),
    EngineSpec(MwmblEngine, EngineConfig(
        name="mwmbl", kind=EngineKind.API,
        groups=(EngineGroup.WEB, EngineGroup.INDIE), enabled=True,
        note="Mwmbl open search API",
    )),

    # News (RSS)
    EngineSpec(BingNewsEngine, EngineConfig(
        name="bingnews", kind=EngineKind.RSS,
        groups=(EngineGroup.NEWS, EngineGroup.FAST), enabled=True,
        note="Bing News via RSS",
    )),
    EngineSpec(GNewsEngine, EngineConfig(
        name="gnews", kind=EngineKind.RSS,
        groups=(EngineGroup.NEWS, EngineGroup.FAST), enabled=True,
        note="Google News RSS",
    )),

    # Code
    EngineSpec(GitHubEngine, EngineConfig(
        name="github", kind=EngineKind.API,
        groups=(EngineGroup.CODE, EngineGroup.WEB), enabled=True,
        note="GitHub code search (rate limited)",
        rate_limit=0.1,
    )),
    EngineSpec(GitLabEngine, EngineConfig(
        name="gitlab", kind=EngineKind.API,
        groups=(EngineGroup.CODE,), enabled=True,
        note="GitLab global search",
    )),
    EngineSpec(StackExchangeEngine, EngineConfig(
        name="stackexchange", kind=EngineKind.API,
        groups=(EngineGroup.CODE, EngineGroup.REFERENCE), enabled=True,
        note="Stack Overflow / Stack Exchange search",
    )),
    EngineSpec(NpmEngine, EngineConfig(
        name="npm", kind=EngineKind.API,
        groups=(EngineGroup.CODE,), enabled=True,
        note="npm package registry search",
    )),
    EngineSpec(CratesEngine, EngineConfig(
        name="crates", kind=EngineKind.API,
        groups=(EngineGroup.CODE,), enabled=True,
        note="Rust crate registry search",
    )),

    # Academic
    EngineSpec(WikipediaEngine, EngineConfig(
        name="arxiv", kind=EngineKind.API,
        groups=(EngineGroup.ACADEMIC, EngineGroup.REFERENCE), enabled=False,
        note="arXiv preprint search - not yet implemented",
    )),
    # Placeholder for academic engines - would need separate implementation

    # Social
    EngineSpec(HNEngine, EngineConfig(
        name="hn", kind=EngineKind.API,
        groups=(EngineGroup.NEWS, EngineGroup.SOCIAL, EngineGroup.FAST), enabled=True,
        note="Hacker News via Algolia",
    )),
    EngineSpec(LemmyEngine, EngineConfig(
        name="lemmy", kind=EngineKind.API,
        groups=(EngineGroup.SOCIAL,), enabled=True,
        note="Lemmy federated search",
    )),

    # Media/Archives
    # Placeholders - would need implementation
]


# Disabled/blocked engines with reasons
BLOCKED: dict[str, str] = {
    "google": "Blocks datacenter IPs with CAPTCHA",
    "google-scholar": "Blocks datacenter IPs, requires credentials",
    "mojeek": "Blocks datacenter IPs",
    "startpage": "Blocks datacenter IPs",
    "ecosia": "Blocks datacenter IPs",
    "searx": "Instance-dependent, often blocks datacenter",
    "yandex": "Blocks datacenter IPs, Russia-only results",
    "baidu": "China-only, blocks datacenter IPs",
    "reddit": "Requires authentication, blocks scrapers",
    "lobsters": "Requires authentication",
    "dblp": "Blocks datacenter IPs",
    "bluesky": "Requires authentication",
    "semanticscholar": "Rate limits datacenter IPs heavily",
    "googlebooks": "Requires API key",
    "openalex": "Rate limits without key",
    "pubmed": "Requires API key for bulk",
    "crossref": "Requires polite pool registration",
    "openlibrary": "Rate limits without key",
    "openverse": "Rate limits without key",
    "commons": "Rate limits without key",
    "archive": "Rate limits without key",
}


# Build engine order list
ENGINE_ORDER = [spec.config.name for spec in ENGINE_SPECS]

# Build groups
GROUPS = [g.value for g in EngineGroup]


async def create_engines(client: HttpClient) -> dict[str, SearchEngine]:
    """Create all enabled engine instances."""
    engines = {}
    for spec in ENGINE_SPECS:
        if spec.config.enabled:
            try:
                engines[spec.config.name] = spec.cls(client)
            except Exception:
                pass  # Engine failed to initialize
    return engines


def get_engine_info(name: str) -> dict[str, Any] | None:
    """Get engine info by name."""
    for spec in ENGINE_SPECS:
        if spec.config.name == name:
            return {
                "name": spec.config.name,
                "kind": spec.config.kind.value,
                "groups": [g.value for g in spec.config.groups],
                "enabled": spec.config.enabled,
                "note": spec.config.note,
                "blocked_reason": spec.config.blocked_reason,
            }
    # Check blocked
    if name in BLOCKED:
        return {
            "name": name,
            "kind": "unknown",
            "groups": [],
            "enabled": False,
            "note": "",
            "blocked_reason": BLOCKED[name],
        }
    return None
