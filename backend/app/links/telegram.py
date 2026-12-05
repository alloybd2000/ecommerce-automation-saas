"""Telegram links and mentions, and whether they point back to a source channel."""

import re
from urllib.parse import parse_qs, urlsplit

from app.telegram.updates import SourceChannel

TELEGRAM_HOSTS = frozenset({"t.me", "www.t.me", "telegram.me", "www.telegram.me", "telegram.dog"})

# Private chats' IDs are "-100" followed by the ID their t.me/c/ links use.
_PRIVATE_LINK_PREFIX = "-100"
_USERNAME = re.compile(r"[A-Za-z0-9_]{4,32}")


def is_telegram_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "tg" or (parts.hostname or "").lower() in TELEGRAM_HOSTS


def points_to(url: str, source: SourceChannel) -> bool:
    """A t.me (or tg://) link to the source channel itself or one of its posts."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme == "tg":
        domain = parse_qs(parts.query).get("domain", [""])[0]
        return parts.netloc == "resolve" and _same_username(domain, source)
    if (parts.hostname or "").lower() not in TELEGRAM_HOSTS:
        return False
    segments = [s for s in parts.path.split("/") if s]
    if segments[:1] == ["s"]:
        segments = segments[1:]
    if not segments:
        return False
    if segments[0] == "c" and len(segments) > 1:
        return source.chat_id is not None and str(source.chat_id) == (
            _PRIVATE_LINK_PREFIX + segments[1]
        )
    return _same_username(segments[0], source)


def mentions(mention: str, source: SourceChannel) -> bool:
    """An @mention of the source channel."""
    return _same_username(mention.removeprefix("@"), source)


def _same_username(name: str, source: SourceChannel) -> bool:
    # Telegram usernames are case-insensitive.
    return (
        source.username is not None
        and _USERNAME.fullmatch(name) is not None
        and name.lower() == source.username.lower()
    )
