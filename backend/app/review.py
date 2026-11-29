"""Review in the operator chat: the summary message under each preview, its buttons, and
what pressing them does."""

import logging
import uuid
from typing import Any

import procrastinate
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import drafts, publishing
from app.identity import resolve_operator
from app.jobs import Jobs, tasks
from app.links.drafts import link_results, process_links, publishable_content
from app.links.merchants import enabled_adapters
from app.links.summary import link_summary
from app.log import log_context
from app.models import Draft
from app.telegram import tasks as telegram_tasks  # noqa: F401 - registers its jobs
from app.telegram.client import TelegramClient
from app.telegram.updates import ButtonPress

logger = logging.getLogger(__name__)

PUBLISH = "publish"
REJECT = "reject"

READY_SUMMARY = "Ready to publish to your destination channels."


def review_buttons(draft_id: uuid.UUID) -> dict[str, Any]:
    """The inline keyboard of a ready draft. Each button carries "<action>:<draft id>"."""
    return {
        "inline_keyboard": [
            [
                {"text": "Publish now", "callback_data": f"{PUBLISH}:{draft_id}"},
                {"text": "Reject", "callback_data": f"{REJECT}:{draft_id}"},
            ]
        ]
    }


async def send_summary(
    telegram: TelegramClient, chat_id: int, draft_id: uuid.UUID, link_lines: list[str]
) -> int:
    """Send the summary with the review buttons. Returns its message ID."""
    sent = await telegram.send_message(
        chat_id,
        "\n".join([*link_lines, READY_SUMMARY]),
        reply_markup=review_buttons(draft_id),
        # The summary lists links; previews of them would only crowd the chat.
        link_preview=False,
    )
    return int(sent["message_id"])


# Retries follow the jobs' shared policy (app.jobs.TransientErrorRetry).
@tasks.task(name="send_preview", pass_context=True)
async def send_preview_job(context: procrastinate.JobContext, draft_id: str) -> None:
    sessionmaker: async_sessionmaker[AsyncSession] = context.additional_context["sessionmaker"]
    telegram: TelegramClient = context.additional_context["telegram"]
    adapters = enabled_adapters()
    with log_context(draft_id=draft_id):
        await process_links(
            sessionmaker,
            uuid.UUID(draft_id),
            adapters=adapters,
            expander=context.additional_context["link_expander"],
        )
        async with sessionmaker() as session:
            draft = await session.get(Draft, uuid.UUID(draft_id), with_for_update=True)
            if draft is None or draft.status != drafts.DraftStatus.CONVERTING:
                logger.info("preview skipped, draft not waiting for a preview")
                return
            with log_context(operator_id=draft.user_id):
                # Two steps, each recorded once done, so a retry after the summary failed
                # does not send the preview again.
                if not draft.preview_message_ids:
                    draft.preview_message_ids = await drafts.send_post(
                        telegram, draft.operator_chat_id, publishable_content(draft)
                    )
                    await session.commit()
                    logger.info("preview sent")
                    # The commit released the row lock; take it again for the next step.
                    await session.refresh(draft, with_for_update=True)
                links = link_summary(await link_results(session, draft.id), adapters)
                draft.summary_message_id = await send_summary(
                    telegram, draft.operator_chat_id, draft.id, links
                )
                draft.status = drafts.DraftStatus.READY
                await session.commit()
                logger.info("review summary sent")


# Short notices shown to the presser (Telegram shows at most 200 characters).
NOT_YOURS = "This isn't your draft."
GONE = "This draft is no longer available."
NOT_READY = "This draft isn't ready yet."
ALREADY_PUBLISHING = "This draft is already being published."
NO_CHANNELS = "Register a destination channel in the portal first."
PUBLISHING_NOTICE = "Publishing…"
REJECTED_NOTICE = "Rejected."
REJECTED_SUMMARY = "Rejected. The draft was deleted."


async def handle_press(db: AsyncSession, jobs: Jobs, press: ButtonPress) -> None:
    """Act on a review button. The presser must own the draft and the draft must still be
    ready; otherwise nothing changes and the presser gets a short notice."""
    notice = await _act(db, jobs, press)
    await jobs.defer_answer_button(press.callback_query_id, notice)


async def _act(db: AsyncSession, jobs: Jobs, press: ButtonPress) -> str:
    action, _, raw_id = press.data.partition(":")
    try:
        draft_id = uuid.UUID(raw_id)
    except ValueError:
        return GONE
    if action not in (PUBLISH, REJECT):
        return GONE
    user_id = await resolve_operator(db, press.presser_id)
    # Lock the draft so two presses (a double tap) are decided one after the other.
    draft = await db.get(Draft, draft_id, with_for_update=True)
    if draft is None:
        await db.rollback()
        return GONE
    if draft.user_id != user_id:
        await db.rollback()
        return NOT_YOURS
    if (status := draft.status) != drafts.DraftStatus.READY:
        await db.rollback()
        return ALREADY_PUBLISHING if status == drafts.DraftStatus.PUBLISHING else NOT_READY
    with log_context(operator_id=draft.user_id, draft_id=draft.id):
        if action == PUBLISH:
            if not await publishing.start(db, draft):
                await db.rollback()
                return NO_CHANNELS
            await db.commit()
            await jobs.defer_publish(draft.id, announce=True)
            logger.info("publish approved")
            return PUBLISHING_NOTICE
        chat_id, summary_message_id = draft.operator_chat_id, draft.summary_message_id
        await db.delete(draft)
        await db.commit()
        if summary_message_id is not None:
            await jobs.defer_edit_message(chat_id, summary_message_id, REJECTED_SUMMARY)
        with log_context(status=drafts.DraftStatus.REJECTED):
            logger.info("draft finished")
        return REJECTED_NOTICE
