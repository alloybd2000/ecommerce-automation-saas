"""Drafts: a forwarded post waiting for the operator's decision."""

import logging
import uuid

import procrastinate
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.jobs import tasks
from app.log import log_context
from app.models import Draft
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
) -> tuple[uuid.UUID, str]:
    """Store a forwarded post as a draft. A redelivered update returns the existing draft.

    Returns the draft ID and its current status.
    """
    await session.execute(
        insert(Draft)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            source_update_id=update_id,
            operator_chat_id=operator_chat_id,
            forwarded_content=content.to_json(),
            status=CONVERTING,
        )
        .on_conflict_do_nothing(index_elements=[Draft.source_update_id])
    )
    row = (
        await session.execute(
            select(Draft.id, Draft.status).where(
                Draft.source_update_id == update_id, Draft.user_id == user_id
            )
        )
    ).one()
    await session.commit()
    return row.id, row.status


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


# Temporary failures (network, Telegram 5xx) are retried with backoff.
@tasks.task(
    name="send_preview",
    pass_context=True,
    retry=procrastinate.RetryStrategy(max_attempts=4, exponential_wait=2),
)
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
