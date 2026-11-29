"""Browser cookies pasted by the operator, as Cookie-Editor's "Export → JSON" writes them:
a JSON list of objects with (at least) `name`, `value` and `domain`, plus `hostOnly`,
`path`, `expirationDate` and other fields that are ignored here.

    [{"domain": ".daraz.com.bd", "hostOnly": false, "name": "…", "value": "…",
      "path": "/", "expirationDate": 1799999999.5, "secure": true, …}]
"""

import json
import re
import time
from dataclasses import dataclass
from typing import Any

from app.links.merchants import CredentialsRefused

MAX_PASTE_CHARS = 64 * 1024
MAX_COOKIES = 300

# RFC 6265 cookie names are tokens; values must not break the Cookie header.
_NAME = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
_BAD_VALUE = re.compile(r"[;\x00-\x1f\x7f]")

EMPTY = "Paste the cookies exported from Cookie-Editor."
TOO_LARGE = "This is too large to be a cookie export."
NOT_JSON = "This isn't JSON. In Cookie-Editor choose Export → JSON, then paste the result."
NOT_A_LIST = "Expected a list of cookies, as Cookie-Editor's Export → JSON writes it."
NO_COOKIES = "There are no cookies in this export."
TOO_MANY = "There are too many cookies in this export."
BAD_COOKIE = (
    "Each cookie needs a name, value and domain, as Cookie-Editor's Export → JSON writes them."
)
BAD_CHARACTERS = "A cookie in this export has characters a browser cookie can't have."
ALL_EXPIRED = "These cookies have expired. Log in again, then export fresh cookies."


@dataclass(frozen=True)
class Cookie:
    name: str
    value: str
    domain: str
    host_only: bool

    def applies_to(self, host: str) -> bool:
        """The browser would send it to `host` (RFC 6265 domain matching)."""
        domain = self.domain.lstrip(".")
        return host == domain if self.host_only else _within(host, domain)

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "domain": self.domain,
            "host_only": self.host_only,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Cookie":
        return cls(data["name"], data["value"], data["domain"], data["host_only"])


def parse_export(pasted: str, *, host: str, site: str) -> list[Cookie]:
    """The pasted cookies that a browser would send to `host`, among those set by `site`
    (the registrable domain `host` belongs to, so that a cookie for a whole public suffix
    such as ".com.bd" is not taken). Refuses (with a reason for the operator) anything that
    is not a Cookie-Editor JSON export with such cookies."""
    if not pasted.strip():
        raise CredentialsRefused(EMPTY)
    if len(pasted) > MAX_PASTE_CHARS:
        raise CredentialsRefused(TOO_LARGE)
    try:
        exported = json.loads(pasted)
    except ValueError as error:
        raise CredentialsRefused(NOT_JSON) from error
    if not isinstance(exported, list):
        raise CredentialsRefused(NOT_A_LIST)
    if not exported:
        raise CredentialsRefused(NO_COOKIES)
    if len(exported) > MAX_COOKIES:
        raise CredentialsRefused(TOO_MANY)
    applying = [
        (c, entry)
        for entry in exported
        if (c := _cookie(entry)).applies_to(host) and _within(c.domain.lstrip("."), site)
    ]
    if not applying:
        raise CredentialsRefused(
            f"None of these cookies are for {host}. Export them from Cookie-Editor while "
            f"{host} is the open tab."
        )
    now = time.time()
    live = [c for c, entry in applying if _live(entry, now)]
    if not live:
        raise CredentialsRefused(ALL_EXPIRED)
    return live


def _cookie(entry: Any) -> Cookie:
    if not isinstance(entry, dict):
        raise CredentialsRefused(BAD_COOKIE)
    name, value, domain = entry.get("name"), entry.get("value"), entry.get("domain")
    if not (isinstance(name, str) and isinstance(value, str) and isinstance(domain, str)):
        raise CredentialsRefused(BAD_COOKIE)
    if not name or not domain.strip("."):
        raise CredentialsRefused(BAD_COOKIE)
    if not _NAME.fullmatch(name) or _BAD_VALUE.search(value):
        raise CredentialsRefused(BAD_CHARACTERS)
    domain = domain.lower()
    host_only = entry.get("hostOnly")
    if not isinstance(host_only, bool):
        host_only = not domain.startswith(".")
    return Cookie(name, value, domain, host_only)


def _within(domain: str, site: str) -> bool:
    """`domain` is `site` or one of its subdomains."""
    return domain == site or domain.endswith("." + site)


def _live(entry: dict[str, Any], now: float) -> bool:
    """Session cookies (no expiry) and cookies that have not expired yet."""
    expires = entry.get("expirationDate")
    return not isinstance(expires, int | float) or isinstance(expires, bool) or expires > now


def cookie_header(cookies: list[Cookie]) -> str:
    return "; ".join(f"{c.name}={c.value}" for c in cookies)
