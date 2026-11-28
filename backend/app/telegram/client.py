"""A thin client for the Telegram Bot API methods the system uses."""

from typing import Any

import httpx

from app.telegram.media import SUPPORTED_MEDIA


class TelegramError(Exception):
    """A Bot API call that failed: Telegram refused it, or it never got an answer."""

    def __init__(
        self,
        method: str,
        status_code: int | None,
        description: str,
        *,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(f"{method} failed ({status_code or 'network'}): {description}")
        self.method = method
        # None when the request failed at the network level.
        self.status_code = status_code
        self.description = description
        # Seconds Telegram asks to wait before trying again (429 responses).
        self.retry_after = retry_after

    @property
    def is_transient(self) -> bool:
        """Network errors, rate limits, and Telegram server errors may succeed on retry.
        Anything else (bad request, bot blocked or removed) will fail again."""
        return self.status_code is None or self.status_code == 429 or self.status_code >= 500


class TelegramClient:
    def __init__(self, http: httpx.AsyncClient, *, api_base: str, token: str) -> None:
        self._http = http
        self._base = f"{api_base}/bot{token}"
        # A bot token starts with the bot's own Telegram user ID.
        self.bot_id = int(token.split(":", 1)[0])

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
        payload: dict[str, Any] = {"chat_id": chat_id, kind: file_id}
        if caption:
            payload["caption"] = caption
        if caption_entities:
            payload["caption_entities"] = caption_entities
        return await self._call(SUPPORTED_MEDIA[kind].send_method, payload)

    async def get_chat(self, chat_id: int | str) -> dict[str, Any]:
        """`chat_id` is a numeric ID or a public "@username"."""
        return await self._call("getChat", {"chat_id": chat_id})

    async def get_chat_member(self, chat_id: int, user_id: int) -> dict[str, Any]:
        return await self._call("getChatMember", {"chat_id": chat_id, "user_id": user_id})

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
        try:
            response = await self._http.post(f"{self._base}/{method}", json=payload)
        except httpx.TransportError as exc:
            raise TelegramError(method, None, repr(exc)) from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code != 200 or not body.get("ok"):
            retry_after = (body.get("parameters") or {}).get("retry_after")
            raise TelegramError(
                method,
                response.status_code,
                str(body.get("description", response.text)),
                retry_after=float(retry_after) if retry_after is not None else None,
            )
        result = body["result"]
        return result if isinstance(result, dict) else {"result": result}
