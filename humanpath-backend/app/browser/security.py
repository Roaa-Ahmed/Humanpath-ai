"""Target-URL safety for the browser engine.

HumanPath opens whatever URL a user types, so without a guard the backend could
be pointed at its own network (``http://localhost:8000``, cloud metadata at
``169.254.169.254``, a router admin page...). This module rejects those targets
before a browser is launched and again for every request the browser makes
(redirects and sub-resources included).

Developers who want to test a site running on their own machine set
``HUMANPATH_ALLOW_PRIVATE=1`` -- off by default.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from urllib.parse import urlparse


class UnsafeTarget(ValueError):
    """The URL is not allowed to be tested."""


def normalize_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise UnsafeTarget("Empty URL")
    # "javascript:x", "mailto:x", "data:x" have a scheme but no "//"; "localhost:8000" is host:port, not a scheme.
    if "://" not in url and re.match(r"^[a-z][a-z0-9+.\-]*:(?!\d+(/|$))", url, re.I):
        raise UnsafeTarget(f"Only http(s) URLs can be tested, got '{url.split(':', 1)[0]}:'")
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeTarget(f"Only http(s) URLs can be tested, got '{parsed.scheme}:'")
    if not parsed.hostname:
        raise UnsafeTarget("URL has no host")
    try:
        parsed.port  # raises ValueError for a malformed or out-of-range port
    except ValueError as exc:
        raise UnsafeTarget("URL has an invalid port") from exc
    if parsed.username or parsed.password:
        raise UnsafeTarget("URLs with embedded credentials are not allowed")
    return url


def _is_blocked_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if getattr(addr, "ipv4_mapped", None):
        addr = addr.ipv4_mapped
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or addr.is_unspecified
    )


async def resolve_host(host: str) -> list[str]:
    try:
        ipaddress.ip_address(host)
        return [host]
    except ValueError:
        pass
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeTarget(f"Could not resolve host '{host}'") from exc
    return sorted({info[4][0] for info in infos})


async def assert_public_host(host: str, allow_private: bool = False) -> None:
    if allow_private:
        return
    if host.lower() in ("localhost", "localhost.localdomain") or host.lower().endswith(".localhost"):
        raise UnsafeTarget("Local addresses are blocked (set HUMANPATH_ALLOW_PRIVATE=1 to test a local site)")
    for ip in await resolve_host(host):
        if _is_blocked_ip(ip):
            raise UnsafeTarget(
                f"'{host}' resolves to a private/internal address ({ip}); "
                "set HUMANPATH_ALLOW_PRIVATE=1 to test a site on your own machine"
            )


async def validate_target(raw: str, allow_private: bool = False) -> str:
    url = normalize_url(raw)
    await assert_public_host(urlparse(url).hostname or "", allow_private)
    return url


class RequestGuard:
    """Playwright route handler: aborts requests to internal hosts (cached per host)."""

    def __init__(self, allow_private: bool = False) -> None:
        self.allow_private = allow_private
        self._verdict: dict[str, bool] = {}
        self.blocked: list[str] = []

    async def __call__(self, route) -> None:  # playwright.async_api.Route
        url = route.request.url
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            await route.continue_()  # data:, blob:, about: are not network requests
            return
        host = parsed.hostname or ""
        ok = self._verdict.get(host)
        if ok is None:
            try:
                await assert_public_host(host, self.allow_private)
                ok = True
            except UnsafeTarget:
                ok = False
            self._verdict[host] = ok
        if ok:
            await route.continue_()
        else:
            self.blocked.append(url)
            await route.abort("blockedbyclient")
