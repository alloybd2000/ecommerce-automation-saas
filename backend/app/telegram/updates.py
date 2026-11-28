"""Reading forwarded posts out of Telegram updates."""

from dataclasses import dataclass, field
from typing import Any, Self

from app.telegram.media import Media, find_media

_CAPTION_SEPARATOR = "\n\n"


def _utf16_length(text: str) -> int:
    """Telegram measures entity offsets in UTF-16 code units."""
    return len(text.encode("utf-16-le")) // 2


@dataclass(frozen=True)
class IncomingMessage:
    update_id: int
    sender_id: int
    chat_id: int
    message: dict[str, Any]


@dataclass(frozen=True)
class ForwardedContent:
    """What a forwarded post carries: text (the caption, when there is media), its
    Telegram entities, the media the bot can republish by `file_id` (several for an
    album, in order), and its URL buttons (rows of {"text", "url"})."""

    text: str | None
    entities: list[dict[str, Any]] = field(default_factory=list)
    media: tuple[Media, ...] = ()
    buttons: list[list[dict[str, str]]] = field(default_factory=list)

    @classmethod
    def album(cls, parts: list[tuple[int, Self]]) -> Self:
        """One post from an album's parts, given with their message IDs (in any order):
        the media in message order, and one caption on the first item, as Telegram shows
        an album. Parts usually have one caption between them; several are joined."""
        ordered = [content for _, content in sorted(parts, key=lambda part: part[0])]
        text, entities = "", []
        for content in ordered:
            if not content.text:
                continue
            if text:
                text += _CAPTION_SEPARATOR
            shift = _utf16_length(text)
            entities += [{**e, "offset": e["offset"] + shift} for e in content.entities]
            text += content.text
        return cls(
            text=text or None,
            entities=entities,
            media=tuple(m for c in ordered for m in c.media),
        )

    @property
    def reply_markup(self) -> dict[str, Any] | None:
        return {"inline_keyboard": self.buttons} if self.buttons else None

    def to_json(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "entities": self.entities,
            "media": [{"type": m.kind, "file_id": m.file_id} for m in self.media],
            "buttons": self.buttons,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Self:
        return cls(
            text=data.get("text"),
            entities=data.get("entities") or [],
            media=tuple(Media(kind=m["type"], file_id=m["file_id"]) for m in data["media"]),
            buttons=data.get("buttons") or [],
        )


@dataclass(frozen=True)
class ButtonPress:
    """An inline button pressed under one of the bot's messages."""

    callback_query_id: str
    presser_id: int
    data: str


def button_press(update: dict[str, Any]) -> ButtonPress | None:
    query = update.get("callback_query")
    if not isinstance(query, dict) or "id" not in query or "id" not in (query.get("from") or {}):
        return None
    return ButtonPress(
        callback_query_id=str(query["id"]),
        presser_id=int(query["from"]["id"]),
        data=str(query.get("data") or ""),
    )


def private_message(update: dict[str, Any]) -> IncomingMessage | None:
    """The private-chat message carried by an update, if any."""
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    if chat.get("type") != "private" or "id" not in sender:
        return None
    return IncomingMessage(
        update_id=int(update["update_id"]),
        sender_id=int(sender["id"]),
        chat_id=int(chat["id"]),
        message=message,
    )


def is_forward(message: dict[str, Any]) -> bool:
    return "forward_origin" in message or "forward_date" in message


def forwarded_content(message: dict[str, Any]) -> ForwardedContent | None:
    """The content of a forwarded post, or None when it has nothing the system supports."""
    buttons = url_buttons(message)
    media = find_media(message)
    if media is not None:
        return ForwardedContent(
            text=message.get("caption"),
            entities=message.get("caption_entities", []),
            media=(media,),
            buttons=buttons,
        )
    if message.get("text"):
        return ForwardedContent(
            text=message["text"], entities=message.get("entities", []), buttons=buttons
        )
    return None


def media_group_id(message: dict[str, Any]) -> str | None:
    """Set when the message is one part of an album."""
    group = message.get("media_group_id")
    return str(group) if group is not None else None


def url_buttons(message: dict[str, Any]) -> list[list[dict[str, str]]]:
    """The message's URL buttons, row by row. Other kinds (callback buttons of the bot
    that made the post, and so on) would do nothing once this bot republishes them."""
    rows = (message.get("reply_markup") or {}).get("inline_keyboard") or []
    kept = [
        [{"text": str(b["text"]), "url": str(b["url"])} for b in row if "url" in b and "text" in b]
        for row in rows
    ]
    return [row for row in kept if row]
