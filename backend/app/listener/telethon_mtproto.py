"""Mtproto (app.listener.mtproto) through Telethon. The only module that imports it."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from telethon import TelegramClient, errors
from telethon.sessions import StringSession

from app.listener.mtproto import (
    Account,
    ChatKind,
    CodeSent,
    Dialog,
    LoginRefused,
    MtprotoUnavailable,
    PasswordNeeded,
    Refusal,
    SignedIn,
    TelegramUnreachable,
)


class TelethonMtproto:
    def __init__(self, api_id: int | None, api_hash: str, *, timeout_seconds: float) -> None:
        self._api_id = api_id
        self._api_hash = api_hash
        self._timeout = timeout_seconds

    @asynccontextmanager
    async def _client(self, session: str) -> AsyncIterator[Any]:
        if not self._api_id or not self._api_hash:
            raise MtprotoUnavailable
        client = TelegramClient(
            StringSession(session),
            self._api_id,
            self._api_hash,
            # Only requests here, no updates; and a FloodWait is the operator's to wait
            # out, not this web request's.
            receive_updates=False,
            flood_sleep_threshold=0,
            timeout=self._timeout,
        )
        try:
            async with asyncio.timeout(self._timeout * 2):
                await client.connect()
                yield client
        except errors.FloodWaitError as error:
            raise LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=error.seconds) from error
        except errors.RPCError as error:
            raise _refusal(error) from error
        except (OSError, TimeoutError, ConnectionError) as error:
            raise TelegramUnreachable(str(error)) from error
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

    async def list_dialogs(self, session: str) -> list[Dialog]:
        async with self._client(session) as client:
            if not await client.is_user_authorized():
                raise LoginRefused(Refusal.SESSION_ENDED)
            return [_dialog(dialog) async for dialog in client.iter_dialogs()]

    async def log_out(self, session: str) -> None:
        async with self._client(session) as client:
            await client.log_out()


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
        dialog.id, dialog.name or str(dialog.id), getattr(dialog.entity, "username", None), kind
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
