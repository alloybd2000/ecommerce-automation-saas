"""Mtproto (app.listener.mtproto) through Telethon. The only module that imports it."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from telethon import TelegramClient, errors, events, functions, utils
from telethon.sessions import StringSession
from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl, PeerChannel

from app.listener.mtproto import (
    Account,
    ChannelPost,
    ChatKind,
    CodeSent,
    Dialog,
    ForwardOrigin,
    LoginRefused,
    MtprotoUnavailable,
    OnPost,
    PasswordNeeded,
    Refusal,
    SignedIn,
    TelegramUnreachable,
)

# Catch-up reads at most this many (the newest) missed messages per chat.
_HISTORY_LIMIT = 1000


@contextmanager
def _translated() -> Iterator[None]:
    """Telethon's errors as the seam's."""
    try:
        yield
    except errors.FloodWaitError as error:
        raise LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=error.seconds) from error
    except errors.RPCError as error:
        raise _refusal(error) from error
    except (OSError, TimeoutError, ConnectionError) as error:
        raise TelegramUnreachable(str(error) or "no answer in time") from error


@asynccontextmanager
async def _answered(within_seconds: float) -> AsyncIterator[None]:
    """Telethon's errors as the seam's, and no answer in time as TelegramUnreachable.
    Telethon's own timeout covers connecting only: a request on a connection that is up
    but no longer hears Telegram (its replies dropped after the clock jumped, say) would
    wait forever."""
    with _translated():
        async with asyncio.timeout(within_seconds):
            yield


class TelethonMtproto:
    def __init__(self, api_id: int | None, api_hash: str, *, timeout_seconds: float) -> None:
        self._api_id = api_id
        self._api_hash = api_hash
        self._timeout = timeout_seconds

    def _new(self, session: str, *, receive_updates: bool) -> Any:
        if not self._api_id or not self._api_hash:
            raise MtprotoUnavailable
        return TelegramClient(
            StringSession(session),
            self._api_id,
            self._api_hash,
            receive_updates=receive_updates,
            # A FloodWait is the caller's to wait out (or give up), not Telethon's.
            flood_sleep_threshold=0,
            timeout=self._timeout,
        )

    @asynccontextmanager
    async def _client(self, session: str) -> AsyncIterator[Any]:
        """A client for a few requests (logging in, out), within a time limit."""
        client = self._new(session, receive_updates=False)
        try:
            with _translated():
                async with asyncio.timeout(self._timeout * 2):
                    await client.connect()
                    yield client
        finally:
            await client.disconnect()

    @asynccontextmanager
    async def connect(self, session: str) -> AsyncIterator["_TelethonClient"]:
        client = self._new(session, receive_updates=True)
        try:
            with _translated():
                async with asyncio.timeout(self._timeout * 2):
                    await client.connect()
                    if not await client.is_user_authorized():
                        raise LoginRefused(Refusal.SESSION_ENDED)
                    # Fills Telethon's cache of chats, so numeric chat IDs resolve.
                    await client.get_dialogs()
            yield _TelethonClient(client, self._timeout)
        finally:
            await client.disconnect()

    async def send_code(self, phone: str) -> CodeSent:
        async with self._client("") as client:
            sent = await client.send_code_request(phone)
            return CodeSent(client.session.save(), sent.phone_code_hash)

    async def sign_in_with_code(
        self, session: str, phone: str, phone_code_hash: str, code: str
    ) -> SignedIn | PasswordNeeded:
        async with self._client(session) as client:
            try:
                user = await client.sign_in(phone, code, phone_code_hash=phone_code_hash)
            except errors.SessionPasswordNeededError:
                return PasswordNeeded(client.session.save())
            return SignedIn(client.session.save(), _account(user))

    async def sign_in_with_password(self, session: str, password: str) -> SignedIn:
        async with self._client(session) as client:
            user = await client.sign_in(password=password)
            return SignedIn(client.session.save(), _account(user))

    async def log_out(self, session: str) -> None:
        async with self._client(session) as client:
            await client.log_out()


class _TelethonClient:
    def __init__(self, client: Any, timeout_seconds: float) -> None:
        self._client = client
        self._timeout = timeout_seconds

    async def list_dialogs(self) -> list[Dialog]:
        async with _answered(self._timeout * 2):
            return [_dialog(dialog) async for dialog in self._client.iter_dialogs()]

    async def check(self) -> None:
        async with _answered(self._timeout):
            await self._client(functions.updates.GetStateRequest())

    async def listen(self, on_post: OnPost, on_ready: Callable[[], Awaitable[None]]) -> None:
        async def single(event: Any) -> None:
            if event.message.grouped_id is None:  # an album's parts come as one Album event
                await on_post(_post([event.message]))

        async def album(event: Any) -> None:
            await on_post(_post(list(event.messages)))

        def in_a_channel_or_group(event: Any) -> bool:
            return not event.is_private

        handlers = [
            (single, events.NewMessage(func=in_a_channel_or_group)),
            (album, events.Album(func=in_a_channel_or_group)),
        ]
        for handler, event in handlers:
            self._client.add_event_handler(handler, event)
        try:
            # Telethon runs the handlers by itself meanwhile: live posts keep coming.
            await on_ready()
            with _translated():
                await self._client.run_until_disconnected()
        finally:
            for handler, event in handlers:
                self._client.remove_event_handler(handler, event)

    async def history(self, chat_id: int, after_id: int) -> list[ChannelPost]:
        # Up to ten pages of a hundred messages.
        async with _answered(self._timeout * 4):
            # The newest missed messages matter most: read newest first, then in order.
            messages = [
                m
                async for m in self._client.iter_messages(
                    chat_id, min_id=after_id, limit=_HISTORY_LIMIT
                )
            ]
        messages.reverse()
        posts: list[ChannelPost] = []
        album: list[Any] = []
        for message in messages:
            if album and message.grouped_id != album[0].grouped_id:
                posts.append(_post(album))
                album = []
            if message.grouped_id is None:
                posts.append(_post([message]))
            else:
                album.append(message)
        if album:
            posts.append(_post(album))
        return posts

    async def latest_message_id(self, chat_id: int) -> int | None:
        async with _answered(self._timeout):
            latest = await self._client.get_messages(chat_id, limit=1)
        return latest[0].id if latest else None

    async def forward(
        self, from_chat_id: int, message_ids: Sequence[int], to: str | int
    ) -> list[int]:
        async with _answered(self._timeout):
            sent = await self._client.forward_messages(
                to, list(message_ids), from_peer=from_chat_id
            )
        return [m.id for m in (sent if isinstance(sent, list) else [sent]) if m is not None]

    async def delete_own(self, chat: str | int, message_ids: Sequence[int]) -> None:
        async with _answered(self._timeout):
            await self._client.delete_messages(chat, list(message_ids), revoke=False)


def _post(messages: list[Any]) -> ChannelPost:
    """A post as the seam has it: its links from visible URLs, links behind text and URL
    buttons, as the merchant adapters recognise them."""
    urls: list[str] = []
    for message in messages:
        for entity, text in message.get_entities_text():
            if isinstance(entity, MessageEntityUrl):
                urls.append(text)
            elif isinstance(entity, MessageEntityTextUrl):
                urls.append(entity.url)
        for row in message.buttons or []:
            urls += [button.url for button in row if getattr(button, "url", None)]
    first = messages[0]
    return ChannelPost(
        chat_id=first.chat_id,
        message_ids=tuple(m.id for m in messages),
        urls=tuple(urls),
        date=int(first.date.timestamp()),
        sender_id=first.sender_id,
        via_bot_id=first.via_bot_id,
        forwarded_from=_forwarded_from(messages),
    )


def _forwarded_from(messages: list[Any]) -> ForwardOrigin | None:
    """A forwarded post's origin from its MessageFwdHeader: a channel post (from_id a
    channel, with channel_post), as the Bot API's "channel" origin; otherwise its date."""
    headers = [m.fwd_from for m in messages if m.fwd_from is not None]
    if not headers:
        return None
    first = headers[0]
    date = int(first.date.timestamp())
    if isinstance(first.from_id, PeerChannel) and first.channel_post is not None:
        return ForwardOrigin(
            date,
            utils.get_peer_id(first.from_id),
            tuple(h.channel_post for h in headers if h.channel_post is not None),
        )
    return ForwardOrigin(date)


