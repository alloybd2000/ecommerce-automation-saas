"""A thin client for the Telegram Bot API methods the system uses."""

from typing import Any

import httpx


class TelegramError(Exception):
    def __init__(self, method: str, status_code: int, description: str) -> None:
        super().__init__(f"{method} failed ({status_code}): {description}")
        self.method = method
        self.status_code = status_code
        self.description = description


# Media kind → (Bot API send method, field holding the file_id).
MEDIA_METHODS: dict[str, tuple[str, str]] = {
    "photo": ("sendPhoto", "photo"),
    "video": ("sendVideo", "video"),
    "animation": ("sendAnimation", "animation"),
    "document": ("sendDocument", "document"),
    "audio": ("sendAudio", "audio"),
}


class TelegramClient:
    def __init__(self, http: httpx.AsyncClient, *, api_base: str, token: str) -> None:
        self._http = http
        self._base = f"{api_base}/bot{token}"

    async def send_message(
        self, chat_id: int, text: str, entities: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if entities:
            payload["entities"] = entities
        return await self._call("sendMessage", payload)

    async def send_media(
        self,
        chat_id: int,
        *,
        kind: str,
        file_id: str,
        caption: str | None = None,
        caption_entities: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        method, field = MEDIA_METHODS[kind]
        payload: dict[str, Any] = {"chat_id": chat_id, field: file_id}
        if caption:
            payload["caption"] = caption
        if caption_entities:
            payload["caption_entities"] = caption_entities
        return await self._call(method, payload)

    async def set_webhook(self, url: str, secret_token: str) -> dict[str, Any]:
        return await self._call(
            "setWebhook",
            {
                "url": url,
                "secret_token": secret_token,
                "allowed_updates": ["message", "callback_query"],
            },
        )

    async def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self._http.post(f"{self._base}/{method}", json=payload)
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code != 200 or not body.get("ok"):
            raise TelegramError(
                method, response.status_code, str(body.get("description", response.text))
            )
        result = body["result"]
        return result if isinstance(result, dict) else {"result": result}
