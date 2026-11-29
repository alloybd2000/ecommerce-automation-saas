"""A fake Daraz affiliate dashboard (adsense.daraz.com.bd), installed at the outbound HTTP
layer with respx: its link generator, the logged-in request the session check makes, and
the login redirect it answers with once the operator's session has ended.

The request shapes mirror the placeholders in app/links/daraz.py. Ticket 02 has not
captured the real requests yet; when it does, both change together.
"""

import itertools
import json
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Any

import httpx
import respx

DASHBOARD = "https://adsense.daraz.com.bd"
GENERATOR_URL = f"{DASHBOARD}/api/link/generate"
SESSION_CHECK_URL = f"{DASHBOARD}/api/user/info"
LOGIN_URL = "https://member.daraz.com.bd/user/login"


# The affiliate account of a test's (first) operator.
ACCOUNT = "AFF"


@dataclass
class GeneratorCall:
    product_url: str
    cookies: dict[str, str]
    # The affiliate account whose session made the call.
    account: str
    # When it arrived (time.monotonic()).
    at: float = field(default_factory=time.monotonic)


@dataclass
class FakeDaraz:
    # Affiliate account -> the cookies of its logged-in dashboard session. An account's
    # links are "https://s.daraz.com.bd/s.<account><n>".
    sessions: dict[str, dict[str, str]] = field(default_factory=dict)
    # Generator calls the fake answered with a link.
    calls: list[GeneratorCall] = field(default_factory=list)
    # The cookies of every session check that reached the dashboard, answered or refused.
    session_checks: list[dict[str, str]] = field(default_factory=list)
    # Every request that reached the dashboard, answered or refused.
    attempts: int = 0
    _fail: list[int] = field(default_factory=list)
    _expire_after: int | None = None
    _while_making_next_link: Callable[[], Awaitable[None]] | None = None
    _codes: defaultdict[str, Iterator[int]] = field(
        default_factory=lambda: defaultdict(lambda: itertools.count(1))
    )
    # (account, product URL) -> the affiliate link the generator made for it.
    links: dict[tuple[str, str], str] = field(default_factory=dict)

    def install(self, router: respx.MockRouter) -> None:
        router.route(host="adsense.daraz.com.bd").mock(side_effect=self._handle)

    def log_in(self, cookies: dict[str, str], *, account: str = ACCOUNT) -> None:
        """Someone logs in to the dashboard as `account`; these are its session's cookies
        (replacing any earlier session of the account)."""
        self.sessions[account] = dict(cookies)

    def end_session(self, account: str | None = None) -> None:
        """The account's session (every session, by default) expires: its requests are
        sent to the login page."""
        for name in [account] if account else list(self.sessions):
            self.sessions.pop(name, None)

    def fail_next(self, status: int, *, times: int = 1) -> None:
        """The next `times` requests fail with this status (Daraz having trouble)."""
        self._fail += [status] * times

    def expire_after(self, calls: int) -> None:
        """Every session expires once the generator has made `calls` links."""
        self._expire_after = calls

    def while_making_next_link(self, action: Callable[[], Awaitable[None]]) -> None:
        """Run `action` while the generator is making its next link, before it answers:
        something the app does at the same moment as that call."""
        self._while_making_next_link = action

    def made_for(self, account: str, product_url: str) -> str:
        """The affiliate link the generator made for `account`'s product."""
        return self.links[(account, product_url)]

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        self.attempts += 1
        sent = SimpleCookie()
        sent.load(request.headers.get("Cookie", ""))
        cookies = {name: morsel.value for name, morsel in sent.items()}
        is_session_check = request.method == "GET" and str(request.url) == SESSION_CHECK_URL
        if is_session_check:
            self.session_checks.append(cookies)
        if self._fail:
            return httpx.Response(self._fail.pop(0), text="<html>Service unavailable</html>")
        account = next(
            (
                name
                for name, session in self.sessions.items()
                if session and all(cookies.get(k) == v for k, v in session.items())
            ),
            None,
        )
        if account is None:
            return httpx.Response(302, headers={"Location": f"{LOGIN_URL}?redirect=adsense"})
        if is_session_check:
            return httpx.Response(200, json={"success": True, "data": {"memberId": account}})
        if request.method != "POST" or str(request.url) != GENERATOR_URL:
            return httpx.Response(404)
        product_url = json.loads(request.content)["url"]
        if (action := self._while_making_next_link) is not None:
            self._while_making_next_link = None
            await action()
        self.calls.append(GeneratorCall(product_url, cookies, account))
        link = self.links.setdefault(
            (account, product_url),
            f"https://s.daraz.com.bd/s.{account}{next(self._codes[account])}",
        )
        if len(self.calls) == self._expire_after:
            self.end_session()
        return httpx.Response(200, json={"success": True, "data": {"link": link}})


def cookie_editor_export(
    cookies: dict[str, str], *, domain: str = ".daraz.com.bd", **extra: Any
) -> str:
    """Cookies as Cookie-Editor's "Export → JSON" writes them."""
    return json.dumps(
        [
            {
                "domain": domain,
                "expirationDate": 1799999999.5,
                "hostOnly": not domain.startswith("."),
                "httpOnly": True,
                "name": name,
                "path": "/",
                "sameSite": "lax",
                "secure": True,
                "session": False,
                "storeId": "0",
                "value": value,
                **extra,
            }
            for name, value in cookies.items()
        ],
        indent=4,
    )
