"""The channel registry: an operator's destination channels and whether the bot can post
in them."""

import re
import uuid
from collections.abc import Awaitable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Channel, ListenedChannel, MasterChannel
from app.telegram.client import TelegramClient, TelegramError

UNREACHABLE = (
    "The bot can't reach this channel. Check the @username or chat ID, and that the bot "
    "is in the channel as an admin."
)

BOT_CANNOT_POST = (
    "The bot isn't an admin of this channel with the right to post messages. Add the bot "
    "as an admin with “Post messages”, then try again."
)

OPERATOR_CANNOT_POST = (
    "You aren't an admin of this channel with the right to post messages, so you can't "
    "register it. Only the channel's own admins can."
)


NOT_A_CHANNEL_REFERENCE = "Enter the channel's @username or chat ID (such as -1001234567890)."
ALREADY_REGISTERED = "This channel is already registered."
IS_MASTER_CHANNEL = (
    "This is your master channel, where drafts are reviewed. It can't also be a destination "
    "channel."
)
NOT_A_CHANNEL = (
    "This is not a channel. The bot publishes only to Telegram channels, not to groups or "
    "private chats."
)

# Telegram usernames: 5-32 characters, letters, digits and underscores, starting with a
# letter. Chat IDs: integers (channels' are negative, -100…).
_USERNAME = re.compile(r"@?([A-Za-z][A-Za-z0-9_]{4,31})")
_CHAT_ID = re.compile(r"-?\d{1,20}")


class AlreadyRegistered(Exception):
    """The operator has already registered this channel."""

    reason = ALREADY_REGISTERED


class ChannelNotFound(Exception):
    """No such channel among this operator's channels."""


class TelegramUnavailable(Exception):
    """Telegram did not answer (network error, rate limit, server error); try again later."""

    def __init__(self, error: TelegramError) -> None:
        super().__init__(str(error))
        self.error = error


