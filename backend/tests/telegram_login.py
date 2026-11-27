"""Telegram Login Widget data, signed the way Telegram signs it.

https://core.telegram.org/widgets/login#checking-authorization: the data-check-string is
every field except `hash`, as `key=value` lines sorted by key; the hash is its
HMAC-SHA256 keyed with SHA256(bot_token), in hex.
"""

import hashlib
import hmac
import time
from typing import Any


def signed_login(
    telegram_user_id: int,
    *,
    bot_token: str,
    first_name: str = "Op",
    last_name: str | None = None,
    username: str | None = None,
    auth_date: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": telegram_user_id,
        "first_name": first_name,
        "auth_date": auth_date if auth_date is not None else int(time.time()),
    }
    if last_name is not None:
        data["last_name"] = last_name
    if username is not None:
        data["username"] = username
    data.update(extra or {})
    check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
    secret = hashlib.sha256(bot_token.encode()).digest()
    data["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return data
