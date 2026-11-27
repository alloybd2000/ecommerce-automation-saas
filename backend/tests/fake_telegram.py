"""A fake Telegram Bot API, installed at the outbound HTTP layer with respx.

Tests assert on what reached Telegram, never on how the app got there.
"""

import asyncio
import itertools
import json
from collections import defaultdict, deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import respx


@dataclass
class SentRequest:
    method: str
    payload: dict[str, Any]
    # False when the fake answered with an error instead of accepting the request.
    delivered: bool


@dataclass(frozen=True)
class _Failure:
    status: int | None  # None: the connection fails before Telegram answers.
    description: str = ""
    retry_after: int | None = None


@dataclass
class FakeTelegram:
    api_base: str
    token: str
    requests: list[SentRequest] = field(default_factory=list)
    _message_ids: Iterator[int] = field(default_factory=lambda: itertools.count(1000))
    _failures: defaultdict[str, deque[_Failure]] = field(default_factory=lambda: defaultdict(deque))
    _arrived: asyncio.Condition = field(default_factory=asyncio.Condition)

    def install(self, router: respx.MockRouter) -> None:
        router.route(url__startswith=f"{self.api_base}/bot{self.token}/").mock(
            side_effect=self._handle
        )

    def fail_next(
        self, method: str, *, status: int, description: str, retry_after: int | None = None
    ) -> None:
        """Answer the next `method` request with a Telegram error."""
        self._failures[method].append(_Failure(status, description, retry_after))

    def drop_next_connection(self, method: str) -> None:
        """Fail the next `method` request with a network error."""
        self._failures[method].append(_Failure(status=None))

    async def wait_for(self, method: str) -> list[dict[str, Any]]:
        """Wait until at least one `method` request has been delivered."""
        async with self._arrived:
            await self._arrived.wait_for(lambda: bool(self.calls(method)))
        return self.calls(method)

    def calls(self, method: str) -> list[dict[str, Any]]:
        """Payloads of the `method` requests Telegram accepted."""
        return [r.payload for r in self.requests if r.method == method and r.delivered]

    def attempts(self, method: str) -> int:
        """How many `method` requests arrived, accepted or not."""
        return sum(1 for r in self.requests if r.method == method)

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        payload = json.loads(request.content) if request.content else {}
        failure = self._failures[method].popleft() if self._failures[method] else None
        self.requests.append(SentRequest(method, payload, delivered=failure is None))
        async with self._arrived:
            self._arrived.notify_all()

        if failure is not None:
            if failure.status is None:
                raise httpx.ConnectError("connection refused", request=request)
            body: dict[str, Any] = {
                "ok": False,
                "error_code": failure.status,
                "description": failure.description,
            }
            if failure.retry_after is not None:
                body["parameters"] = {"retry_after": failure.retry_after}
            return httpx.Response(failure.status, json=body)

        result = {
            "message_id": next(self._message_ids),
            "date": 1764230400,
            "chat": {"id": payload.get("chat_id"), "type": "private"},
        }
        return httpx.Response(200, json={"ok": True, "result": result})
