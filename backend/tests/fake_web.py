"""The open web as links in forwarded posts reach it (shorteners, shops), faked at the
outbound HTTP layer with respx. Every URL nobody set up answers with an empty page."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
import respx

Responder = Callable[[httpx.Request], httpx.Response]


@dataclass
class FakeWeb:
    _pages: dict[str, Responder] = field(default_factory=dict)
    # Every URL requested, in order.
    requested: list[str] = field(default_factory=list)
    _delays: dict[str, float] = field(default_factory=dict)

    def install(self, router: respx.MockRouter) -> None:
        """Answer every request no earlier route took."""
        router.route().mock(side_effect=self._handle)

    def redirect(self, url: str, to: str, *, status: int = 302, delay: float = 0) -> None:
        """`delay`: seconds the server takes to answer."""
        self._pages[url] = lambda _: httpx.Response(status, headers={"Location": to})
        self._delays[url] = delay

    def page(self, url: str, html: str, *, status: int = 200) -> None:
        self._pages[url] = lambda _: httpx.Response(
            status, text=html, headers={"Content-Type": "text/html; charset=utf-8"}
        )

    def time_out(self, url: str) -> None:
        def _raise(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("timed out", request=request)

        self._pages[url] = _raise

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        if delay := self._delays.get(url):
            await asyncio.sleep(delay)
        responder = self._pages.get(url)
        if responder is None:
            return httpx.Response(200, text="<html></html>", headers={"Content-Type": "text/html"})
        return responder(request)