def _account(user: Any) -> Account:
    name = " ".join(part for part in (user.first_name, user.last_name) if part)
    return Account(user.id, name or str(user.id), user.username)


def _dialog(dialog: Any) -> Dialog:
    # A supergroup is both a channel and a group to Telethon: a group here.
    if dialog.is_group:
        kind = ChatKind.GROUP
    elif dialog.is_channel:
        kind = ChatKind.CHANNEL
    else:
        kind = ChatKind.PRIVATE
    # Telethon's dialog ID is the "marked" peer ID: the Bot API's chat ID.
    return Dialog(
        dialog.id,
        dialog.name or str(dialog.id),
        getattr(dialog.entity, "username", None),
        kind,
        is_owner=bool(getattr(dialog.entity, "creator", False)),
    )


def _refusal(error: Exception) -> LoginRefused:
    match error:
        case (
            errors.AuthKeyUnregisteredError()
            | errors.SessionRevokedError()
            | errors.SessionExpiredError()
            | errors.UserDeactivatedError()
            | errors.UserDeactivatedBanError()
            | errors.AuthKeyDuplicatedError()
        ):
            return LoginRefused(Refusal.SESSION_ENDED)
        case errors.PhoneNumberInvalidError():
            return LoginRefused(Refusal.PHONE_INVALID)
        case errors.PhoneNumberBannedError():
            return LoginRefused(Refusal.PHONE_BANNED)
        case errors.PhoneNumberUnoccupiedError():
            return LoginRefused(Refusal.NO_ACCOUNT)
        case errors.PhoneCodeInvalidError() | errors.PhoneCodeEmptyError():
            return LoginRefused(Refusal.WRONG_CODE)
        case errors.PhoneCodeExpiredError():
            return LoginRefused(Refusal.CODE_EXPIRED)
        case errors.PasswordHashInvalidError():
            return LoginRefused(Refusal.WRONG_PASSWORD)
        case errors.PhoneNumberFloodError():
            return LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=24 * 60 * 60)
        case _:
            return LoginRefused(Refusal.OTHER, detail=getattr(error, "message", str(error)))
