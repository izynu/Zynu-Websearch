"""Content extraction: HTML to markdown/text conversion."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, NavigableString


def clean_html(html: str, base_url: str = "") -> BeautifulSoup:
    """Parse and clean HTML for content extraction."""
    soup = BeautifulSoup(html, "lxml")

    # Remove unwanted elements
    for tag in soup(["script", "style", "noscript", "iframe", "svg", "canvas",
                      "header", "footer", "nav", "aside", "form", "button",
                      "input", "select", "textarea", "meta", "link"]):
        tag.decompose()

    # Remove comments
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    # Remove hidden elements
    for tag in soup.find_all(style=re.compile(r"display:\s*none|visibility:\s*hidden")):
        tag.decompose()

    # Make links absolute
    if base_url:
        for a in soup.find_all("a", href=True):
            a["href"] = urljoin(base_url, a["href"])
        for img in soup.find_all("img", src=True):
            img["src"] = urljoin(base_url, img["src"])

    return soup


def extract_main_content(soup: BeautifulSoup) -> BeautifulSoup:
    """Extract main content area from page."""
    # Try common content selectors
    selectors = [
        "main", "article", "#content", "#main", ".content", ".main",
        ".post", ".article", ".entry", "[role='main']",
        ".container > .row > .col",  # Bootstrap
    ]

    for selector in selectors:
        elements = soup.select(selector)
        if elements:
            # Return the largest element by text length
            return max(elements, key=lambda e: len(e.get_text()))

    # Fallback: body
    return soup.body or soup


def html_to_markdown(soup: BeautifulSoup) -> str:
    """Convert cleaned HTML to markdown."""
    # Handle headers
    for i in range(1, 7):
        for tag in soup.find_all(f"h{i}"):
            tag.replace_with(f"\n{'#' * i} {tag.get_text(strip=True)}\n")

    # Handle paragraphs
    for tag in soup.find_all("p"):
        text = tag.get_text(strip=True)
        if text:
            tag.replace_with(f"\n{text}\n")

    # Handle lists
    for tag in soup.find_all("li"):
        text = tag.get_text(strip=True)
        if text:
            tag.replace_with(f"\n- {text}")

    # Handle links
    for tag in soup.find_all("a", href=True):
        text = tag.get_text(strip=True)
        href = tag["href"]
        if text and href:
            tag.replace_with(f"[{text}]({href})")
        elif text:
            tag.replace_with(text)

    # Handle images
    for tag in soup.find_all("img"):
        alt = tag.get("alt", "")
        src = tag.get("src", "")
        if src:
            tag.replace_with(f"![{alt}]({src})")

    # Handle code blocks
    for tag in soup.find_all("pre"):
        code = tag.find("code")
        if code:
            lang = code.get("class", [""])[0].replace("language-", "")
            text = code.get_text()
            tag.replace_with(f"\n```{lang}\n{text}\n```\n")
        else:
            text = tag.get_text()
            tag.replace_with(f"\n```\n{text}\n```\n")

    for tag in soup.find_all("code"):
        if tag.parent.name != "pre":
            text = tag.get_text()
            tag.replace_with(f"`{text}`")

    # Handle blockquotes
    for tag in soup.find_all("blockquote"):
        text = tag.get_text(strip=True)
        tag.replace_with(f"\n> {text}\n")

    # Handle horizontal rules
    for tag in soup.find_all("hr"):
        tag.replace_with("\n---\n")

    # Handle tables (simplified)
    for tag in soup.find_all("table"):
        rows = []
        for tr in tag.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            tag.replace_with("\n" + "\n".join(rows) + "\n")

    # Get remaining text
    text = soup.get_text(separator="\n")

    # Normalize whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = text.strip()

    return text


def html_to_text(soup: BeautifulSoup) -> str:
    """Convert cleaned HTML to plain text."""
    # Remove formatting elements but keep structure
    for tag in soup.find_all(["b", "strong", "i", "em", "u", "mark", "small",
                               "sub", "sup", "code", "kbd", "samp", "var"]):
        tag.unwrap()

    # Links: keep text only
    for tag in soup.find_all("a"):
        tag.unwrap()

    # Images: keep alt text
    for tag in soup.find_all("img"):
        alt = tag.get("alt", "")
        tag.replace_with(f"[{alt}]" if alt else "[image]")

    text = soup.get_text(separator="\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def extract_title(soup: BeautifulSoup) -> str:
    """Extract page title."""
    # Try meta tags first
    for selector in [
        'meta[property="og:title"]',
        'meta[name="twitter:title"]',
        'meta[name="title"]',
        "title",
        "h1",
    ]:
        elem = soup.select_one(selector)
        if elem:
            if elem.name == "meta":
                return elem.get("content", "").strip()
            return elem.get_text(strip=True)
    return ""


def extract_metadata(soup: BeautifulSoup) -> dict[str, Any]:
    """Extract metadata from page."""
    meta = {}

    # Open Graph
    for tag in soup.find_all("meta", property=re.compile(r"^og:")):
        key = tag["property"][3:]
        meta[f"og_{key}"] = tag.get("content", "")

    # Twitter cards
    for tag in soup.find_all("meta", attrs={"name": re.compile(r"^twitter:")}):
        key = tag["name"][8:]
        meta[f"twitter_{key}"] = tag.get("content", "")

    # Standard meta
    for tag in soup.find_all("meta", attrs={"name": True}):
        name = tag["name"]
        if name not in ("viewport", "generator", "robots"):
            meta[name] = tag.get("content", "")

    # JSON-LD
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            import json
            data = json.loads(script.string)
            meta["json_ld"] = data
        except Exception:
            pass

    return meta
