"""Publishing settings: per operator, with defaults until they change one. Holds the
approval modes: whether a clean draft publishes at once, or waits for review."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AutoPublishEvent, ListenedChannel, PublishingSettings, User


class ApprovalMode(StrEnum):
    MANUAL = "manual"
    # A clean draft (no failed links, within Telegram's limits) publishes at once.
    AUTO_WHEN_CLEAN = "auto_when_clean"


DEFAULT_AUTO_PUBLISH_LIMIT = 200
DEFAULT_DUPLICATE_WINDOW_HOURS = 24


@dataclass(frozen=True)
class SettingsView:
    manual_forward_approval_mode: ApprovalMode = ApprovalMode.MANUAL
    catch_up_minutes: int = 30
    # Per rolling hour; None for no limit.
    auto_publish_limit: int | None = DEFAULT_AUTO_PUBLISH_LIMIT
    # The duplicate window (ADR-0008); None switches the check off.
    duplicate_window_hours: int | None = DEFAULT_DUPLICATE_WINDOW_HOURS


class _Unchanged:
    """An update leaving a setting as it is (None means "no limit" for the limit, and
    "off" for the duplicate window)."""


UNCHANGED = _Unchanged()


async def view(db: AsyncSession, user_id: uuid.UUID) -> SettingsView:
    row = await db.get(PublishingSettings, user_id, populate_existing=True)
    if row is None:
        return SettingsView()
    return SettingsView(
        ApprovalMode(row.manual_forward_approval_mode),
        row.catch_up_minutes,
        row.auto_publish_limit,
        row.duplicate_window_hours,
    )


async def update(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    manual_forward_approval_mode: ApprovalMode | None = None,
    catch_up_minutes: int | None = None,
    auto_publish_limit: int | None | _Unchanged = UNCHANGED,
    duplicate_window_hours: int | None | _Unchanged = UNCHANGED,
) -> SettingsView:
    changes: dict[str, object] = {}
    if not isinstance(duplicate_window_hours, _Unchanged):
        changes["duplicate_window_hours"] = duplicate_window_hours
    if not isinstance(auto_publish_limit, _Unchanged):
        changes["auto_publish_limit"] = auto_publish_limit
    if manual_forward_approval_mode is not None:
        changes["manual_forward_approval_mode"] = manual_forward_approval_mode.value
    if catch_up_minutes is not None:
        changes["catch_up_minutes"] = catch_up_minutes
    if changes:
        await db.execute(
            insert(PublishingSettings)
            .values(user_id=user_id, **changes)
            .on_conflict_do_update(index_elements=[PublishingSettings.user_id], set_=changes)
        )
        await db.commit()
    return await view(db, user_id)


async def approval_mode_for(
    db: AsyncSession, user_id: uuid.UUID, listened_channel_id: uuid.UUID | None
) -> ApprovalMode:
    """The approval mode a new draft takes: its listened channel's, or the operator's
    manual-forward mode for a post they forwarded by hand."""
    if listened_channel_id is not None:
        mode = await db.scalar(
            select(ListenedChannel.approval_mode).where(
                ListenedChannel.id == listened_channel_id, ListenedChannel.user_id == user_id
            )
        )
        if mode is not None:
            return ApprovalMode(mode)
    return (await view(db, user_id)).manual_forward_approval_mode


@dataclass(frozen=True)
class LimitReached:
    limit: int


async def take_auto_publish_slot(
    db: AsyncSession, user_id: uuid.UUID, *, window: timedelta
) -> LimitReached | None:
    """Count a draft starting to auto-publish against the operator's limit: under it, the
    draft takes a slot (None); at it, nothing is counted (LimitReached). The operator's
    row is locked until the caller commits, so two drafts can't both take the last slot.
    FOR NO KEY UPDATE: new drafts and events, which only reference the row, still go in."""
    await db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    limit = (await view(db, user_id)).auto_publish_limit
    now = datetime.now(UTC)
    if limit is not None:
        used = await db.scalar(
            select(func.count()).where(
                AutoPublishEvent.user_id == user_id, AutoPublishEvent.at > now - window
            )
        )
        if (used or 0) >= limit:
            return LimitReached(limit)
    # The app's clock, as the window's: not the transaction's start, which may be before
    # waiting for the lock.
    db.add(AutoPublishEvent(user_id=user_id, at=now))
    return None


async def prune_auto_publish_events(
    sessionmaker: async_sessionmaker[AsyncSession], *, window: timedelta
) -> None:
    """Drop events the limit no longer counts (from /tick)."""
    async with sessionmaker() as db:
        await db.execute(
            delete(AutoPublishEvent).where(AutoPublishEvent.at < datetime.now(UTC) - window)
        )
        await db.commit()
