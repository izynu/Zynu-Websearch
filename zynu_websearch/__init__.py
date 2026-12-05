"""Zynu-Websearch: Universal keyless web-search and page-fetch MCP server."""

__version__ = "1.0.0"
__author__ = "Zynu"
__license__ = "MIT"

from .server import run
from .types import SearchResponse, FetchResponse, EngineInfo

__all__ = [
    "run",
    "SearchResponse",
    "FetchResponse",
    "EngineInfo",
    "__version__",
]
