"""Publishing settings: per operator, with defaults until they change one. Holds the
approval modes: whether a clean draft publishes at once, or waits for review."""

import uuid
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ListenedChannel, PublishingSettings


class ApprovalMode(StrEnum):
    MANUAL = "manual"
    # A clean draft (no failed links, within Telegram's limits) publishes at once.
    AUTO_WHEN_CLEAN = "auto_when_clean"


@dataclass(frozen=True)
class SettingsView:
    manual_forward_approval_mode: ApprovalMode = ApprovalMode.MANUAL
    catch_up_minutes: int = 30


async def view(db: AsyncSession, user_id: uuid.UUID) -> SettingsView:
    row = await db.get(PublishingSettings, user_id, populate_existing=True)
    if row is None:
        return SettingsView()
    return SettingsView(ApprovalMode(row.manual_forward_approval_mode), row.catch_up_minutes)


async def update(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    manual_forward_approval_mode: ApprovalMode | None = None,
    catch_up_minutes: int | None = None,
) -> SettingsView:
    changes: dict[str, object] = {}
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
