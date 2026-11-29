"""A fake Daraz affiliate dashboard (adsense.daraz.com.bd), installed at the outbound HTTP
layer with respx: its link generator, and the login redirect it answers with once the
operator's session has ended.

The request shape mirrors the placeholder in app/links/daraz.py. Ticket 02 has not
captured the real link generator request yet; when it does, both change together.
"""

import itertools
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.cookies import SimpleCookie

import httpx
import respx

DASHBOARD = "https://adsense.daraz.com.bd"
GENERATOR_URL = f"{DASHBOARD}/api/link/generate"
LOGIN_URL = "https://member.daraz.com.bd/user/login"


@dataclass
class GeneratorCall:
    product_url: str
    cookies: dict[str, str]


@dataclass
class FakeDaraz:
    # The cookies of the logged-in dashboard session the fake accepts.
    session_cookies: dict[str, str] = field(default_factory=dict)
    calls: list[GeneratorCall] = field(default_factory=list)
    _logged_out: bool = False
    _fail_next: int | None = None
    _codes: Iterator[int] = field(default_factory=lambda: itertools.count(1))
    # Product URL -> the affiliate link the generator made for it.
    links: dict[str, str] = field(default_factory=dict)

    def install(self, router: respx.MockRouter) -> None:
        router.route(host="adsense.daraz.com.bd").mock(side_effect=self._handle)

    def log_in(self, cookies: dict[str, str]) -> None:
        """The operator logs in to the dashboard; these are its session's cookies."""
        self.session_cookies = dict(cookies)
        self._logged_out = False

    def end_session(self) -> None:
        """The session expires: every request is sent to the login page."""
        self._logged_out = True

    def fail_next(self, status: int) -> None:
        """The next generator call fails with this status (Daraz having trouble)."""
        self._fail_next = status

    def _handle(self, request: httpx.Request) -> httpx.Response:
        if (status := self._fail_next) is not None:
            self._fail_next = None
            return httpx.Response(status, text="<html>Service unavailable</html>")
        sent = SimpleCookie()
        sent.load(request.headers.get("Cookie", ""))
        cookies = {name: morsel.value for name, morsel in sent.items()}
        logged_in = (
            not self._logged_out
            and bool(self.session_cookies)
            and all(cookies.get(k) == v for k, v in self.session_cookies.items())
        )
        if not logged_in:
            return httpx.Response(302, headers={"Location": f"{LOGIN_URL}?redirect=adsense"})
        if request.method != "POST" or str(request.url) != GENERATOR_URL:
            return httpx.Response(404)
        product_url = json.loads(request.content)["url"]
        self.calls.append(GeneratorCall(product_url, cookies))
        link = self.links.setdefault(
            product_url, f"https://s.daraz.com.bd/s.AFF{next(self._codes)}"
        )
        return httpx.Response(200, json={"success": True, "data": {"link": link}})
