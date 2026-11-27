"""A fake Telegram Bot API, installed at the outbound HTTP layer with respx.

Tests assert on what reached Telegram, never on how the app got there.
"""

import asyncio
import itertools
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import respx


@dataclass
class SentRequest:
    method: str
    payload: dict[str, Any]


@dataclass
class FakeTelegram:
    api_base: str
    token: str
    requests: list[SentRequest] = field(default_factory=list)
    _message_ids: Iterator[int] = field(default_factory=lambda: itertools.count(1000))

    def install(self, router: respx.MockRouter) -> None:
        router.route(url__startswith=f"{self.api_base}/bot{self.token}/").mock(
            side_effect=self._handle
        )

    _arrived: asyncio.Condition = field(default_factory=asyncio.Condition)

    async def wait_for(self, method: str) -> list[dict[str, Any]]:
        """Wait until at least one request for `method` has arrived."""
        async with self._arrived:
            await self._arrived.wait_for(lambda: bool(self.calls(method)))
        return self.calls(method)

    def calls(self, method: str) -> list[dict[str, Any]]:
        return [r.payload for r in self.requests if r.method == method]

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        payload = json.loads(request.content) if request.content else {}
        self.requests.append(SentRequest(method, payload))
        async with self._arrived:
            self._arrived.notify_all()
        result = {
            "message_id": next(self._message_ids),
            "date": 1764230400,
            "chat": {"id": payload.get("chat_id"), "type": "private"},
        }
        return httpx.Response(200, json={"ok": True, "result": result})
