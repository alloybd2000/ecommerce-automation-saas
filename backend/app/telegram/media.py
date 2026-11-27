"""The media types a forwarded post may carry: the one place that lists them.

Each type is read from the incoming message's field of the same name and republished by
`file_id` with its Bot API send method, which takes the `file_id` in that same field.
Other kinds (stickers, voice notes, polls…) are not supported yet.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MediaType:
    send_method: str
    # Photos arrive as a list of sizes, smallest first; other media as one object.
    sized: bool = False


SUPPORTED_MEDIA: Mapping[str, MediaType] = {
    "photo": MediaType("sendPhoto", sized=True),
    "video": MediaType("sendVideo"),
    "animation": MediaType("sendAnimation"),
    "document": MediaType("sendDocument"),
    "audio": MediaType("sendAudio"),
}


@dataclass(frozen=True)
class Media:
    kind: str
    file_id: str


def find_media(message: dict[str, Any]) -> Media | None:
    """The supported media in a message, if any (the largest size for photos)."""
    for kind, media_type in SUPPORTED_MEDIA.items():
        if kind in message:
            item = message[kind][-1] if media_type.sized else message[kind]
            return Media(kind=kind, file_id=item["file_id"])
    return None
