"""Expanding short links: following a link's redirects to where it really leads, the way a
browser would, including pages that move on with a meta refresh or a script."""

import asyncio
import html
import ipaddress
import re
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx

# Shorteners' pages are small; a redirect, if any, is near the top.
_MAX_BODY_BYTES = 256 * 1024
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Mobile Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
}

_META_TAG = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_REFRESH = re.compile(r"""http-equiv\s*=\s*["']?refresh\b""", re.IGNORECASE)
_CONTENT = re.compile(r"""content\s*=\s*("([^"]*)"|'([^']*)')""", re.IGNORECASE)
_REFRESH_URL = re.compile(r"""^\s*\d*(?:\.\d*)?\s*[;,]\s*url\s*=\s*['"]?([^'"]+)""", re.IGNORECASE)
_SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL)
# `location = "…"`, `location.href = "…"` (optionally on window/document/top/self), and
# `location.replace("…")` / `location.assign("…")`, as whole names only.
_SCRIPT_REDIRECT = re.compile(
    r"""(?<![\w$.])(?:(?:window|document|top|self)\.)?location(?:\.href)?\s*=\s*["']([^"']+)["']"""
    r"""|(?<![\w$.])(?:(?:window|document|top|self)\.)?location\.(?:replace|assign)\(\s*["']([^"']+)["']""",
    re.IGNORECASE,
)


class ExpansionError(Exception):
    """The link could not be followed to its end; the message says why, for the
    operator."""


def _check_public(url: str) -> None:
    """Only follow links to the public web: never into the service's own network. Only
    addresses written in the link are checked; a public name that resolves to a private
    address is not caught (Render's free web service has no private network to reach)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ExpansionError("not a web link")
    host = parts.hostname.lower()
    if host == "localhost" or host.endswith((".localhost", ".internal", ".local")):
        raise ExpansionError("not a public address")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return
    if not address.is_global:
        raise ExpansionError("not a public address")


def _page_redirect(page: str) -> str | None:
    """Where a page sends the browser on with a meta refresh or a script, if it does."""
    for tag in _META_TAG.findall(page):
        if _REFRESH.search(tag) and (content := _CONTENT.search(tag)):
            value = html.unescape(content.group(2) or content.group(3) or "")
            if found := _REFRESH_URL.match(value):
                return found.group(1).strip()
    for script in _SCRIPT.findall(page):
        if found := _SCRIPT_REDIRECT.search(script):
            return html.unescape(found.group(1) or found.group(2))
    return None


class LinkExpander:
    def __init__(
        self, http: httpx.AsyncClient, *, max_redirects: int = 10, timeout_seconds: float = 10.0
    ) -> None:
        self._http = http
        self._max_redirects = max_redirects
        self._timeout_seconds = timeout_seconds

    async def expand(self, url: str, *, arrived: Callable[[str], bool]) -> str:
        """Follow `url` until it stops moving or reaches a URL `arrived` accepts (one
        that needs no fetching to be understood), and return that URL. Every redirect,
        refresh or script redirect counts toward the limit; the timeout covers all of
        them. Raises ExpansionError."""
        try:
            async with asyncio.timeout(self._timeout_seconds):
                return await self._follow(url, arrived)
        except (TimeoutError, httpx.TimeoutException) as error:
            raise ExpansionError("timed out") from error
        except httpx.HTTPError as error:
            raise ExpansionError("could not be reached") from error
        except (ValueError, httpx.InvalidURL) as error:
            raise ExpansionError("not a valid link") from error

    async def _follow(self, url: str, arrived: Callable[[str], bool]) -> str:
        for _ in range(self._max_redirects + 1):
            _check_public(url)
            next_url = await self._next(url)
            if next_url is None:
                return url
            url = urljoin(url, next_url)
            if arrived(url):
                return url
        raise ExpansionError("too many redirects")

    async def _next(self, url: str) -> str | None:
        """Where the page at `url` moves on to, if anywhere."""
        async with self._http.stream(
            "GET", url, headers=_HEADERS, follow_redirects=False
        ) as response:
            if response.is_redirect:
                location: str | None = response.headers.get("Location")
                return location
            content_type = response.headers.get("Content-Type", "text/html")
            if not response.is_success or "html" not in content_type.lower():
                return None
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) >= _MAX_BODY_BYTES:
                    break
        return _page_redirect(
            body[:_MAX_BODY_BYTES].decode(response.encoding or "utf-8", "replace")
        )
