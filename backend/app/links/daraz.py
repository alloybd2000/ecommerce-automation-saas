"""The Daraz (Bangladesh) merchant adapter."""

import re
from urllib.parse import urlsplit, urlunsplit

from app.links.merchants import ConnectionStatus, CredentialForm, Credentials, Product

_SITE_HOSTS = frozenset({"daraz.com.bd", "www.daraz.com.bd"})
_SHORT_HOSTS = frozenset({"s.daraz.com.bd", "c.daraz.com.bd"})
_CANONICAL_HOST = "www.daraz.com.bd"

# The last path segment of a product page: "<name>-i<itemId>[-s<skuId>].html", where the
# name may be empty.
_PRODUCT_PAGE = re.compile(r"(?:^|-)i(\d+)(?:-s(\d+))?\.html$")


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


class DarazAdapter:
    id = "daraz"
    name = "Daraz"
    credential_form = CredentialForm(
        label="Daraz affiliate dashboard cookies",
        instructions=(
            "Log in to adsense.daraz.com.bd, export its cookies as JSON with Cookie-Editor, "
            "and paste them here."
        ),
    )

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

    async def generate(self, product: Product, credentials: Credentials) -> str:
        raise NotImplementedError("Daraz link generation comes with ticket 09")

    async def check_session(self, credentials: Credentials) -> ConnectionStatus:
        raise NotImplementedError("the Daraz session check comes with ticket 10")
