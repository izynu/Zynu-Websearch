"""SSRF protection and URL safety validation."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

from .config import CONFIG


@dataclass(frozen=True)
class SafetyError(Exception):
    """Raised when a URL fails safety checks."""

    message: str
    url: str


# Private IP ranges that should never be accessed
PRIVATE_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),       # Loopback
    ipaddress.ip_network("10.0.0.0/8"),        # RFC1918
    ipaddress.ip_network("172.16.0.0/12"),     # RFC1918
    ipaddress.ip_network("192.168.0.0/16"),    # RFC1918
    ipaddress.ip_network("169.254.0.0/16"),    # Link-local
    ipaddress.ip_network("100.64.0.0/10"),     # CGNAT
    ipaddress.ip_network("224.0.0.0/4"),       # Multicast
    ipaddress.ip_network("240.0.0.0/4"),       # Reserved
    ipaddress.ip_network("::1/128"),           # IPv6 loopback
    ipaddress.ip_network("fe80::/10"),         # IPv6 link-local
    ipaddress.ip_network("fc00::/7"),          # IPv6 unique-local
    ipaddress.ip_network("2001:db8::/32"),     # Documentation
    ipaddress.ip_network("2002::/16"),         # 6to4
    ipaddress.ip_network("3ffe::/16"),         # 6bone
]

# Metadata endpoints that must be blocked
METADATA_HOSTS = frozenset({
    "169.254.169.254",           # AWS/GCP/Azure metadata
    "metadata.google.internal",   # GCP metadata
    "metadata.azure.com",         # Azure metadata
    "instance-data.ec2.internal", # AWS metadata
    "metadata.packet.net",        # Equinix metadata
})

# Allowed ports
ALLOWED_PORTS = frozenset({80, 443, 8080, 8443})


def resolve_host(hostname: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resolve hostname to all IP addresses."""
    try:
        infos = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        return [ipaddress.ip_address(info[4][0]) for info in infos]
    except Exception:
        return []


def is_private_address(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Check if an IP address is in a private/reserved range."""
    for network in PRIVATE_NETWORKS:
        if addr in network:
            return True
    return False


def validate_url(url: str, allow_private: Optional[bool] = None) -> tuple[str, str]:
    """
    Validate a URL for safe fetching.

    Returns (hostname, normalized_url) on success.
    Raises SafetyError on failure.
    """
    parsed = urlparse(url)

    # Must be HTTP/HTTPS
    if parsed.scheme not in ("http", "https"):
        raise SafetyError(f"Invalid scheme: {parsed.scheme}", url)

    # No credentials in URL
    if parsed.username or parsed.password:
        raise SafetyError("Credentials in URL not allowed", url)

    # Hostname required
    if not parsed.hostname:
        raise SafetyError("Missing hostname", url)

    hostname = parsed.hostname.lower()

    # Block metadata endpoints
    if hostname in METADATA_HOSTS:
        raise SafetyError(f"Metadata endpoint blocked: {hostname}", url)

    # Port validation
    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    if port not in ALLOWED_PORTS:
        raise SafetyError(f"Port {port} not allowed", url)

    # Private network check
    if allow_private is None:
        allow_private = CONFIG.allow_private

    if not allow_private:
        addresses = resolve_host(hostname)
        if not addresses:
            raise SafetyError(f"Could not resolve hostname: {hostname}", url)

        for addr in addresses:
            if is_private_address(addr):
                raise SafetyError(f"Private address blocked: {addr}", url)

    # Normalize URL (strip fragment)
    normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    if parsed.query:
        normalized += f"?{parsed.query}"

    return hostname, normalized


async def validate_redirect_chain(
    client: "httpx.AsyncClient",
    url: str,
    max_redirects: Optional[int] = None,
) -> str:
    """
    Follow redirects manually, validating each hop.

    Returns the final safe URL.
    """
    if max_redirects is None:
        max_redirects = CONFIG.max_redirects

    current_url = url
    visited = set()

    for _ in range(max_redirects):
        if current_url in visited:
            raise SafetyError("Redirect loop detected", current_url)
        visited.add(current_url)

        hostname, safe_url = validate_url(current_url)
        parsed = urlparse(safe_url)

        # Make HEAD request to check redirect
        try:
            resp = await client.head(safe_url, follow_redirects=False, timeout=10.0)
        except Exception as e:
            raise SafetyError(f"Request failed: {e}", current_url)

        if 300 <= resp.status_code < 400:
            location = resp.headers.get("location")
            if not location:
                break
            # Resolve relative redirects
            from urllib.parse import urljoin
            current_url = urljoin(safe_url, location)
            continue
        else:
            break

    return current_url


# Import httpx for type hints
import httpx
