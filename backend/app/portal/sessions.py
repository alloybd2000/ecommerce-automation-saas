"""Portal sessions: an opaque random token in an HTTP-only cookie, looked up server-side."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PortalSession, User


@dataclass(frozen=True)
class Session:
    user_id: uuid.UUID
    display_name: str
    csrf_token: str


@dataclass(frozen=True)
class NewSession:
    token: str
    session: Session


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start_session(db: AsyncSession, *, user_id: uuid.UUID, lifetime: timedelta) -> NewSession:
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    db.add(
        PortalSession(
            token_hash=_hash(token),
            user_id=user_id,
            csrf_token=csrf_token,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    display_name = await db.scalar(select(User.display_name).where(User.id == user_id))
    await db.commit()
    return NewSession(token, Session(user_id, display_name or "", csrf_token))


async def find_session(db: AsyncSession, token: str) -> Session | None:
    row = (
        await db.execute(
            select(PortalSession.user_id, PortalSession.csrf_token, User.display_name)
            .join(User, User.id == PortalSession.user_id)
            .where(
                PortalSession.token_hash == _hash(token),
                PortalSession.expires_at > datetime.now(UTC),
            )
        )
    ).one_or_none()
    if row is None:
        return None
    return Session(row.user_id, row.display_name, row.csrf_token)


async def end_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(PortalSession).where(PortalSession.token_hash == _hash(token)))
    await db.commit()
