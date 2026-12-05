"""A fake Telegram Bot API, installed at the outbound HTTP layer with respx.

Tests assert on what reached Telegram, never on how the app got there.
"""

import asyncio
import itertools
import json
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable, Iterator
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
    # The ID of the message it created, for send methods Telegram accepted.
    message_id: int | None = None
    # When it arrived (time.monotonic()).
    at: float = field(default_factory=time.monotonic)


class ProcessCrash(BaseException):
    """The process dies mid-request (a BaseException, so no handler in the app catches it)."""


@dataclass(frozen=True)
class _Failure:
    status: int | None  # None: the connection fails before Telegram answers.
    description: str = ""
    retry_after: int | None = None


@dataclass
class FakeChannel:
    chat_id: int
    title: str
    username: str | None
    type: str = "channel"
    # Telegram user ID -> ChatMember object (without "user"); absent means "left".
    members: dict[int, dict[str, Any]] = field(default_factory=dict)


@dataclass
class FakeTelegram:
    api_base: str
    token: str
    requests: list[SentRequest] = field(default_factory=list)
    _message_ids: Iterator[int] = field(default_factory=lambda: itertools.count(1000))
    _failures: defaultdict[str, deque[_Failure]] = field(default_factory=lambda: defaultdict(deque))
    _arrived: asyncio.Condition = field(default_factory=asyncio.Condition)
    _crash_after: set[str] = field(default_factory=set)
    _time_out_after: set[str] = field(default_factory=set)
    _broken: defaultdict[str, int] = field(default_factory=lambda: defaultdict(int))
    _while_next: dict[str, Callable[[], Awaitable[None]]] = field(default_factory=dict)
    channels: dict[int, FakeChannel] = field(default_factory=dict)
    # (chat ID, message ID) of messages the bot deleted.
    deleted: set[tuple[int, int]] = field(default_factory=set)

    @property
    def bot_id(self) -> int:
        return int(self.token.split(":", 1)[0])

    def add_channel(
        self, chat_id: int, *, title: str, username: str | None = None, type: str = "channel"
    ) -> None:
        """A Telegram chat (a channel unless `type` says otherwise) that exists. Without a
        username it is private. Nobody is a member until `set_member`."""
        self.channels[chat_id] = FakeChannel(chat_id, title, username, type)

    def set_member(
        self, chat_id: int, user_id: int, status: str, *, can_post_messages: bool = True
    ) -> None:
        """Make `user_id` a member of the channel: "creator", "administrator", "member",
        "left" or "kicked". Administrators post only with `can_post_messages`."""
        member: dict[str, Any] = {"status": status}
        if status == "administrator":
            member["can_post_messages"] = can_post_messages
        self.channels[chat_id].members[user_id] = member

    def delete_channel(self, chat_id: int) -> None:
        del self.channels[chat_id]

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

    def crash_after_next(self, method: str) -> None:
        """Accept the next `method` request, then crash the process before the app hears
        back: the post went out, but the app never learns it did."""
        self._crash_after.add(method)

    def time_out_after_next(self, method: str) -> None:
        """Accept the next `method` request, but let the answer time out: the post went
        out, and the app cannot tell whether it did."""
        self._time_out_after.add(method)

    def break_next(self, method: str, *, times: int = 1) -> None:
        """Make the next `times` `method` requests raise an unexpected (non-HTTP) error,
        like a bug in the app or a library."""
        self._broken[method] += times

    def while_next(self, method: str, action: Callable[[], Awaitable[None]]) -> None:
        """Run `action` when the next `method` request arrives, before it is answered:
        something happening at the same moment as that call."""
        self._while_next[method] = action

    async def wait_for(self, method: str) -> list[dict[str, Any]]:
        """Wait until at least one `method` request has been delivered."""
        async with self._arrived:
            await self._arrived.wait_for(lambda: bool(self.calls(method)))
        return self.calls(method)

    def calls(self, method: str) -> list[dict[str, Any]]:
        """Payloads of the `method` requests Telegram accepted."""
        return [r.payload for r in self.requests if r.method == method and r.delivered]

    def review_summaries(self) -> list[SentRequest]:
        """Messages the bot sent with review buttons (inline buttons carrying callback data)."""
        return [r for r in self.requests if r.delivered and _has_callback_buttons(r.payload)]

    def posts(self, method: str) -> list[dict[str, Any]]:
        """Payloads of accepted `method` requests, leaving out review summaries and
        messages the bot deleted again."""
        return [
            r.payload
            for r in self.requests
            if r.method == method
            and r.delivered
            and not _has_callback_buttons(r.payload)
            and (r.payload.get("chat_id"), r.message_id) not in self.deleted
        ]

    def attempts(self, method: str) -> int:
        """How many `method` requests arrived, accepted or not."""
        return sum(1 for r in self.requests if r.method == method)

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        payload = json.loads(request.content) if request.content else {}
        if (action := self._while_next.pop(method, None)) is not None:
            await action()
        if self._broken[method]:
            self._broken[method] -= 1
            self.requests.append(SentRequest(method, payload, delivered=False))
            raise RuntimeError(f"unexpected error in {method}")
        failure = self._failures[method].popleft() if self._failures[method] else None
        sent = SentRequest(method, payload, delivered=failure is None)
        self.requests.append(sent)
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

        if method in ("getChat", "getChatMember"):
            return self._chat_method(method, payload)
        if method == "answerCallbackQuery":
            return httpx.Response(200, json={"ok": True, "result": True})
        if method == "deleteMessage":
            self.deleted.add((payload["chat_id"], payload["message_id"]))
            return httpx.Response(200, json={"ok": True, "result": True})

        sent.message_id = (
            payload["message_id"] if method.startswith("edit") else next(self._message_ids)
        )
        if method in self._crash_after:
            self._crash_after.discard(method)
            raise ProcessCrash(method)
        if method in self._time_out_after:
            self._time_out_after.discard(method)
            raise httpx.ReadTimeout("timed out waiting for Telegram", request=request)
        if method == "sendMediaGroup":
            messages = [
                {
                    "message_id": sent.message_id if i == 0 else next(self._message_ids),
                    "date": 1764230400,
                    "chat": self._chat(payload.get("chat_id")),
                }
                for i in range(len(payload["media"]))
            ]
            return httpx.Response(200, json={"ok": True, "result": messages})
        result = {
            "message_id": sent.message_id,
            "date": 1764230400,
            "chat": self._chat(payload.get("chat_id")),
        }
        return httpx.Response(200, json={"ok": True, "result": result})

    def _chat(self, chat_id: Any) -> dict[str, Any]:
        """The chat of a message the bot sent: one of the channels, or a private chat."""
        channel = self.channels.get(chat_id) if isinstance(chat_id, int) else None
        return {"id": chat_id, "type": channel.type if channel else "private"}

    def _find_channel(self, chat_id: int | str) -> FakeChannel | None:
        if isinstance(chat_id, str) and chat_id.startswith("@"):
            return next(
                (c for c in self.channels.values() if c.username == chat_id[1:]),
                None,
            )
        return self.channels.get(int(chat_id))

    def _chat_method(self, method: str, payload: dict[str, Any]) -> httpx.Response:
        # As Telegram answers: a chat the bot cannot see (missing, or private without the
        # bot in it) is "not found", and only an administrator bot may look at members.
        channel = self._find_channel(payload["chat_id"])
        bot = channel.members.get(self.bot_id, {"status": "left"}) if channel else {}
        if channel is None or (channel.username is None and bot["status"] == "left"):
            return _error(400, "Bad Request: chat not found")
        if bot["status"] == "kicked":
            return _error(403, "Forbidden: bot was kicked from the channel chat")
        if method == "getChat":
            chat: dict[str, Any] = {
                "id": channel.chat_id,
                "type": channel.type,
                "title": channel.title,
            }
            if channel.username:
                chat["username"] = channel.username
            return httpx.Response(200, json={"ok": True, "result": chat})
        user_id = int(payload["user_id"])
        if user_id != self.bot_id and bot["status"] not in ("creator", "administrator"):
            return _error(400, "Bad Request: member list is inaccessible")
        member = channel.members.get(user_id, {"status": "left"})
        result = {**member, "user": {"id": user_id, "is_bot": user_id == self.bot_id}}
        return httpx.Response(200, json={"ok": True, "result": result})


def _error(status: int, description: str) -> httpx.Response:
    return httpx.Response(
        status, json={"ok": False, "error_code": status, "description": description}
    )


def _has_callback_buttons(payload: dict[str, Any]) -> bool:
    rows = (payload.get("reply_markup") or {}).get("inline_keyboard") or []
    return any("callback_data" in button for row in rows for button in row)