class RegistrationRefused(Exception):
    """The channel cannot be registered; `reason` says why, for the operator."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ChannelStatus(StrEnum):
    OK = "ok"
    BOT_NOT_ADMIN = "bot_not_admin"
    UNREACHABLE = "unreachable"
    # A master channel only: it has an @username, so anyone could read the drafts.
    PUBLIC = "public"


async def list_channels(db: AsyncSession, user_id: uuid.UUID) -> list[Channel]:
    return list(
        await db.scalars(
            select(Channel).where(Channel.user_id == user_id).order_by(Channel.created_at)
        )
    )


async def register(
    db: AsyncSession,
    telegram: TelegramClient,
    *,
    user_id: uuid.UUID,
    operator_telegram_id: int,
    channel: str,
) -> Channel:
    """Register a destination channel for an operator, if they and the bot may post there
    (`administered_channel`). Never their master channel."""
    chat = await administered_channel(
        telegram, operator_telegram_id=operator_telegram_id, channel=channel
    )
    is_master = await db.scalar(
        select(MasterChannel.id).where(
            MasterChannel.user_id == user_id, MasterChannel.chat_id == chat["id"]
        )
    )
    if is_master is not None:
        raise RegistrationRefused(IS_MASTER_CHANNEL)
    row: Channel | None = await db.scalar(
        insert(Channel)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            chat_id=chat["id"],
            title=chat.get("title", ""),
            username=chat.get("username"),
            status=ChannelStatus.OK,
            last_checked_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=[Channel.user_id, Channel.chat_id])
        .returning(Channel)
    )
    # A destination channel is never listened to: the listener would pick up the bot's
    # own posts and auto-publish them again.
    await db.execute(
        update(ListenedChannel)
        .where(ListenedChannel.user_id == user_id, ListenedChannel.chat_id == chat["id"])
        .values(listening=False)
    )
    await db.commit()
    if row is None:
        raise AlreadyRegistered
    return row


async def administered_channel(
    telegram: TelegramClient, *, operator_telegram_id: int, channel: str
) -> dict[str, Any]:
    """The channel the operator typed (@username or chat ID), as Telegram describes it.
    Both the bot and the operator must be admins who can post there, so that nobody can
    use a channel that is not theirs. Raises RegistrationRefused, TelegramUnavailable."""
    chat = await ask(telegram.get_chat(parse_reference(channel)))
    if chat is None:
        raise RegistrationRefused(UNREACHABLE)
    if chat.get("type") != "channel":
        raise RegistrationRefused(NOT_A_CHANNEL)
    bot = await ask(telegram.get_chat_member(chat["id"], telegram.bot_id))
    if bot is None:
        raise RegistrationRefused(UNREACHABLE)
    if not _can_post(bot):
        raise RegistrationRefused(BOT_CANNOT_POST)
    operator = await ask(telegram.get_chat_member(chat["id"], operator_telegram_id))
    if operator is None:
        raise RegistrationRefused(UNREACHABLE)
    if not _can_post(operator):
        raise RegistrationRefused(OPERATOR_CANNOT_POST)
    return chat


async def reverify(
    db: AsyncSession, telegram: TelegramClient, *, user_id: uuid.UUID, channel_id: uuid.UUID
) -> Channel:
    """Check again whether the bot can post in one of the operator's channels, and record
    the result (and the channel's current title and username)."""
    channel = await _own_channel(db, user_id, channel_id)
    chat = await ask(telegram.get_chat(channel.chat_id))
    if chat is None:
        record_status(channel, ChannelStatus.UNREACHABLE)
    else:
        record_status(channel, await bot_status(telegram, channel.chat_id))
        channel.title = chat.get("title", channel.title)
        channel.username = chat.get("username")
    await db.commit()
    return channel


async def remove(db: AsyncSession, *, user_id: uuid.UUID, channel_id: uuid.UUID) -> None:
    """Stop publishing to one of the operator's channels."""
    await db.delete(await _own_channel(db, user_id, channel_id))
    await db.commit()


def channel_problem_from(error: TelegramError) -> ChannelStatus | None:
    """What a refused post says about the channel, or None when the refusal is about the
    post itself (a bad caption, say) or a retry may succeed."""
    if error.bot_lost_the_chat:
        return ChannelStatus.UNREACHABLE
    if error.bot_lacks_rights:
        return ChannelStatus.BOT_NOT_ADMIN
    return None


def record_status(channel: Channel | MasterChannel, status: ChannelStatus) -> None:
    """What the latest check found; the caller commits."""
    channel.status = status
    channel.last_checked_at = datetime.now(UTC)


async def bot_status(telegram: TelegramClient, chat_id: int) -> ChannelStatus:
    """Whether the bot can still post in a registered channel (one Bot API call).
    Raises TelegramUnavailable when Telegram does not answer."""
    bot = await ask(telegram.get_chat_member(chat_id, telegram.bot_id))
    if bot is None:
        return ChannelStatus.UNREACHABLE
    return ChannelStatus.OK if _can_post(bot) else ChannelStatus.BOT_NOT_ADMIN


async def _own_channel(db: AsyncSession, user_id: uuid.UUID, channel_id: uuid.UUID) -> Channel:
    channel = await db.scalar(
        select(Channel).where(Channel.id == channel_id, Channel.user_id == user_id)
    )
    if channel is None:
        raise ChannelNotFound
    return channel


async def ask(call: Awaitable[dict[str, Any]]) -> dict[str, Any] | None:
    """Telegram's answer, or None when it refuses (the chat is gone, or the bot cannot see
    it). Raises TelegramUnavailable when Telegram does not answer."""
    try:
        return await call
    except TelegramError as error:
        if error.is_transient:
            raise TelegramUnavailable(error) from error
        return None


def parse_reference(typed: str) -> int | str:
    """The chat ID or "@username" the operator typed, as Telegram's `chat_id` takes it."""
    typed = typed.strip()
    if _CHAT_ID.fullmatch(typed):
        return int(typed)
    if match := _USERNAME.fullmatch(typed):
        return f"@{match.group(1)}"
    raise RegistrationRefused(NOT_A_CHANNEL_REFERENCE)


def _can_post(member: dict[str, Any]) -> bool:
    """A ChatMember who may post in a channel: its creator, or an admin with post rights."""
    status = member.get("status")
    return status == "creator" or (
        status == "administrator" and member.get("can_post_messages") is True
    )
