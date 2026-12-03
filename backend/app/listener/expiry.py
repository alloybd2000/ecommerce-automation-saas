"""Listener connection expiry: the single alert in the operator chat when Telegram ends
the listener account's session (connection.record_expired marks it Expired). Connecting
again ends the expiry, and the next one alerts again. Network drops are not expiry: the
listener reconnects on its own (app.listener.runtime)."""

import logging
import uuid
from datetime import UTC, datetime

import procrastinate
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import identity
from app.jobs import Jobs, tasks
from app.listener.connection import ListenerState
from app.log import log_context
from app.models import ListenerConnection
from app.telegram import tasks as telegram_tasks
from app.telegram.client import TelegramClient

logger = logging.getLogger(__name__)


def alert_text(display_name: str, username: str | None, reason: str | None) -> str:
    account = f"{display_name}, @{username}" if username else display_name
    return (
        f"Your listener connection ({account}) stopped working: "
        f"{reason or 'Telegram ended its session.'}\nReconnect it in the portal → Listener."
    )


async def queue_unalerted(sessionmaker: async_sessionmaker[AsyncSession], jobs: Jobs) -> None:
    """Queue (from /tick) any listener expiry alert not sent yet: its job gave up."""
    async with sessionmaker() as db:
        users = list(
            await db.scalars(
                select(ListenerConnection.user_id).where(
                    ListenerConnection.status == ListenerState.EXPIRED.value,
                    ListenerConnection.alerted_at.is_(None),
                )
            )
        )
    for user_id in users:
        await jobs.defer_listener_expiry_alert(user_id)
    if users:
        logger.info("tick queued %d listener expiry alerts", len(users))


# Retries follow the jobs' shared policy (app.jobs.TransientErrorRetry); once they give
# up, the next tick queues the alert again.
@tasks.task(name="listener_expiry_alert", pass_context=True)
async def listener_expiry_alert_job(context: procrastinate.JobContext, user_id: str) -> None:
    """Tell the operator, in the operator chat, that their listener connection expired:
    once per expiry. Sent, then recorded: a crash between the two sends it again."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    async with sessionmaker() as db:
        # Locked: two alert jobs for one expiry (the listener's and a tick's) send once.
        row = await db.scalar(
            select(ListenerConnection)
            .where(ListenerConnection.user_id == uuid.UUID(user_id))
            .with_for_update()
        )
        if row is None or row.status != ListenerState.EXPIRED.value or row.alerted_at:
            return
        with log_context(operator_id=row.user_id):
            # An operator's chat with the bot has their Telegram user ID as its chat ID.
            chat_id = await identity.telegram_user_id_of(db, row.user_id)
            if chat_id is None:
                logger.warning("listener expiry alert not sent: the operator has no Telegram")
            else:
                # A permanent refusal (the operator blocked the bot) would refuse again.
                with telegram_tasks.permanent_errors_ignored("listener expiry alert not sent"):
                    await telegram.send_message(
                        chat_id,
                        alert_text(row.display_name, row.username, row.last_error),
                        link_preview=False,
                    )
                    logger.info("listener expiry alert sent")
            row.alerted_at = datetime.now(UTC)
            await db.commit()
