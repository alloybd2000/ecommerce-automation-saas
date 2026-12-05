"""The operator's master channel: their own private channel that the bot posts every draft
into, where it is reviewed before it goes to the destination channels (ADR-0006).

One per operator, registered like a destination channel (the bot and the operator must be
admins who can post there), and never a destination channel or a listened channel: readers
must not see drafts, and the bot's posts must not come back in as new ones.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import channels
from app.channels import ChannelStatus, RegistrationRefused
from app.models import Channel, ListenedChannel, MasterChannel
from app.telegram.client import TelegramClient

IS_DESTINATION = (
    "This is one of your destination channels. Your master channel is where drafts are "
    "reviewed before they are published, so it has to be a separate, private channel."
)
IS_LISTENED = (
    "You are listening to this channel. Switch listening off for it first: the bot's "
    "posts there would be picked up again."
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


async def register(
    db: AsyncSession,
    telegram: TelegramClient,
    *,
    user_id: uuid.UUID,
    operator_telegram_id: int,
    channel: str,
) -> MasterChannel:
    """Make a channel the operator's master channel, in place of any they had. Raises
    RegistrationRefused (with the reason), channels.TelegramUnavailable."""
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
    return row


async def reverify(
    db: AsyncSession, telegram: TelegramClient, *, user_id: uuid.UUID
) -> MasterChannel:
    """Check again whether the bot can post in the operator's master channel, and record
    the result (and its current title and username). Raises NoMasterChannel,
    channels.TelegramUnavailable."""
    master = await of(db, user_id)
    if master is None:
        raise NoMasterChannel
    chat = await channels.ask(telegram.get_chat(master.chat_id))
    if chat is None:
        channels.record_status(master, ChannelStatus.UNREACHABLE)
    else:
        channels.record_status(master, await channels.bot_status(telegram, master.chat_id))
        master.title = chat.get("title", master.title)
        master.username = chat.get("username")
    await db.commit()
    return master


async def remove(db: AsyncSession, *, user_id: uuid.UUID) -> None:
    """The operator has no master channel any more. Raises NoMasterChannel."""
    master = await of(db, user_id)
    if master is None:
        raise NoMasterChannel
    await db.delete(master)
    await db.commit()
