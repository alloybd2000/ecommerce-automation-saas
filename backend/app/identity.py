"""Identity: which operator is this Telegram user? (ADR-0003, ADR-0004)"""

import uuid

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AllowlistEntry, LoginIdentity, User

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


async def add_operator(
    session: AsyncSession, *, telegram_user_id: int, display_name: str
) -> uuid.UUID:
    """Allowlist a Telegram user and give them an operator account. Idempotent."""
    await session.execute(
        insert(AllowlistEntry).values(telegram_user_id=telegram_user_id).on_conflict_do_nothing()
    )
    existing = await session.scalar(_telegram_identity(telegram_user_id))
    if existing is not None:
        await session.commit()
        return existing
    user = User(display_name=display_name)
    session.add(user)
    await session.flush()
    session.add(
        LoginIdentity(user_id=user.id, provider=TELEGRAM, provider_user_id=str(telegram_user_id))
    )
    await session.commit()
    return user.id
