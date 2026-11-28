"""Reading forwarded posts out of Telegram updates."""

from dataclasses import dataclass, field
from typing import Any, Self

from app.telegram.media import Media, find_media


@dataclass(frozen=True)
class IncomingMessage:
    update_id: int
    sender_id: int
    chat_id: int
    message: dict[str, Any]


@dataclass(frozen=True)
class ForwardedContent:
    """What a forwarded post carries: text (the caption, when there is media), its
    Telegram entities, and the media `file_id` the bot can republish by."""

    text: str | None
    entities: list[dict[str, Any]] = field(default_factory=list)
    media: Media | None = None

    def to_json(self) -> dict[str, Any]:
        media = (
            None if self.media is None else {"type": self.media.kind, "file_id": self.media.file_id}
        )
        return {"text": self.text, "entities": self.entities, "media": media}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Self:
        media = data.get("media")
        return cls(
            text=data.get("text"),
            entities=data.get("entities") or [],
            media=None if media is None else Media(kind=media["type"], file_id=media["file_id"]),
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
    media = find_media(message)
    if media is not None:
        return ForwardedContent(
            text=message.get("caption"),
            entities=message.get("caption_entities", []),
            media=media,
        )
    if message.get("text"):
        return ForwardedContent(text=message["text"], entities=message.get("entities", []))
    return None
