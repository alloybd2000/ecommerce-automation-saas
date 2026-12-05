"""Review where a draft is posted (the operator's master channel; the operator chat for
drafts shown there before master channels): the summary message under each post, its
buttons, and what pressing them does. A draft that can't be posted, because the operator
has no usable master channel, is held (app.master_channel)."""

import logging
import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import procrastinate
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import drafts, master_channel, publishing, publishing_settings
from app.config import Settings
from app.identity import resolve_operator
from app.jobs import Jobs, tasks
from app.links.conversion import Converter
from app.links.drafts import (
    converted_content,
    has_failed_links,
    link_results,
    process_links,
    retry_failed_links,
)
from app.links.merchants import MerchantAdapter, enabled_adapters
from app.links.summary import link_summary
from app.log import log_context
from app.models import Draft, ListenedChannel
from app.publishing_settings import ApprovalMode
from app.telegram import tasks as telegram_tasks
from app.telegram.client import TelegramClient, TelegramError
from app.telegram.updates import ButtonPress, ForwardedContent

logger = logging.getLogger(__name__)

PUBLISH = "publish"
PUBLISH_ANYWAY = "publish_anyway"
RETRY = "retry"
REJECT = "reject"

CONVERTING = "Converting…"
READY_SUMMARY = "Ready to publish to your destination channels."
FAILED_SUMMARY = (
    "Retry, or publish anyway: failed links go out with their clean URLs, which earn nothing."
)


def _button(text: str, action: str, draft_id: uuid.UUID) -> dict[str, str]:
    return {"text": text, "callback_data": f"{action}:{draft_id}"}


def review_buttons(draft_id: uuid.UUID, *, failed_links: bool = False) -> dict[str, Any]:
    """The inline keyboard of a ready draft. Each button carries "<action>:<draft id>"."""
    if failed_links:
        row = [
            _button("Retry", RETRY, draft_id),
            _button("Publish anyway", PUBLISH_ANYWAY, draft_id),
            _button("Reject", REJECT, draft_id),
        ]
    else:
        row = [_button("Publish now", PUBLISH, draft_id), _button("Reject", REJECT, draft_id)]
    return {"inline_keyboard": [row]}


def summary_text(link_lines: list[str], *, failed_links: bool) -> str:
    return "\n".join([*link_lines, FAILED_SUMMARY if failed_links else READY_SUMMARY])


async def send_summary(
    telegram: TelegramClient,
    chat_id: int,
    draft_id: uuid.UUID,
    link_lines: list[str],
    *,
    failed_links: bool = False,
) -> int:
    """Send the summary with the review buttons. Returns its message ID."""
    sent = await telegram.send_message(
        chat_id,
        summary_text(link_lines, failed_links=failed_links),
        reply_markup=review_buttons(draft_id, failed_links=failed_links),
        # The summary lists links; previews of them would only crowd the chat.
        link_preview=False,
    )
    return int(sent["message_id"])


