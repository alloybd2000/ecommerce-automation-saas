"""A fake of Telegram's user-account API behind the Mtproto seam (app.listener.mtproto).

It knows some accounts (phone, Telegram ID, name, maybe a 2FA password), issues login codes
and session strings, and records which sessions were logged out. Session strings look like
secrets, so tests can check they never leave the server.
"""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.listener.mtproto import (
    Account,
    CodeSent,
    LoginRefused,
    MtprotoUnavailable,
    PasswordNeeded,
    Refusal,
    SignedIn,
    TelegramUnreachable,
)


@dataclass
class FakeAccount:
    phone: str
    account: Account
    password: str | None = None


@dataclass
class _Session:
    phone: str
    phone_code_hash: str
    code: str
    awaiting_password: bool = False
    signed_in: bool = False
    logged_out: bool = False


@dataclass
class FakeMtproto:
    accounts: dict[str, FakeAccount] = field(default_factory=dict)
    sessions: dict[str, _Session] = field(default_factory=dict)
    logged_out: list[str] = field(default_factory=list)
    # The next calls fail like this (once each).
    next_refusals: list[LoginRefused] = field(default_factory=list)
    unreachable: bool = False
    configured: bool = True
    _ids: Iterator[int] = field(default_factory=lambda: itertools.count(1))

    def add_account(
        self,
        phone: str,
        telegram_user_id: int,
        name: str,
        *,
        username: str | None = None,
        password: str | None = None,
    ) -> Account:
        account = Account(telegram_user_id, name, username)
        self.accounts[phone] = FakeAccount(phone, account, password)
        return account

    def code_for(self, phone: str) -> str:
        """The latest login code sent to the phone (what the operator reads in Telegram)."""
        return [s.code for s in self.sessions.values() if s.phone == phone][-1]

    def expire_codes(self) -> None:
        for session in self.sessions.values():
            session.code = "expired"

    def signed_in_sessions(self) -> list[str]:
        return [key for key, s in self.sessions.items() if s.signed_in and not s.logged_out]

    def _new_session(self, state: _Session) -> str:
        key = f"SESSION-SECRET-{next(self._ids):04d}-c2VjcmV0"
        self.sessions[key] = state
        return key

    def _call(self) -> None:
        if not self.configured:
            raise MtprotoUnavailable
        if self.unreachable:
            raise TelegramUnreachable("connection refused")
        if self.next_refusals:
            raise self.next_refusals.pop(0)

    async def send_code(self, phone: str) -> CodeSent:
        self._call()
        if phone not in self.accounts:
            raise LoginRefused(Refusal.NO_ACCOUNT)
        n = next(self._ids)
        state = _Session(phone, phone_code_hash=f"hash-{n}", code=f"{10000 + n}")
        return CodeSent(self._new_session(state), state.phone_code_hash)

    async def sign_in_with_code(
        self, session: str, phone: str, phone_code_hash: str, code: str
    ) -> SignedIn | PasswordNeeded:
        self._call()
        state = self.sessions[session]
        assert (state.phone, state.phone_code_hash) == (phone, phone_code_hash)
        if state.code == "expired":
            raise LoginRefused(Refusal.CODE_EXPIRED)
        if code != state.code:
            raise LoginRefused(Refusal.WRONG_CODE)
        account = self.accounts[phone]
        # Telegram's session string changes as the login moves on.
        del self.sessions[session]
        if account.password is not None:
            state.awaiting_password = True
            return PasswordNeeded(self._new_session(state))
        state.signed_in = True
        return SignedIn(self._new_session(state), account.account)

    async def sign_in_with_password(self, session: str, password: str) -> SignedIn:
        self._call()
        state = self.sessions[session]
        assert state.awaiting_password
        account = self.accounts[state.phone]
        if password != account.password:
            raise LoginRefused(Refusal.WRONG_PASSWORD)
        state.awaiting_password = False
        state.signed_in = True
        return SignedIn(session, account.account)

    async def log_out(self, session: str) -> None:
        self._call()
        self.sessions[session].logged_out = True
        self.logged_out.append(session)
