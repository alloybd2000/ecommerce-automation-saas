"""Access requests: someone not yet allowlisted types their Telegram ID on the portal's
login page, and the bot tells the system owner, who decides whether to allowlist it
(ADR-0004: the owner controls who gets in until sign-up opens).

The ID is typed, not proven, so a request grants nothing: it only saves the owner from
collecting IDs by hand. Logging in still needs that Telegram account."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import procrastinate
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import identity
from app.config import Settings
from app.jobs import Jobs, tasks
from app.models import AccessRequest, AllowlistEntry
from app.telegram import tasks as telegram_tasks
from app.telegram.client import TelegramClient
from app.telegram.updates import ButtonPress

logger = logging.getLogger(__name__)


class TooManyRequests(Exception):
    """The hourly cap on new access requests is reached."""


async def request_access(
    db: AsyncSession, jobs: Jobs, telegram_user_id: int, *, max_per_hour: int
) -> None:
    """Record a request and queue the owner's alert. Nothing happens for an ID already
    allowlisted or already requested, so repeating a request alerts the owner once."""
    allowlisted = await db.scalar(
        select(AllowlistEntry.telegram_user_id).where(
            AllowlistEntry.telegram_user_id == telegram_user_id
        )
    )
    if allowlisted is not None:
        return
    recent = await db.scalar(
        select(func.count()).where(
            AccessRequest.requested_at > datetime.now(UTC) - timedelta(hours=1)
        )
    )
    if (recent or 0) >= max_per_hour:
        raise TooManyRequests
    created = await db.scalar(
        insert(AccessRequest)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing()
        .returning(AccessRequest.telegram_user_id)
    )
    await db.commit()
    if created is not None:
        logger.info("access requested by Telegram user %s", telegram_user_id)
        await jobs.defer_access_request_alert(telegram_user_id)


async def pending(db: AsyncSession) -> list[AccessRequest]:
    """Requests not answered yet, oldest first."""
    return list(await db.scalars(select(AccessRequest).order_by(AccessRequest.requested_at)))


APPROVE = "access_approve"
DECLINE = "access_decline"


def alert_text(telegram_user_id: int) -> str:
    return "\n".join(
        [
            "🔔 Someone asked for access to the Affiliate Portal.",
            f"Telegram ID: {telegram_user_id}",
            "",
            "The ID was typed on the login page, not proven: approve it only if you "
            "know who it is.",
        ]
    )


def alert_buttons(telegram_user_id: int) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": f"{APPROVE}:{telegram_user_id}"},
                {"text": "❌ Decline", "callback_data": f"{DECLINE}:{telegram_user_id}"},
            ]
        ]
    }


# Short notices shown to the presser.
OWNER_ONLY = "Only the system owner can do this."
APPROVED_NOTICE = "Approved."
DECLINED_NOTICE = "Declined."
ALREADY_HANDLED = "This request was already handled."


def is_access_press(press: ButtonPress) -> bool:
    return press.data.partition(":")[0] in (APPROVE, DECLINE)


async def handle_press(
    db: AsyncSession, jobs: Jobs, settings: Settings, press: ButtonPress
) -> None:
    """Approve or decline an access request from the owner's alert. Only the owner's
    presses count. The alert then says what was decided, and loses its buttons."""
    notice, outcome = await _decide(db, settings, press)
    await jobs.defer_answer_button(press.callback_query_id, notice)
    if outcome is not None and press.chat_id is not None and press.message_id is not None:
        await jobs.defer_edit_message(press.chat_id, press.message_id, outcome)


async def _decide(
    db: AsyncSession, settings: Settings, press: ButtonPress
) -> tuple[str, str | None]:
    action, _, raw_id = press.data.partition(":")
    if settings.owner_telegram_id is None or press.presser_id != settings.owner_telegram_id:
        logger.info("access request press from someone other than the owner ignored")
        return OWNER_ONLY, None
    try:
        telegram_user_id = int(raw_id)
    except ValueError:
        return ALREADY_HANDLED, None
    if action == APPROVE:
        # Approving always allowlists: the owner's decision, even after a decline.
        await identity.allowlist_telegram_user(db, telegram_user_id)
        logger.info("access request from Telegram user %s approved", telegram_user_id)
        return APPROVED_NOTICE, (
            f"✅ Approved Telegram ID {telegram_user_id}.\n"
            "They can now log in to the portal with Telegram."
        )
    declined = await db.scalar(
        delete(AccessRequest)
        .where(AccessRequest.telegram_user_id == telegram_user_id)
        .returning(AccessRequest.telegram_user_id)
    )
    await db.commit()
    if declined is None:
        return ALREADY_HANDLED, None
    logger.info("access request from Telegram user %s declined", telegram_user_id)
    return DECLINED_NOTICE, (
        f"❌ Declined Telegram ID {telegram_user_id}.\n"
        "They can't log in. If they ask again, you'll get a new request."
    )


# Retries follow the jobs' shared policy (app.jobs.TransientErrorRetry).
@tasks.task(name="access_request_alert", pass_context=True)
async def access_request_alert_job(
    context: procrastinate.JobContext, telegram_user_id: int
) -> None:
    """Tell the system owner about an access request, once. Sent, then recorded."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    settings: Settings = dependencies["settings"]
    async with sessionmaker() as db:
        row = await db.get(AccessRequest, telegram_user_id, with_for_update=True)
        if row is None or row.notified_at is not None:
            return
        if settings.owner_telegram_id is None:
            logger.warning(
                "access request from Telegram user %s kept, but OWNER_TELEGRAM_ID is not set",
                telegram_user_id,
            )
            return
        # A permanent refusal (the owner never started the bot) would refuse again.
        with telegram_tasks.permanent_errors_ignored("access request alert not sent"):
            await telegram.send_message(
                settings.owner_telegram_id,
                alert_text(telegram_user_id),
                reply_markup=alert_buttons(telegram_user_id),
                link_preview=False,
            )
            logger.info("access request alert sent")
        row.notified_at = datetime.now(UTC)
        await db.commit()