# Retries follow the jobs' shared policy (app.jobs.TransientErrorRetry).
@tasks.task(name="send_preview", pass_context=True)
async def send_preview_job(context: procrastinate.JobContext, draft_id: str) -> None:
    """Convert a draft's links and show it for review: its preview and summary the first
    time, or both updated after a retry."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    settings: Settings = dependencies["settings"]
    adapters = enabled_adapters(dependencies["merchant_http"])
    converter = Converter(
        sessionmaker,
        dependencies["vault"],
        dependencies["merchant_pacer"],
        timedelta(seconds=settings.affiliate_link_cache_seconds),
        dependencies["jobs"],
    )
    with log_context(draft_id=draft_id):
        if not await _acknowledge(sessionmaker, telegram, uuid.UUID(draft_id)):
            logger.info("preview skipped, draft not waiting for a preview")
            return
        await process_links(
            sessionmaker,
            uuid.UUID(draft_id),
            adapters=adapters,
            expander=dependencies["link_expander"],
        )
        await converter.convert(uuid.UUID(draft_id), adapters)
        await _show_for_review(
            sessionmaker,
            telegram,
            dependencies["jobs"],
            uuid.UUID(draft_id),
            adapters,
            limit_window=timedelta(seconds=settings.auto_publish_limit_window_seconds),
        )


async def _acknowledge(
    sessionmaker: async_sessionmaker[AsyncSession], telegram: TelegramClient, draft_id: uuid.UUID
) -> bool:
    """Show that the draft is being worked on: a "Converting…" message in the master
    channel the first time (the draft is reviewed there from then on), or the summary
    saying so (without its buttons) on a retry. Without a usable master channel nothing is
    shown: the draft is held once it is converted. False when the draft is not waiting
    for that."""
    async with sessionmaker() as db:
        draft = await db.get(Draft, draft_id, with_for_update=True)
        if draft is None or draft.status != drafts.DraftStatus.CONVERTING:
            return False
        if draft.summary_message_id is not None:
            assert draft.review_chat_id is not None
            with telegram_tasks.permanent_errors_ignored("summary not edited"):
                await telegram.edit_message_text(
                    draft.review_chat_id, draft.summary_message_id, CONVERTING
                )
        elif not draft.preview_message_ids and draft.ack_message_id is None:
            chat_id = draft.review_chat_id or await master_channel.usable_chat_id(db, draft.user_id)
            if chat_id is None:
                return True
            try:
                sent = await telegram.send_message(chat_id, CONVERTING)
            except TelegramError as error:
                if chat_id == draft.operator_chat_id or not await master_channel.record_refusal(
                    db, draft.user_id, chat_id, error
                ):
                    raise
                logger.info("master channel refused the acknowledgement: %s", error.description)
            else:
                draft.review_chat_id = chat_id
                draft.ack_message_id = int(sent["message_id"])
            await db.commit()
        return True


async def _show_for_review(
    sessionmaker: async_sessionmaker[AsyncSession],
    telegram: TelegramClient,
    jobs: Jobs,
    draft_id: uuid.UUID,
    adapters: Sequence[MerchantAdapter],
    *,
    limit_window: timedelta,
) -> None:
    """Show the converted draft in the operator's master channel: its post, then the
    summary with the review buttons, and the draft is ready. Each step is recorded once
    done, so a retry of the job does not repeat it. A clean draft in auto mode publishes
    at once instead: the publisher shows it (`publishing.post_auto_published`). Without a
    usable master channel, or if it refuses the post because the bot can't post there,
    the draft is held."""
    async with sessionmaker() as session:
        draft = await session.get(Draft, draft_id, with_for_update=True)
        if draft is None or draft.status != drafts.DraftStatus.CONVERTING:
            return
        user_id, operator_chat_id = draft.user_id, draft.operator_chat_id
        if draft.review_chat_id is None:
            draft.review_chat_id = await master_channel.usable_chat_id(session, user_id)
        chat_id = draft.review_chat_id
        with log_context(operator_id=user_id):
            if chat_id is None:
                await _hold(session, jobs, draft)
                return
            try:
                await _show(
                    session, telegram, jobs, draft, chat_id, adapters, limit_window=limit_window
                )
            except TelegramError as error:
                await session.rollback()
                if chat_id == operator_chat_id or not await master_channel.record_refusal(
                    session, user_id, chat_id, error
                ):
                    raise
                held = await session.get(Draft, draft_id, with_for_update=True)
                if held is None or held.status != drafts.DraftStatus.CONVERTING:
                    await session.commit()
                    return
                logger.info("master channel refused the draft: %s", error.description)
                await _hold(session, jobs, held)


async def _hold(session: AsyncSession, jobs: Jobs, draft: Draft) -> None:
    """Keep the converted draft until the operator has a usable master channel, with
    nothing of it shown, and tell them (once per outage). Commits."""
    draft.status = drafts.DraftStatus.HELD
    draft.review_chat_id = None
    draft.preview_message_ids = []
    draft.summary_message_id = None
    draft.ack_message_id = None
    user_id = draft.user_id
    await session.commit()
    logger.info("draft held: no usable master channel")
    await master_channel.alert_once(session, jobs, user_id)


async def _show(
    session: AsyncSession,
    telegram: TelegramClient,
    jobs: Jobs,
    draft: Draft,
    chat_id: int,
    adapters: Sequence[MerchantAdapter],
    *,
    limit_window: timedelta,
) -> None:
    """The body of `_show_for_review`, for a draft with a chat to be shown in."""
    links = await link_results(session, draft.id)
    content = converted_content(draft, links)
    failed = has_failed_links(links)
    if await _auto_publish(
        session, telegram, jobs, draft, content, failed=failed, limit_window=limit_window
    ):
        return
    if not draft.preview_message_ids:
        draft.preview_message_ids = await drafts.send_post(telegram, chat_id, content)
        draft.publishable_content = content.to_json()
        await session.commit()
        logger.info("preview sent")
        # The commit released the row lock; take it again for the next step.
        await session.refresh(draft, with_for_update=True)
    elif draft.publishable_content != content.to_json():
        with telegram_tasks.permanent_errors_ignored("preview not edited"):
            await drafts.edit_post(telegram, chat_id, draft.preview_message_ids, content)
        draft.publishable_content = content.to_json()
        await session.commit()
        logger.info("preview updated")
        await session.refresh(draft, with_for_update=True)
    lines = [
        *([draft.review_note] if draft.review_note else []),
        *await _picked_up_from(session, draft),
        *link_summary(links, adapters),
    ]
    if draft.summary_message_id is not None and not await _edit_summary(
        telegram, draft, lines, failed_links=failed
    ):
        draft.summary_message_id = None
    if draft.summary_message_id is None:
        draft.summary_message_id = await send_summary(
            telegram, chat_id, draft.id, lines, failed_links=failed
        )
        await session.commit()
        await session.refresh(draft, with_for_update=True)
    if draft.ack_message_id is not None:
        # The preview and summary take the acknowledgement's place.
        with telegram_tasks.permanent_errors_ignored("acknowledgement not deleted"):
            await telegram.delete_message(chat_id, draft.ack_message_id)
        draft.ack_message_id = None
    draft.status = drafts.DraftStatus.READY
    await session.commit()
    with log_context(failed_links=failed):
        logger.info("review summary sent")


async def _auto_publish(
    session: AsyncSession,
    telegram: TelegramClient,
    jobs: Jobs,
    draft: Draft,
    content: ForwardedContent,
    *,
    failed: bool,
    limit_window: timedelta,
) -> bool:
    """Publish a draft at once, with no preview or review, if it is in auto mode and
    clean: no failed links, and within Telegram's limits; and under the operator's
    auto-publish limit (over it, the draft is Manual, with a note). Only before it was
    ever shown (a draft retried from review stays in review). False when it goes to
    review."""
    if (
        draft.approval_mode != ApprovalMode.AUTO_WHEN_CLEAN
        or failed
        or not drafts.fits_telegram(content)
        or draft.preview_message_ids
        or draft.summary_message_id is not None
    ):
        return False
    draft.publishable_content = content.to_json()
    if not await publishing.has_channels(session, draft.user_id):
        logger.info("auto mode, but no destination channels: shown for review")
        return False
    reached = await publishing_settings.take_auto_publish_slot(
        session, draft.user_id, window=limit_window
    )
    if reached is not None:
        draft.approval_mode = ApprovalMode.MANUAL
        draft.review_note = f"Auto-publish limit reached ({reached.limit}/h)"
        # Committed now: the operator's lock isn't held while the preview is sent.
        await session.commit()
        await session.refresh(draft, with_for_update=True)
        logger.info("auto-publish limit reached: shown for review")
        return False
    if not await publishing.start(session, draft):
        # The channels went meanwhile: no slot taken, and the draft goes to review.
        await session.rollback()
        await session.refresh(draft, with_for_update=True)
        logger.info("auto mode, but no destination channels: shown for review")
        return False
    title = await _listened_title(session, draft)
    draft.auto_published_from = title if title is not None else "your forward"
    if draft.ack_message_id is not None:
        # The publisher shows the draft from here on: its post and result line in the
        # master channel, or a result line alone for a draft recorded without one.
        assert draft.review_chat_id is not None
        with telegram_tasks.permanent_errors_ignored("acknowledgement not deleted"):
            await telegram.delete_message(draft.review_chat_id, draft.ack_message_id)
        draft.ack_message_id = None
    await session.commit()
    # If this is lost, startup and /tick queue publishing again (resume_interrupted).
    await jobs.defer_publish(draft.id)
    logger.info("auto-publishing")
    return True


async def _picked_up_from(session: AsyncSession, draft: Draft) -> list[str]:
    """ "From ‹listened channel›" for a draft the listener picked up; nothing otherwise."""
    title = await _listened_title(session, draft)
    return [f"From {title}"] if title else []


async def _listened_title(session: AsyncSession, draft: Draft) -> str | None:
    if draft.listened_channel_id is None:
        return None
    return await session.scalar(
        select(ListenedChannel.title).where(
            ListenedChannel.id == draft.listened_channel_id,
            ListenedChannel.user_id == draft.user_id,
        )
    )


async def _edit_summary(
    telegram: TelegramClient, draft: Draft, lines: list[str], *, failed_links: bool
) -> bool:
    """Show the result in the existing summary; False if Telegram refuses for good (the
    operator deleted it), so a new one is sent."""
    assert draft.summary_message_id is not None and draft.review_chat_id is not None
    try:
        await telegram.edit_message_text(
            draft.review_chat_id,
            draft.summary_message_id,
            summary_text(lines, failed_links=failed_links),
            reply_markup=review_buttons(draft.id, failed_links=failed_links),
            link_preview=False,
        )
    except TelegramError as error:
        if error.is_transient:
            raise
        logger.info("summary not edited: %s", error.description)
        return False
    return True


# Short notices shown to the presser (Telegram shows at most 200 characters).
NOT_YOURS = "This isn't your draft."
GONE = "This draft is no longer available."
NOT_READY = "This draft isn't ready yet."
ALREADY_PUBLISHING = "This draft is already being published."
NO_CHANNELS = "Register a destination channel in the portal first."
PUBLISHING_NOTICE = "Publishing…"
REJECTED_NOTICE = "Rejected."
RETRYING_NOTICE = "Retrying…"
NOTHING_TO_RETRY = "Nothing to retry."
REJECTED_SUMMARY = "Rejected. The draft was deleted."


async def handle_press(db: AsyncSession, jobs: Jobs, press: ButtonPress) -> None:
    """Act on a review button. The presser must own the draft (whoever else is in the
    master channel can look, not decide) and the draft must still be ready; otherwise
    nothing changes and the presser gets a short notice."""
    notice = await _act(db, jobs, press)
    await jobs.defer_answer_button(press.callback_query_id, notice)


async def _act(db: AsyncSession, jobs: Jobs, press: ButtonPress) -> str:
    action, _, raw_id = press.data.partition(":")
    try:
        draft_id = uuid.UUID(raw_id)
    except ValueError:
        return GONE
    if action not in (PUBLISH, PUBLISH_ANYWAY, RETRY, REJECT):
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
        if action in (PUBLISH, PUBLISH_ANYWAY):
            # Publish anyway publishes the draft as previewed: failed links clean.
            if not await publishing.start(db, draft):
                await db.rollback()
                return NO_CHANNELS
            await db.commit()
            await jobs.defer_publish(draft.id, announce=True)
            logger.info("publish approved")
            return PUBLISHING_NOTICE
        if action == RETRY:
            if not await retry_failed_links(db, draft.id):
                await db.rollback()
                return NOTHING_TO_RETRY
            draft.status = drafts.DraftStatus.CONVERTING
            await db.commit()
            await jobs.defer_send_preview(draft.id)
            logger.info("retry requested")
            return RETRYING_NOTICE
        chat_id, summary_message_id = draft.review_chat_id, draft.summary_message_id
        await db.delete(draft)
        await db.commit()
        if summary_message_id is not None and chat_id is not None:
            await jobs.defer_edit_message(chat_id, summary_message_id, REJECTED_SUMMARY)
        with log_context(status=drafts.DraftStatus.REJECTED):
            logger.info("draft finished")
        return REJECTED_NOTICE
