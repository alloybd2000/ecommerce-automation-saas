"""Drafts: a forwarded post waiting for the operator's decision."""

import logging
import uuid
from datetime import timedelta

import procrastinate
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.jobs import tasks
from app.log import log_context
from app.models import Draft, TelegramUpdate
from app.telegram.client import TelegramClient
from app.telegram.updates import ForwardedContent

logger = logging.getLogger(__name__)

CONVERTING = "converting"
READY = "ready"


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
        status=CONVERTING,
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


async def send_preview(telegram: TelegramClient, chat_id: int, content: ForwardedContent) -> int:
    """Send the draft to the operator chat as it will be published. Returns the message ID."""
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


# Retries follow the jobs' shared policy (app.jobs.TransientErrorRetry).
@tasks.task(name="send_preview", pass_context=True)
async def send_preview_job(context: procrastinate.JobContext, draft_id: str) -> None:
    sessionmaker: async_sessionmaker[AsyncSession] = context.additional_context["sessionmaker"]
    telegram: TelegramClient = context.additional_context["telegram"]
    with log_context(draft_id=draft_id):
        async with sessionmaker() as session:
            draft = await session.get(Draft, uuid.UUID(draft_id), with_for_update=True)
            if draft is None or draft.status != CONVERTING:
                logger.info("preview skipped, draft not waiting for a preview")
                return
            with log_context(operator_id=draft.user_id):
                message_id = await send_preview(
                    telegram,
                    draft.operator_chat_id,
                    ForwardedContent.from_json(draft.forwarded_content),
                )
                draft.preview_message_ids = [message_id]
                draft.status = READY
                await session.commit()
                logger.info("preview sent")
