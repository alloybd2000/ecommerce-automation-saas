"""The seam between the listener and Telegram's user-account API (MTProto).

Everything the system does as an operator's Telegram account goes through `Mtproto`. The
real implementation (app.listener.telethon_mtproto) wraps Telethon; tests use a fake
(tests/fake_mtproto.py). A session is the Telethon session string: whoever holds it holds
the account, so callers seal it with the vault and never show it.

Each call opens a client for one session and closes it again, so web requests stay
stateless: logging in takes several requests, and the half-logged-in session travels
between them as a string.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


@dataclass(frozen=True)
class Account:
    """The Telegram account a session is logged in as."""

    telegram_user_id: int
    display_name: str
    username: str | None


class ChatKind(StrEnum):
    CHANNEL = "channel"
    # Basic groups and supergroups.
    GROUP = "group"
    # Private chats with people and bots.
    PRIVATE = "private"


@dataclass(frozen=True)
class Dialog:
    """A chat the account is in. `chat_id` is in the Bot API's form (-100… for channels
    and supergroups), so it compares with destination channels' chat IDs."""

    chat_id: int
    title: str
    username: str | None
    kind: ChatKind


@dataclass(frozen=True)
class CodeSent:
    """Telegram sent a login code. `session` must be used for the next step."""

    session: str
    phone_code_hash: str


@dataclass(frozen=True)
class SignedIn:
    session: str
    account: Account


@dataclass(frozen=True)
class PasswordNeeded:
    """The code was right, and the account has a 2FA password. `session` must be used
    for the password step."""

    session: str


class Refusal(StrEnum):
    PHONE_INVALID = "phone_invalid"
    PHONE_BANNED = "phone_banned"
    NO_ACCOUNT = "no_account"
    WRONG_CODE = "wrong_code"
    CODE_EXPIRED = "code_expired"
    WRONG_PASSWORD = "wrong_password"
    FLOOD_WAIT = "flood_wait"
    # The session no longer works: logged out from another device, revoked, or the
    # account deactivated or banned.
    SESSION_ENDED = "session_ended"
    OTHER = "other"


_REASONS = {
    Refusal.PHONE_INVALID: (
        "Telegram doesn't accept that phone number. Use the international format, "
        "like +8801XXXXXXXXX."
    ),
    Refusal.PHONE_BANNED: "Telegram has banned this phone number.",
    Refusal.NO_ACCOUNT: "No Telegram account uses this phone number.",
    Refusal.WRONG_CODE: "That code is wrong. Enter the latest code Telegram sent you.",
    Refusal.CODE_EXPIRED: "That code has expired. Enter your phone number again for a new one.",
    Refusal.WRONG_PASSWORD: "That 2FA password is wrong.",
    Refusal.SESSION_ENDED: (
        "Telegram ended this account's session (logged out, revoked or banned). "
        "Log in again to reconnect."
    ),
}


class LoginRefused(Exception):
    """Telegram refused a login step, or a call with a session that no longer works
    (SESSION_ENDED). `reason` is written for the operator."""

    def __init__(self, refusal: Refusal, *, wait_seconds: int = 0, detail: str = "") -> None:
        self.refusal = refusal
        if refusal is Refusal.FLOOD_WAIT:
            reason = f"Telegram asks to wait {wait_seconds} s before trying again."
        elif refusal is Refusal.OTHER:
            reason = f"Telegram refused: {detail or 'unknown error'}."
        else:
            reason = _REASONS[refusal]
        super().__init__(reason)
        self.reason = reason

    @property
    def must_restart(self) -> bool:
        """The login can't go on: it has to start again from the phone number."""
        return self.refusal is Refusal.CODE_EXPIRED


class TelegramUnreachable(Exception):
    """Telegram could not be reached (network, timeout). Trying again may work."""


class MtprotoUnavailable(Exception):
    """The server has no Telegram application ID and hash, so it can't log in as anyone."""


class Mtproto(Protocol):
    async def send_code(self, phone: str) -> CodeSent:
        """Ask Telegram to send a login code to the account with this phone number."""
        ...

    async def sign_in_with_code(
        self, session: str, phone: str, phone_code_hash: str, code: str
    ) -> SignedIn | PasswordNeeded: ...

    async def sign_in_with_password(self, session: str, password: str) -> SignedIn: ...

    async def list_dialogs(self, session: str) -> list[Dialog]:
        """Every chat the account is in."""
        ...

    async def log_out(self, session: str) -> None:
        """End the session on Telegram, so the string no longer works anywhere."""
        ...
