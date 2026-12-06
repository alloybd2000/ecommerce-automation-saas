"""The operator's master channel: their own private channel that the bot posts every draft
into, where it is reviewed before it goes to the destination channels (ADR-0006).

One per operator, registered like a destination channel (the bot and the operator must be
admins who can post there), and never a destination channel or a listened channel: readers
must not see drafts, and the bot's posts must not come back in as new ones. For the same
reason it has to be private: a public channel is refused, and one made public later stops
being used when a re-verify finds out.

It is required. While an operator has none, or the bot can't post in theirs, their drafts
are held (converted, not shown anywhere) and they are alerted once in the operator chat.
When it works again, held drafts newer than the catch-up window are posted and older ones
dropped, with a note saying how many.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import procrastinate
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import channels, duplicates, identity, publishing_settings
from app.channels import ChannelStatus, RegistrationRefused
from app.drafts import DraftStatus
from app.jobs import Jobs, tasks
from app.log import log_context
from app.models import Channel, Draft, ListenedChannel, MasterChannel, User
from app.telegram import tasks as telegram_tasks
from app.telegram.client import TelegramClient, TelegramError

logger = logging.getLogger(__name__)

NO_MASTER_CHANNEL_ALERT = (
    "⚠ Drafts are waiting: you have no master channel. Set one in the portal → Master "
    "channel, and they will be posted there."
)
IS_DESTINATION = (
    "This is one of your destination channels. Your master channel is where drafts are "
    "reviewed before they are published, so it has to be a separate, private channel."
)
IS_LISTENED = (
    "You are listening to this channel. Switch listening off for it first: the bot's "
    "posts there would be picked up again."
)


IS_PUBLIC = (
    "This channel is public: anyone could read your drafts before you review them. Your "
    "master channel has to be private. In Telegram, set the channel's type to Private, "
    "then enter its chat ID (such as -1001234567890)."
)


class NoMasterChannel(Exception):
    """The operator has no master channel."""


async def of(db: AsyncSession, user_id: uuid.UUID) -> MasterChannel | None:
    found: MasterChannel | None = await db.scalar(
        select(MasterChannel).where(MasterChannel.user_id == user_id)
    )
    return found


async def of_every_operator(db: AsyncSession) -> list[MasterChannel]:
    return list(await db.scalars(select(MasterChannel).order_by(MasterChannel.created_at)))


async def usable_chat_id(db: AsyncSession, user_id: uuid.UUID) -> int | None:
    """The chat ID of the operator's master channel, if the bot could post there and it
    was private when last checked; None when they have none or it is known not to work."""
    found: int | None = await db.scalar(
        select(MasterChannel.chat_id).where(
            MasterChannel.user_id == user_id, MasterChannel.status == ChannelStatus.OK
        )
    )
    return found


async def held_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return (
        await db.scalar(
            select(func.count()).where(Draft.user_id == user_id, Draft.status == DraftStatus.HELD)
        )
    ) or 0


async def register(
    db: AsyncSession,
    telegram: TelegramClient,
    jobs: Jobs,
    *,
    user_id: uuid.UUID,
    operator_telegram_id: int,
    channel: str,
) -> MasterChannel:
    """Make a channel the operator's master channel, in place of any they had, and post
    their held drafts there. Raises RegistrationRefused (with the reason),
    channels.TelegramUnavailable."""
    chat = await channels.administered_channel(
        telegram, operator_telegram_id=operator_telegram_id, channel=channel
    )
    is_destination = await db.scalar(
        select(Channel.id).where(Channel.user_id == user_id, Channel.chat_id == chat["id"])
    )
    if is_destination is not None:
        raise RegistrationRefused(IS_DESTINATION)
    is_listened = await db.scalar(
        select(ListenedChannel.id).where(
            ListenedChannel.user_id == user_id,
            ListenedChannel.chat_id == chat["id"],
            ListenedChannel.listening,
        )
    )
    if is_listened is not None:
        raise RegistrationRefused(IS_LISTENED)
    if chat.get("username"):
        raise RegistrationRefused(IS_PUBLIC)
    now = {
        "chat_id": chat["id"],
        "title": chat.get("title", ""),
        "username": chat.get("username"),
        "status": ChannelStatus.OK,
        "last_checked_at": datetime.now(UTC),
    }
    row: MasterChannel | None = await db.scalar(
        insert(MasterChannel)
        .values(id=uuid.uuid4(), user_id=user_id, **now)
        .on_conflict_do_update(index_elements=[MasterChannel.user_id], set_=now)
        .returning(MasterChannel),
        execution_options={"populate_existing": True},
    )
    assert row is not None
    await db.commit()
    await release_held(db, jobs, user_id)
    await db.refresh(row)
    return row


async def reverify(
    db: AsyncSession, telegram: TelegramClient, jobs: Jobs, *, user_id: uuid.UUID
) -> MasterChannel:
    """Check again whether the bot can post in the operator's master channel and whether
    it is still private, and record the result (and its current title and username). If
    it is usable, their held drafts are posted. Raises NoMasterChannel,
    channels.TelegramUnavailable."""
    master = await of(db, user_id)
    if master is None:
        raise NoMasterChannel
    chat = await channels.ask(telegram.get_chat(master.chat_id))
    if chat is None:
        channels.record_status(master, ChannelStatus.UNREACHABLE)
    else:
        status = await channels.bot_status(telegram, master.chat_id)
        if status == ChannelStatus.OK and chat.get("username"):
            status = ChannelStatus.PUBLIC
        channels.record_status(master, status)
        master.title = chat.get("title", master.title)
        master.username = chat.get("username")
    await db.commit()
    await db.refresh(master)
    if master.status == ChannelStatus.OK:
        await release_held(db, jobs, user_id)
        await db.refresh(master)
    return master


async def remove(db: AsyncSession, *, user_id: uuid.UUID) -> None:
    """The operator has no master channel any more: their next drafts are held. Raises
    NoMasterChannel."""
    master = await of(db, user_id)
    if master is None:
        raise NoMasterChannel
    await db.delete(master)
    await db.commit()


async def record_refusal(
    db: AsyncSession, user_id: uuid.UUID, chat_id: int, error: TelegramError
) -> bool:
    """Whether Telegram refused a post because the bot can't post in that chat (removed,
    rights lost, chat gone), not because of the post. If the chat is the operator's
    master channel, that becomes its status; the caller commits."""
    problem = channels.channel_problem_from(error)
    if problem is None:
        return False
    master = await of(db, user_id)
    if master is not None and master.chat_id == chat_id:
        channels.record_status(master, problem)
    return True


async def alert_once(db: AsyncSession, jobs: Jobs, user_id: uuid.UUID) -> None:
    """Tell the operator, once per outage, that their drafts are held. Commits."""
    claimed = await db.scalar(
        update(User)
        .where(User.id == user_id, User.master_channel_alerted_at.is_(None))
        .values(master_channel_alerted_at=func.now())
        .returning(User.id)
    )
    await db.commit()
    if claimed is not None:
        await jobs.defer_master_channel_alert(user_id)


async def release_held(db: AsyncSession, jobs: Jobs, user_id: uuid.UUID) -> None:
    """The operator's master channel works (again): their held drafts go on to be posted
    there, oldest first, except those older than their catch-up window, which are dropped
    with one note saying how many. The next outage alerts again. Commits."""
    window = (await publishing_settings.view(db, user_id)).catch_up_minutes
    now = datetime.now(UTC)
    waiting = list(
        await db.scalars(
            select(Draft)
            .where(Draft.user_id == user_id, Draft.status == DraftStatus.HELD)
            .order_by(Draft.created_at, Draft.id)
            .with_for_update()
        )
    )
    released: list[uuid.UUID] = []
    skipped = 0
    for draft in waiting:
        if draft.created_at < now - timedelta(minutes=window):
            await duplicates.settle(db, draft.id, duplicates.Outcome.SKIPPED)
            await db.delete(draft)
            skipped += 1
            continue
        draft.status = DraftStatus.CONVERTING
        released.append(draft.id)
    await db.execute(update(User).where(User.id == user_id).values(master_channel_alerted_at=None))
    await db.commit()
    for draft_id in released:
        await jobs.defer_send_preview(draft_id)
    if skipped:
        await jobs.defer_held_drafts_note(user_id, skipped=skipped, window_minutes=window)
    if waiting:
        with log_context(operator_id=user_id, released=len(released), skipped=skipped):
            logger.info("held drafts released")


async def recheck_held(
    sessionmaker: async_sessionmaker[AsyncSession], telegram: TelegramClient, jobs: Jobs
) -> None:
    """Look again at every master channel that has drafts held for it (/tick). One the
    bot couldn't post in is checked, and gets its held drafts if the bot can post again;
    one that works gets them at once (a draft held just as it started working)."""
    async with sessionmaker() as db:
        waiting_for = (
            await db.execute(
                select(MasterChannel.user_id, MasterChannel.status).where(
                    select(Draft.id)
                    .where(Draft.user_id == MasterChannel.user_id, Draft.status == DraftStatus.HELD)
                    .exists(),
                )
            )
        ).all()
    for user_id, status in waiting_for:
        async with sessionmaker() as db:
            with log_context(operator_id=user_id):
                if status == ChannelStatus.OK:
                    await release_held(db, jobs, user_id)
                    continue
                try:
                    await reverify(db, telegram, jobs, user_id=user_id)
                except NoMasterChannel:
                    continue
                except channels.TelegramUnavailable:
                    logger.info("master channel not rechecked: Telegram didn't answer")


def alert_text(master: MasterChannel | None) -> str | None:
    """What to tell the operator about held drafts; None if nothing is wrong any more."""
    if master is None:
        return NO_MASTER_CHANNEL_ALERT
    if master.status == ChannelStatus.OK:
        return None
    if master.status == ChannelStatus.PUBLIC:
        return (
            f"⚠ Drafts are waiting: your master channel {master.title} is public, so anyone "
            "could read them. Set its type to Private in Telegram, then press Re-verify in "
            "the portal → Master channel."
        )
    return (
        f"⚠ Drafts are waiting: the bot can't post in your master channel {master.title}. "
        "Make it an admin there with “Post messages” again, then press Re-verify in the "
        "portal → Master channel."
    )


def skipped_note_text(*, skipped: int, window_minutes: int) -> str:
    drafts = "draft" if skipped == 1 else "drafts"
    return (
        f"Your master channel is working again; skipped {skipped} {drafts} held longer "
        f"than {window_minutes} min."
    )


@tasks.task(name="master_channel_alert", pass_context=True)
async def master_channel_alert_job(context: procrastinate.JobContext, user_id: str) -> None:
    """Tell the operator, in the operator chat, that drafts are held and what to do."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    async with sessionmaker() as db:
        chat_id = await identity.telegram_user_id_of(db, uuid.UUID(user_id))
        text = alert_text(await of(db, uuid.UUID(user_id)))
        if text is None:
            # Nothing is wrong any more: this was no outage, so the next one alerts.
            await db.execute(
                update(User)
                .where(User.id == uuid.UUID(user_id))
                .values(master_channel_alerted_at=None)
            )
            await db.commit()
    if chat_id is None or text is None:
        return
    with (
        log_context(operator_id=user_id),
        telegram_tasks.permanent_errors_ignored("master channel alert not sent"),
    ):
        await telegram.send_message(chat_id, text)


@tasks.task(name="held_drafts_note", pass_context=True)
async def held_drafts_note_job(
    context: procrastinate.JobContext, user_id: str, skipped: int, window_minutes: int
) -> None:
    """Tell the operator, in the operator chat, how many held drafts were too old."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    telegram: TelegramClient = dependencies["telegram"]
    async with sessionmaker() as db:
        chat_id = await identity.telegram_user_id_of(db, uuid.UUID(user_id))
    if chat_id is None:
        return
    with (
        log_context(operator_id=user_id),
        telegram_tasks.permanent_errors_ignored("held drafts note not sent"),
    ):
        await telegram.send_message(
            chat_id, skipped_note_text(skipped=skipped, window_minutes=window_minutes)
        )
