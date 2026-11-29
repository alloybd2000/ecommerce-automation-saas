"""The link part of the review summary."""

from collections.abc import Sequence

from app.links.merchants import MerchantAdapter
from app.links.pipeline import LinkResult, LinkStatus

# Keep the summary well inside Telegram's 4096-character message limit.
_MAX_LISTED = 10
_MAX_URL_CHARS = 120


def _short(url: str) -> str:
    return url if len(url) <= _MAX_URL_CHARS else url[: _MAX_URL_CHARS - 1] + "…"


def _listed(items: list[str]) -> list[str]:
    lines = [f"• {item}" for item in items[:_MAX_LISTED]]
    if len(items) > _MAX_LISTED:
        lines.append(f"• … and {len(items) - _MAX_LISTED} more")
    return lines


def link_summary(links: Sequence[LinkResult], adapters: Sequence[MerchantAdapter]) -> list[str]:
    """Lines listing the post's merchant links (with product keys) and other links."""
    lines: list[str] = []
    for adapter in adapters:
        mine = [link for link in links if link.merchant == adapter.id]
        if not mine:
            continue
        lines.append(f"{adapter.name} ×{len(mine)}")
        lines += _listed(
            [
                link.product_key
                if link.status == LinkStatus.PENDING and link.product_key
                else f"{_short(link.original_url)} ({link.error})"
                for link in mine
            ]
        )
    others = [link for link in links if link.status == LinkStatus.OTHER]
    if others:
        lines.append(f"Other links: {len(others)}")
        lines += _listed([_short(link.original_url) for link in others])
    removed = sum(1 for link in links if link.status == LinkStatus.REMOVED)
    if removed:
        lines.append(f"Removed {removed} link{'s' if removed > 1 else ''} to the master channel.")
    return lines
