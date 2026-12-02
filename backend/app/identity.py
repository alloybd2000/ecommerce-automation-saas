"""Identity: which operator is this Telegram user? (ADR-0003, ADR-0004)"""

import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AccessRequest, AllowlistEntry, LoginIdentity, UsedTelegramLogin, User

TELEGRAM = "telegram"


def _telegram_identity(telegram_user_id: int) -> Select[uuid.UUID]:
    return select(LoginIdentity.user_id).where(
        LoginIdentity.provider == TELEGRAM,
        LoginIdentity.provider_user_id == str(telegram_user_id),
    )


async def resolve_operator(session: AsyncSession, telegram_user_id: int) -> uuid.UUID | None:
    """The operator's user ID, or None if this Telegram user is not an allowlisted operator."""
    return await session.scalar(
        _telegram_identity(telegram_user_id).join(
            AllowlistEntry, AllowlistEntry.telegram_user_id == telegram_user_id
        )
    )


async def telegram_user_id_of(session: AsyncSession, user_id: uuid.UUID) -> int | None:
    """The Telegram account an operator logs in with."""
    provider_user_id = await session.scalar(
        select(LoginIdentity.provider_user_id).where(
            LoginIdentity.user_id == user_id, LoginIdentity.provider == TELEGRAM
        )
    )
    return int(provider_user_id) if provider_user_id is not None else None


@dataclass(frozen=True)
class TelegramLogin:
    """A Telegram account proving who it is (via the portal's Login Widget)."""

    telegram_user_id: int
    display_name: str
    # Identifies this particular login: Telegram's signature over the data.
    hash: str
    # When the data stops being fresh enough to log in with.
    expires_at: datetime


# Telegram's clock and ours may differ slightly; data from further in the future is refused.
_CLOCK_SKEW_SECONDS = 60


def verify_telegram_login(
    data: dict[str, Any], *, bot_token: str, max_age_seconds: float
) -> TelegramLogin | None:
    """Check Login Widget data as Telegram specifies, or return None if it is not genuine
    or too old: https://core.telegram.org/widgets/login#checking-authorization"""
    received_hash = data.get("hash")
    if not isinstance(received_hash, str):
        return None
    fields = {key: value for key, value in data.items() if key != "hash"}
    # Telegram sends strings and integers only; any other JSON type has no agreed text
    # form to check the hash against (bool is excluded explicitly: it is an int in Python).
    if not all(
        isinstance(value, str) or (isinstance(value, int) and not isinstance(value, bool))
        for value in fields.values()
    ):
        return None
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hashlib.sha256(bot_token.encode()).digest()
    expected_hash = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        return None
    try:
        telegram_user_id = int(fields["id"])
        auth_date = int(fields["auth_date"])
    except (KeyError, TypeError, ValueError):
        return None
    age = time.time() - auth_date
    if age > max_age_seconds or age < -_CLOCK_SKEW_SECONDS:
        return None
    name = " ".join(str(fields[k]) for k in ("first_name", "last_name") if fields.get(k))
    return TelegramLogin(
        telegram_user_id=telegram_user_id,
        display_name=name or str(fields.get("username") or telegram_user_id),
        hash=received_hash,
        expires_at=datetime.fromtimestamp(auth_date + max_age_seconds, UTC),
    )


async def claim_login(session: AsyncSession, login: TelegramLogin) -> bool:
    """Use this login data once. False if it was already used (a replayed copy)."""
    # Forget data that has expired anyway; it would be refused as stale.
    await session.execute(
        delete(UsedTelegramLogin).where(UsedTelegramLogin.expires_at < func.now())
    )
    claimed = await session.scalar(
        insert(UsedTelegramLogin)
        .values(hash=login.hash, expires_at=login.expires_at)
        .on_conflict_do_nothing()
        .returning(UsedTelegramLogin.hash)
    )
    await session.commit()
    return claimed is not None


async def allowlist_telegram_user(session: AsyncSession, telegram_user_id: int) -> None:
    """Allow a Telegram account to log in. Idempotent. Answers its access request."""
    await session.execute(
        insert(AllowlistEntry).values(telegram_user_id=telegram_user_id).on_conflict_do_nothing()
    )
    await session.execute(
        delete(AccessRequest).where(AccessRequest.telegram_user_id == telegram_user_id)
    )
    await session.commit()


async def remove_from_allowlist(session: AsyncSession, telegram_user_id: int) -> None:
    """Stop a Telegram account from using the product: its portal sessions stop working
    and the bot ignores it. Its data is kept."""
    await session.execute(
        delete(AllowlistEntry).where(AllowlistEntry.telegram_user_id == telegram_user_id)
    )
    await session.commit()


async def log_in(session: AsyncSession, login: TelegramLogin) -> uuid.UUID | None:
    """The operator this login belongs to, created on their first login. None if the
    Telegram account is not allowlisted (new or returning)."""
    allowlisted = await session.scalar(
        select(AllowlistEntry.telegram_user_id).where(
            AllowlistEntry.telegram_user_id == login.telegram_user_id
        )
    )
    if allowlisted is None:
        return None
    existing = await session.scalar(_telegram_identity(login.telegram_user_id))
    if existing is not None:
        # Keep the name in step with the operator's Telegram profile.
        await session.execute(
            update(User).where(User.id == existing).values(display_name=login.display_name)
        )
        await session.commit()
        return existing
    user = User(display_name=login.display_name)
    session.add(user)
    await session.flush()
    session.add(
        LoginIdentity(
            user_id=user.id, provider=TELEGRAM, provider_user_id=str(login.telegram_user_id)
        )
    )
    await session.commit()
    return user.id
