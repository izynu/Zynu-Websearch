"""Page fetching with content extraction."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Literal

import httpx

from .config import CONFIG
from .net import HttpClient
from .safety import validate_url, validate_redirect_chain, SafetyError
from .extract import (
    clean_html,
    extract_main_content,
    html_to_markdown,
    html_to_text,
    extract_title,
    extract_metadata,
)
from .passages import extract_passages, merge_passages
from .types import FetchResponse
from .urls import decode_redirect


Format = Literal["markdown", "text", "html"]


async def fetch(
    url: str,
    max_chars: int = 20000,
    fmt: Format = "markdown",
    query: str = "",
    client: HttpClient | None = None,
) -> FetchResponse:
    """
    Fetch a URL and extract content.

    Args:
        url: URL to fetch
        max_chars: Maximum characters to return
        fmt: Output format (markdown, text, html)
        query: Optional query for passage-focused extraction
        client: Optional HttpClient instance (creates one if not provided)
    """
    owns_client = client is None
    if owns_client:
        async with HttpClient(
            timeout=CONFIG.fetch_timeout,
            retries=CONFIG.retries,
            proxy=CONFIG.proxy,
        ) as client:
            return await _fetch_impl(url, max_chars, fmt, query, client)
    else:
        return await _fetch_impl(url, max_chars, fmt, query, client)


async def _fetch_impl(
    url: str,
    max_chars: int,
    fmt: Format,
    query: str,
    client: HttpClient,
) -> FetchResponse:
    # Initial validation
    hostname, safe_url = validate_url(url)

    # Follow redirects with validation
    final_url = await validate_redirect_chain(client, safe_url)

    # Decode known redirect wrappers
    final_url = decode_redirect(final_url)

    # Fetch with size limit
    max_bytes = min(CONFIG.max_download, max_chars * 4)  # Rough estimate
    resp = await client.get(final_url, max_bytes=max_bytes)
    resp.raise_for_status()

    content_type = resp.headers.get("content-type", "").lower()
    raw_content = resp.content

    # Handle PDF
    if "pdf" in content_type or final_url.lower().endswith(".pdf"):
        return await _fetch_pdf(raw_content, final_url, max_chars, fmt, query)

    # Handle HTML
    html = raw_content.decode("utf-8", errors="replace")

    # Clean and extract
    soup = clean_html(html, base_url=final_url)
    main_content = extract_main_content(soup)
    title = extract_title(main_content)
    metadata = extract_metadata(main_content)

    if fmt == "html":
        content = str(main_content)
        total_chars = len(content)
        truncated = total_chars > max_chars
        if truncated:
            content = content[:max_chars]

        return FetchResponse(
            url=final_url,
            content=content,
            format="html",
            title=title,
            total_chars=total_chars,
            truncated=truncated,
            meta=metadata,
        )

    # Convert to markdown or text
    if fmt == "markdown":
        full_text = html_to_markdown(main_content)
    else:
        full_text = html_to_text(main_content)

    total_chars = len(full_text)

    # Query-focused passage extraction
    passages = []
    passage_matched = False
    truncated = False

    if query:
        passage_list, passage_matched = extract_passages(
            full_text, query, max_chars=max_chars
        )
        passages = [p.text for p in passage_list]
        content = merge_passages(passage_list)
        truncated = len(content) < total_chars
    else:
        # Return full text (truncated if needed)
        if total_chars > max_chars:
            content = full_text[:max_chars] + "..."
            truncated = True
        else:
            content = full_text

    return FetchResponse(
        url=final_url,
        content=content,
        format=fmt,
        title=title,
        passages=tuple(passages),
        passage_matched=passage_matched,
        total_chars=total_chars,
        truncated=truncated,
        meta=metadata,
    )


async def _fetch_pdf(
    content: bytes,
    url: str,
    max_chars: int,
    fmt: Format,
    query: str,
) -> FetchResponse:
    """Extract text from PDF."""
    try:
        import pypdf
        import io

        reader = pypdf.PdfReader(io.BytesIO(content))
        pages_text = []

        for page in reader.pages[:50]:  # Limit pages
            text = page.extract_text()
            if text:
                pages_text.append(text)

        full_text = "\n\n".join(pages_text)
        total_chars = len(full_text)

        # Apply passage extraction if query provided
        passages = []
        passage_matched = False
        truncated = False

        if query:
            passage_list, passage_matched = extract_passages(
                full_text, query, max_chars=max_chars
            )
            passages = [p.text for p in passage_list]
            content = merge_passages(passage_list)
            truncated = len(content) < total_chars
        else:
            if total_chars > max_chars:
                content = full_text[:max_chars] + "..."
                truncated = True
            else:
                content = full_text

        return FetchResponse(
            url=url,
            content=content,
            format=fmt,
            title="",
            passages=tuple(passages),
            passage_matched=passage_matched,
            total_chars=total_chars,
            truncated=truncated,
            meta={"pdf_pages": len(reader.pages)},
        )
    except ImportError:
        return FetchResponse(
            url=url,
            content="[PDF content - install pypdf to extract text]",
            format=fmt,
            title="",
            total_chars=0,
            truncated=True,
            meta={"error": "pypdf_not_installed"},
        )
    except Exception as e:
        return FetchResponse(
            url=url,
            content=f"[PDF extraction failed: {e}]",
            format=fmt,
            title="",
            total_chars=0,
            truncated=True,
            meta={"error": str(e)},
        )


async def multi_fetch(
    urls: list[str],
    max_chars: int = 8000,
    fmt: Format = "markdown",
    query: str = "",
    concurrency: int = 6,
) -> list[FetchResponse]:
    """Fetch multiple URLs concurrently."""
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch_one(url: str) -> FetchResponse:
        async with semaphore:
            try:
                return await fetch(url, max_chars, fmt, query)
            except Exception as e:
                return FetchResponse(
                    url=url,
                    content=f"[Fetch failed: {e}]",
                    format=fmt,
                    total_chars=0,
                    truncated=True,
                    meta={"error": str(e)},
                )

    tasks = [fetch_one(url) for url in urls]
    return await asyncio.gather(*tasks)
