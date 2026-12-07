"""Catch-up after downtime: when the listener (re)connects, it handles the posts it missed
in each listened channel, after the channel's last seen message, oldest first, as if heard
live (pickups.handle_post). Only posts at most `window` old: older ones are counted and
skipped, and the operator gets one line saying so. A post also heard live meanwhile is
picked up once (the pickup is unique per operator, chat and message)."""

import logging
import time
import uuid
from datetime import timedelta

import procrastinate
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import identity
from app.jobs import Jobs, tasks
from app.listener import pickups
from app.listener.mtproto import Client, LoginRefused, Refusal
from app.log import log_context
from app.models import ListenedChannel
from app.telegram import tasks as telegram_tasks
from app.telegram.client import TelegramClient

logger = logging.getLogger(__name__)


async def catch_up(
    sessionmaker: async_sessionmaker[AsyncSession],
    jobs: Jobs,
    client: Client,
    user_id: uuid.UUID,
    forwarding: pickups.ForwardingSettings,
    line: pickups.ForwardLine,
    *,
    window: timedelta,
) -> None:
    """Raises LoginRefused (SESSION_ENDED) when Telegram ended the session; other errors
    in one channel are logged and the next channel is caught up."""
    async with sessionmaker() as db:
        channels = list(
            await db.execute(
                select(ListenedChannel.chat_id, ListenedChannel.last_seen_message_id).where(
                    ListenedChannel.user_id == user_id,
                    ListenedChannel.listening,
                    ListenedChannel.last_seen_message_id.is_not(None),
                )
            )
        )
    now = time.time()
    oldest = now - window.total_seconds()
    skipped = 0
    first_missed: float | None = None
    for chat_id, last_seen in channels:
        with log_context(operator_id=user_id, chat_id=chat_id):
            try:
                missed = await client.history(chat_id, last_seen or 0)
            except LoginRefused as refused:
                if refused.refusal is Refusal.SESSION_ENDED:
                    raise
                logger.warning("listened channel not caught up: %s", refused.reason)
                continue
            except Exception:
                logger.exception("listened channel not caught up")
                continue
            for post in missed:
                first_missed = min(first_missed or post.date, post.date)
                if post.date < oldest:
                    # Only what would have gone to the bot counts, not the chatter.
                    if pickups.worth_forwarding(post, forwarding):
                        skipped += 1
                        with log_context(message_id=post.message_ids[0]):
                            logger.info("missed post skipped: older than the catch-up window")
                    await pickups.mark_seen(sessionmaker, user_id, chat_id, max(post.message_ids))
                    continue
                try:
                    await pickups.handle_post(
                        sessionmaker, jobs, client, user_id, post, forwarding, line
                    )
                except LoginRefused as refused:
                    if refused.refusal is Refusal.SESSION_ENDED:
                        raise
                    logger.warning("missed post not handled: %s", refused.reason)
                except Exception:
                    # One post's failure must not lose the rest of the backlog.
                    logger.exception("missed post not handled")
    if skipped:
        assert first_missed is not None
        logger.info("catch-up skipped %d posts", skipped)
        await jobs.defer_catch_up_note(
            user_id,
            skipped=skipped,
            offline_seconds=int(now - first_missed),
            window_minutes=int(window.total_seconds() // 60),
        )


def _duration(seconds: int) -> str:
    minutes = round(seconds / 60)
    if minutes < 90:
        return f"about {minutes} min"
    hours = round(seconds / 3600)
    if hours < 48:
        return f"about {hours} h"
    return f"about {round(seconds / 86400)} days"


def note_text(*, skipped: int, offline_seconds: int, window_minutes: int) -> str:
    posts = "post" if skipped == 1 else "posts"
    return (
        f"Listener was offline {_duration(offline_seconds)}; skipped {skipped} {posts} "
        f"older than {window_minutes} min."
    )


@tasks.task(name="catch_up_note", pass_context=True)
async def catch_up_note_job(
    context: procrastinate.JobContext,
    user_id: str,
    skipped: int,
    offline_seconds: int,
    window_minutes: int,
) -> None:
    """Tell the operator, in the operator chat, how many missed posts were too old."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    async with sessionmaker() as db:
        chat_id = await identity.telegram_user_id_of(db, uuid.UUID(user_id))
    if chat_id is None:
        return
    with (
        log_context(operator_id=user_id),
        telegram_tasks.permanent_errors_ignored("catch-up note not sent"),
    ):
        await telegram.send_message(
            chat_id,
            note_text(
                skipped=skipped, offline_seconds=offline_seconds, window_minutes=window_minutes
            ),
        )
