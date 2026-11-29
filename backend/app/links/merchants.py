"""The merchant adapter interface: what the link pipeline needs from each merchant."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


@dataclass(frozen=True)
class Product:
    """A merchant product a link points to."""

    # The product key, e.g. "daraz:123456:789".
    key: str
    # The product's URL with every tracking and affiliate parameter removed.
    clean_url: str


class ConnectionStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"


@dataclass(frozen=True)
class CredentialForm:
    """How the portal asks the operator for a merchant connection's credentials."""

    label: str
    instructions: str


# A merchant connection's stored credentials, in the shape its credential form takes
# (tickets 08–10 give them a type of their own).
Credentials = Mapping[str, Any]


class MerchantAdapter(Protocol):
    """Recognises, cleans, and converts one merchant's links."""

    # Stable identifier, the prefix of its product keys ("daraz").
    id: str
    # As the operator sees it ("Daraz").
    name: str
    credential_form: CredentialForm

    def matches(self, url: str) -> bool:
        """The link belongs to this merchant (a product page or not)."""
        ...

    def is_short_link(self, url: str) -> bool:
        """A link of this merchant that only names its product once expanded."""
        ...

    def extract(self, url: str) -> Product | None:
        """The product the link points to; None for this merchant's other pages."""
        ...

    async def generate(self, product: Product, credentials: Credentials) -> str:
        """The operator's affiliate link for the product."""
        ...

    async def check_session(self, credentials: Credentials) -> ConnectionStatus:
        """Whether the merchant connection still works."""
        ...


def enabled_adapters() -> Sequence[MerchantAdapter]:
    """The merchants whose links are converted, in the order links are matched against
    them. Daraz is the only one, and always enabled, until publishing settings (ticket 11)
    let the operator choose."""
    from app.links.daraz import DarazAdapter

    return (DarazAdapter(),)
