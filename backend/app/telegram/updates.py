"""Reading forwarded posts out of Telegram updates."""

from dataclasses import dataclass, field
from typing import Any, Self

# Media kinds a forwarded post may carry. Other kinds (stickers, voice notes, polls…)
# are not supported yet.
MEDIA_KINDS = ("photo", "video", "animation", "document", "audio")


@dataclass(frozen=True)
class IncomingMessage:
    update_id: int
    sender_id: int
    chat_id: int
    message: dict[str, Any]


@dataclass(frozen=True)
class Media:
    kind: str
    file_id: str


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
    for kind in MEDIA_KINDS:
        if kind in message:
            item = message[kind]
            # Photos arrive as a list of sizes; the last one is the largest.
            file_id = item[-1]["file_id"] if kind == "photo" else item["file_id"]
            return ForwardedContent(
                text=message.get("caption"),
                entities=message.get("caption_entities", []),
                media=Media(kind=kind, file_id=file_id),
            )
    if message.get("text"):
        return ForwardedContent(text=message["text"], entities=message.get("entities", []))
    return None
