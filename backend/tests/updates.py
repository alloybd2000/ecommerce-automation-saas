"""Builders for Telegram updates as the webhook receives them."""

import itertools
from typing import Any

_update_ids = itertools.count(500_000)


def forwarded_post(
    from_user_id: int,
    *,
    text: str | None = None,
    entities: list[dict[str, Any]] | None = None,
    photo_file_ids: list[str] | None = None,
    caption: str | None = None,
    caption_entities: list[dict[str, Any]] | None = None,
    update_id: int | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "message_id": 42,
        "date": 1764230400,
        "chat": {"id": from_user_id, "type": "private", "first_name": "Op"},
        "from": {"id": from_user_id, "is_bot": False, "first_name": "Op"},
        "forward_origin": {
            "type": "channel",
            "chat": {"id": -1001234567890, "type": "channel", "title": "Deals Master"},
            "message_id": 77,
            "date": 1764230000,
        },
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
    """An inline button pressed under a bot message in the private chat `chat_id`
    (the presser's own chat unless given)."""
    update_id = update_id if update_id is not None else next(_update_ids)
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cbq-{update_id}",
            "from": {"id": from_user_id, "is_bot": False, "first_name": "Op"},
            "message": {
                "message_id": message_id,
                "date": 1764230400,
                "chat": {"id": chat_id if chat_id is not None else from_user_id, "type": "private"},
            },
            "chat_instance": "ci-1",
            "data": callback_data,
        },
    }
