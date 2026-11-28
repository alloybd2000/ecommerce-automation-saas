"""Drafts: a forwarded post waiting for the operator's decision."""

import logging
import uuid
from datetime import timedelta
from enum import StrEnum

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Draft, TelegramUpdate
from app.telegram.client import TelegramClient
from app.telegram.updates import ForwardedContent

logger = logging.getLogger(__name__)


class DraftStatus(StrEnum):
    CONVERTING = "converting"
    READY = "ready"
    PUBLISHING = "publishing"
    # Final states, logged as the draft is deleted.
    PUBLISHED = "published"
    PARTIALLY_PUBLISHED = "partially_published"
    FAILED = "failed"
    # No delivery is known to have gone out, but some may have.
    UNCONFIRMED = "unconfirmed"
    REJECTED = "rejected"


async def record_forward(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    update_id: int,
    operator_chat_id: int,
    content: ForwardedContent,
    dedup_window: timedelta,
) -> tuple[uuid.UUID, str] | None:
    """Store a forwarded post as a draft and return its ID and status.

    If Telegram redelivers the same update within `dedup_window`, no new draft is made
    and the existing draft is returned instead (None if it no longer exists).
    """
    # Claim the update ID. The insert only takes effect if the ID is new, or was last
    # seen outside the window (Telegram reused it). A conflicting concurrent delivery
    # waits on the primary key, so exactly one delivery claims it.
    claimed = await session.scalar(
        insert(TelegramUpdate)
        .values(update_id=update_id)
        .on_conflict_do_update(
            index_elements=[TelegramUpdate.update_id],
            set_={"received_at": func.now(), "draft_id": None},
            where=TelegramUpdate.received_at < func.now() - dedup_window,
        )
        .returning(TelegramUpdate.update_id)
    )
    if claimed is None:
        existing = (
            await session.execute(
                select(Draft.id, Draft.status)
                .join(TelegramUpdate, TelegramUpdate.draft_id == Draft.id)
                .where(TelegramUpdate.update_id == update_id, Draft.user_id == user_id)
            )
        ).one_or_none()
        await session.commit()
        return None if existing is None else (existing.id, existing.status)

    draft = Draft(
        user_id=user_id,
        operator_chat_id=operator_chat_id,
        forwarded_content=content.to_json(),
        status=DraftStatus.CONVERTING,
    )
    session.add(draft)
    await session.flush()
    await session.execute(
        update(TelegramUpdate)
        .where(TelegramUpdate.update_id == update_id)
        .values(draft_id=draft.id)
    )
    await session.commit()
    return draft.id, draft.status


async def send_post(telegram: TelegramClient, chat_id: int, content: ForwardedContent) -> int:
    """Send a draft's post to a chat: as the preview to the operator chat, and as the
    published post to a destination channel. Returns the message ID."""
    if content.media is not None:
        sent = await telegram.send_media(
            chat_id,
            kind=content.media.kind,
            file_id=content.media.file_id,
            caption=content.text,
            caption_entities=content.entities,
        )
    else:
        sent = await telegram.send_message(chat_id, content.text or "", content.entities)
    return int(sent["message_id"])
