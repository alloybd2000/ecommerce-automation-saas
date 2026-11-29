"""The Daraz (Bangladesh) merchant adapter."""

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.links import cookies
from app.links.merchants import (
    ConnectionExpired,
    CredentialForm,
    Credentials,
    GenerationFailed,
    Product,
    SessionCheckFailed,
)

_SITE_HOSTS = frozenset({"daraz.com.bd", "www.daraz.com.bd"})
_SHORT_HOSTS = frozenset({"s.daraz.com.bd", "c.daraz.com.bd"})
_CANONICAL_HOST = "www.daraz.com.bd"

# The affiliate dashboard, whose cookies make the Daraz connection.
DASHBOARD_HOST = "adsense.daraz.com.bd"
# The registrable domain the dashboard's cookies may be set for.
_SITE = "daraz.com.bd"

# PLACEHOLDER: ticket 02 has not captured the dashboard's link generator request yet. The
# request below (a JSON POST of the product URL, answered with the link at data.link) is a
# stand-in in the usual shape; replace _GENERATOR_URL, _generator_request and
# _affiliate_link_from with the captured request, and tests/fake_daraz.py with it.
_GENERATOR_URL = f"https://{DASHBOARD_HOST}/api/link/generate"
# PLACEHOLDER as well: the cheap logged-in request ticket 02 is to identify for the session
# check. Any dashboard page that needs the session will do: it answers with a login
# redirect (or 401/403) once the session has ended, as the generator does.
_SESSION_CHECK_URL = f"https://{DASHBOARD_HOST}/api/user/info"

# A Daraz product Test connection converts. PLACEHOLDER until ticket 02's real samples.
_TEST_PRODUCT = Product(
    key="daraz:350436789", clean_url="https://www.daraz.com.bd/products/i350436789.html"
)

EXPIRED = (
    "Daraz asked to log in again. Log in to adsense.daraz.com.bd, then paste fresh cookies in "
    "the portal."
)

# The last path segment of a product page: "<name>-i<itemId>[-s<skuId>].html", where the
# name may be empty.
_PRODUCT_PAGE = re.compile(r"(?:^|-)i(\d+)(?:-s(\d+))?\.html$")


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


class DarazAdapter:
    def __init__(self, http: httpx.AsyncClient | None = None) -> None:
        """`http`: a client from merchant_http_client(), for generate and check_session."""
        self._http = http

    id = "daraz"
    name = "Daraz"
    credential_form = CredentialForm(
        label="Daraz affiliate dashboard cookies",
        instructions=(
            "Log in to adsense.daraz.com.bd, export its cookies as JSON with Cookie-Editor, "
            "and paste them here."
        ),
    )
    test_product = _TEST_PRODUCT

    def matches(self, url: str) -> bool:
        return _host(url) in _SITE_HOSTS | _SHORT_HOSTS

    def is_short_link(self, url: str) -> bool:
        return _host(url) in _SHORT_HOSTS

    def extract(self, url: str) -> Product | None:
        if _host(url) not in _SITE_HOSTS:
            return None
        path = urlsplit(url).path
        found = _PRODUCT_PAGE.search(path.rsplit("/", 1)[-1])
        if found is None:
            return None
        item_id, sku_id = found.groups()
        key = f"daraz:{item_id}" + (f":{sku_id}" if sku_id else "")
        return Product(key=key, clean_url=urlunsplit(("https", _CANONICAL_HOST, path, "", "")))

    def credentials_from(self, pasted: str) -> Credentials:
        exported = cookies.parse_export(pasted, host=DASHBOARD_HOST, site=_SITE)
        return {"cookies": [c.to_json() for c in exported]}

    async def generate(self, product: Product, credentials: Credentials) -> str:
        if self._http is None:
            raise RuntimeError("DarazAdapter needs an HTTP client to generate links")
        try:
            response = await self._http.post(
                _GENERATOR_URL,
                json={"url": product.clean_url},
                headers=_dashboard_headers(credentials) | {"Origin": f"https://{DASHBOARD_HOST}"},
            )
        except httpx.HTTPError as error:
            raise GenerationFailed("Daraz didn't answer. Please try again.") from error
        if _asks_to_log_in(response):
            raise ConnectionExpired(EXPIRED)
        if not response.is_success:
            raise GenerationFailed(f"Daraz answered with an error ({response.status_code}).")
        try:
            link = _affiliate_link_from(response.json())
        except ValueError:
            link = None
        if link is None:
            raise GenerationFailed("Daraz's answer had no affiliate link.")
        return link

    async def check_session(self, credentials: Credentials) -> None:
        if self._http is None:
            raise RuntimeError("DarazAdapter needs an HTTP client to check sessions")
        try:
            response = await self._http.get(
                _SESSION_CHECK_URL, headers=_dashboard_headers(credentials)
            )
        except httpx.HTTPError as error:
            raise SessionCheckFailed(f"Daraz didn't answer ({type(error).__name__})") from error
        if _asks_to_log_in(response):
            raise ConnectionExpired(EXPIRED)
        if not response.is_success:
            raise SessionCheckFailed(f"Daraz answered with an error ({response.status_code})")


def _dashboard_headers(credentials: Credentials) -> dict[str, str]:
    """What a request to the dashboard sends as the logged-in operator."""
    session = [cookies.Cookie.from_json(c) for c in credentials["cookies"]]
    return {
        "Cookie": cookies.cookie_header(session),
        "Accept": "application/json",
        "Referer": f"https://{DASHBOARD_HOST}/",
    }


def _asks_to_log_in(response: httpx.Response) -> bool:
    """A login redirect, or 401/403: the dashboard session has ended."""
    if response.status_code in (401, 403):
        return True
    if response.is_redirect:
        location = response.headers.get("Location", "").lower()
        return "login" in location or _host(location) == "member.daraz.com.bd"
    return False


def _affiliate_link_from(answer: Any) -> str | None:
    """The affiliate link in the link generator's answer (PLACEHOLDER shape, see above):
    a Daraz https link, or None."""
    data = answer.get("data") if isinstance(answer, dict) else None
    link = data.get("link") if isinstance(data, dict) else None
    if not isinstance(link, str) or not link.startswith("https://"):
        return None
    host = _host(link)
    return link if host == _SITE or host.endswith("." + _SITE) else None
