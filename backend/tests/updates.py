"""Builders for Telegram updates as the webhook receives them."""

import itertools
from typing import Any

_update_ids = itertools.count(500_000)

# The source channel posts are forwarded from, unless a test says otherwise.
SOURCE_CHANNEL_ORIGIN: dict[str, Any] = {
    "type": "channel",
    "chat": {"id": -1001234567890, "type": "channel", "title": "Deals Master"},
    "message_id": 77,
    "date": 1764230000,
}


def forwarded_post(
    from_user_id: int,
    *,
    text: str | None = None,
    entities: list[dict[str, Any]] | None = None,
    photo_file_ids: list[str] | None = None,
    caption: str | None = None,
    caption_entities: list[dict[str, Any]] | None = None,
    reply_markup: dict[str, Any] | None = None,
    media_group_id: str | None = None,
    video_file_id: str | None = None,
    message_id: int = 42,
    update_id: int | None = None,
    forward_origin: dict[str, Any] | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "message_id": message_id,
        "date": 1764230400,
        "chat": {"id": from_user_id, "type": "private", "first_name": "Op"},
        "from": {"id": from_user_id, "is_bot": False, "first_name": "Op"},
        "forward_origin": forward_origin or SOURCE_CHANNEL_ORIGIN,
    }
    if text is not None:
        message["text"] = text
    if entities is not None:
        message["entities"] = entities
    if photo_file_ids is not None:
        # Telegram lists the same photo in increasing sizes; the last is the largest.
        message["photo"] = [
            {"file_id": fid, "file_unique_id": f"u{i}", "width": 90 * (i + 1), "height": 90}
            for i, fid in enumerate(photo_file_ids)
        ]
    if video_file_id is not None:
        message["video"] = {"file_id": video_file_id, "file_unique_id": "v", "duration": 5}
    if reply_markup is not None:
        message["reply_markup"] = reply_markup
    if media_group_id is not None:
        message["media_group_id"] = media_group_id
    if caption is not None:
        message["caption"] = caption
    if caption_entities is not None:
        message["caption_entities"] = caption_entities
    return {
        "update_id": update_id if update_id is not None else next(_update_ids),
        "message": message,
    }


def button_press(
    from_user_id: int,
    callback_data: str,
    *,
    message_id: int,
    chat_id: int | None = None,
    update_id: int | None = None,
) -> dict[str, Any]:
    """An inline button pressed under a bot message in the chat `chat_id`: the presser's
    own private chat unless given; a negative ID is a channel (the master channel)."""
    update_id = update_id if update_id is not None else next(_update_ids)
    chat_id = chat_id if chat_id is not None else from_user_id
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cbq-{update_id}",
            "from": {"id": from_user_id, "is_bot": False, "first_name": "Op"},
            "message": {
                "message_id": message_id,
                "date": 1764230400,
                "chat": {"id": chat_id, "type": "channel" if chat_id < 0 else "private"},
            },
            "chat_instance": "ci-1",
            "data": callback_data,
        },
    }


def edited_channel_post(
    chat_id: int,
    message_id: int,
    *,
    text: str | None = None,
    entities: list[dict[str, Any]] | None = None,
    photo_file_id: str | None = None,
    video_file_id: str | None = None,
    caption: str | None = None,
    caption_entities: list[dict[str, Any]] | None = None,
    media_group_id: str | None = None,
    update_id: int | None = None,
) -> dict[str, Any]:
    """The update the bot gets when a post in a channel it administers is edited: the
    whole post as it is now. A channel post has no sender: Telegram doesn't say who
    edited it."""
    message: dict[str, Any] = {
        "message_id": message_id,
        "date": 1764230400,
        "edit_date": 1764230460,
        "chat": {"id": chat_id, "type": "channel", "title": "Deals Staging"},
    }
    if text is not None:
        message["text"] = text
    if entities is not None:
        message["entities"] = entities
    if photo_file_id is not None:
        message["photo"] = [
            {"file_id": photo_file_id, "file_unique_id": "e", "width": 90, "height": 90}
        ]
    if video_file_id is not None:
        message["video"] = {"file_id": video_file_id, "file_unique_id": "ev", "duration": 5}
    if caption is not None:
        message["caption"] = caption
    if caption_entities is not None:
        message["caption_entities"] = caption_entities
    if media_group_id is not None:
        message["media_group_id"] = media_group_id
    return {
        "update_id": update_id if update_id is not None else next(_update_ids),
        "edited_channel_post": message,
    }


def forwarded_album(
    from_user_id: int,
    file_ids: list[str],
    *,
    media_group_id: str = "album-1",
    captions: dict[int, str] | None = None,
    caption_entities: dict[int, list[dict[str, Any]]] | None = None,
    first_message_id: int = 100,
) -> list[dict[str, Any]]:
    """The updates Telegram sends for a forwarded album of photos: one message per item,
    sharing a media group ID. `captions` maps an item's index to its caption (usually only
    the first has one)."""
    captions = captions or {}
    caption_entities = caption_entities or {}
    return [
        forwarded_post(
            from_user_id,
            photo_file_ids=[file_id],
            media_group_id=media_group_id,
            message_id=first_message_id + i,
            caption=captions.get(i),
            caption_entities=caption_entities.get(i),
        )
        for i, file_id in enumerate(file_ids)
    ]


def utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def entity(kind: str, text: str, part: str, **extra: Any) -> dict[str, Any]:
    """A `kind` entity over the first occurrence of `part` in `text`."""
    start = text.index(part)
    return {
        "type": kind,
        "offset": utf16_len(text[:start]),
        "length": utf16_len(part),
        **extra,
    }
