"""Pickups: posts the listener heard in a listened channel and forwarded to the bot.

The listener side (`handle_post`) decides whether a post goes to the bot, records a pickup
and forwards it. The webhook side (`listener_owner`, `match_forward`) recognises the
forward when the bot receives it: it routes a listener account's forwards to its operator,
and tells a listened forward (and its channel) from one the operator made by hand, even
when the listener is the operator's own account.

Then the listener's copy goes from its chat with the bot. That needs both sides done: the
bot has stored the forward, and the listener has recorded the copy's message IDs (which
`forward` returns). Either can finish first, so the one finishing second queues the delete;
the pickup's row lock orders them.
"""

import asyncio
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import procrastinate
from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import connections
from app.identity import resolve_operator, telegram_user_id_of
from app.jobs import Jobs, tasks
from app.links.merchants import MerchantAdapter
from app.listener import connection
from app.listener.mtproto import ChannelPost, ChatKind, Client, LoginRefused, Refusal
from app.log import log_context
from app.models import (
    Channel,
    ListenedChannel,
    ListenerConnection,
    ListenerPickup,
    MasterChannel,
)

if TYPE_CHECKING:
    from app.listener.runtime import Listener

logger = logging.getLogger(__name__)

# Telegram asks to wait (FloodWait) at most this many times for one forward.
_FORWARD_ATTEMPTS = 3


@dataclass(frozen=True)
class ForwardingSettings:
    """What the listener needs to know to handle posts."""

    # The bot: where forwards go (its @username, or its user ID), and its user ID.
    forward_to: str | int
    bot_id: int
    adapters: Sequence[MerchantAdapter]
    flood_wait_max_seconds: float


def _merchants_of(post: ChannelPost, adapters: Sequence[MerchantAdapter]) -> set[str]:
    """The enabled merchants the post has links of."""
    return {adapter.id for adapter in adapters for url in post.urls if adapter.matches(url)}


def worth_forwarding(post: ChannelPost, forwarding: ForwardingSettings) -> bool:
    """A post with a link of an enabled merchant, and not the bot's own."""
    if forwarding.bot_id in (post.sender_id, post.via_bot_id):
        return False
    return bool(_merchants_of(post, forwarding.adapters))


async def may_use_bot(db: AsyncSession, user_id: uuid.UUID) -> int | None:
    """The operator's own Telegram user ID (their chat with the bot), while they may still
    use the bot; None once they are off the allowlist."""
    telegram_user_id = await telegram_user_id_of(db, user_id)
    if telegram_user_id is None or await resolve_operator(db, telegram_user_id) != user_id:
        return None
    return telegram_user_id


async def handle_post(
    sessionmaker: async_sessionmaker[AsyncSession],
    jobs: Jobs,
    client: Client,
    user_id: uuid.UUID,
    post: ChannelPost,
    forwarding: ForwardingSettings,
) -> None:
    """A post heard in one of the operator's chats: forward it to the bot if it is in a
    listened channel, not the bot's own, and has a link of an enabled merchant. Then the
    channel's last seen message is this one (catch-up starts after it), unless Telegram
    ended the session first (LoginRefused): catch-up after reconnecting finds it."""
    with log_context(operator_id=user_id, chat_id=post.chat_id, message_id=post.message_ids[0]):
        async with sessionmaker() as db:
            channel = (
                await db.execute(
                    select(ListenedChannel.id, ListenedChannel.kind).where(
                        ListenedChannel.user_id == user_id,
                        ListenedChannel.chat_id == post.chat_id,
                        ListenedChannel.listening,
                    )
                )
            ).one_or_none()
            if channel is None:
                return
            # Any post heard counts: it shows the listener is hearing the channel.
            await db.execute(
                update(ListenerConnection)
                .where(ListenerConnection.user_id == user_id)
                .values(last_post_at=datetime.now(UTC))
            )
            pickup_id = await _pick_up(
                db, user_id, channel.id, ChatKind(channel.kind), post, forwarding
            )
            await db.commit()
        if pickup_id is not None:
            await _forward_picked_up(sessionmaker, jobs, client, pickup_id, post, forwarding)
        await mark_seen(sessionmaker, user_id, post.chat_id, max(post.message_ids))


async def mark_seen(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    chat_id: int,
    message_id: int,
) -> None:
    """The listener has handled the channel's posts up to `message_id` (never backwards:
    live and catch-up posts may be handled out of order)."""
    async with sessionmaker() as db:
        await db.execute(
            update(ListenedChannel)
            .where(ListenedChannel.user_id == user_id, ListenedChannel.chat_id == chat_id)
            .values(
                last_seen_message_id=func.greatest(
                    func.coalesce(ListenedChannel.last_seen_message_id, 0), message_id
                )
            )
        )
        await db.commit()


async def _forward_picked_up(
    sessionmaker: async_sessionmaker[AsyncSession],
    jobs: Jobs,
    client: Client,
    pickup_id: uuid.UUID,
    post: ChannelPost,
    forwarding: ForwardingSettings,
) -> None:
    try:
        forwarded = await _forward(sessionmaker, client, pickup_id, post, forwarding)
    except Exception:
        # Whatever stopped it (the session ended, Telegram unreachable): the post is not
        # at the bot, so catch-up or hearing it again may pick it up.
        await _drop(sessionmaker, pickup_id)
        raise
    if forwarded is None:
        await _drop(sessionmaker, pickup_id)
        return
    async with sessionmaker() as db:
        matched = await db.scalar(
            update(ListenerPickup)
            .where(ListenerPickup.id == pickup_id)
            .values(forwarded_message_ids=forwarded)
            .returning(ListenerPickup.matched)
        )
        await db.commit()
    logger.info("listened post forwarded to the bot")
    if matched:
        # The bot had it already (the webhook can beat `forward` returning).
        await jobs.defer_delete_listener_forward(pickup_id)


async def _drop(sessionmaker: async_sessionmaker[AsyncSession], pickup_id: uuid.UUID) -> None:
    """Not at the bot: the post may be picked up again if heard again."""
    async with sessionmaker() as db:
        await db.execute(delete(ListenerPickup).where(ListenerPickup.id == pickup_id))
        await db.commit()


async def _pick_up(
    db: AsyncSession,
    user_id: uuid.UUID,
    channel_id: uuid.UUID,
    kind: ChatKind,
    post: ChannelPost,
    forwarding: ForwardingSettings,
) -> uuid.UUID | None:
    """Record the pickup of a post that should go to the bot; None if it shouldn't, or was
    picked up already (heard twice)."""
    # Never the operator's own destination channels: auto-publish would loop.
    is_destination = await db.scalar(
        select(Channel.id).where(Channel.user_id == user_id, Channel.chat_id == post.chat_id)
    )
    if is_destination is not None:
        logger.warning("listened channel is a destination channel; post skipped")
        return None
    # Nor their master channel: its posts are the bot's own drafts.
    is_master = await db.scalar(
        select(MasterChannel.id).where(
            MasterChannel.user_id == user_id, MasterChannel.chat_id == post.chat_id
        )
    )
    if is_master is not None:
        logger.warning("listened channel is the master channel; post skipped")
        return None
    if not worth_forwarding(post, forwarding):
        logger.debug("post without a merchant link, or the bot's own, skipped")
        return None
    if await may_use_bot(db, user_id) is None:
        logger.info("operator may no longer use the bot; post skipped")
        return None
    pickup_id: uuid.UUID | None = await db.scalar(
        insert(ListenerPickup)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            listened_channel_id=channel_id,
            chat_id=post.chat_id,
            message_id=post.message_ids[0],
            message_ids=list(post.message_ids),
            **_origin(post, kind),
        )
        .on_conflict_do_nothing(
            index_elements=[
                ListenerPickup.user_id,
                ListenerPickup.chat_id,
                ListenerPickup.message_id,
            ]
        )
        .returning(ListenerPickup.id)
    )
    if pickup_id is None:
        logger.info("post already picked up")
        return None
    # Its pickup stays, so a post heard again (live and in catch-up) is counted once.
    merchants = _merchants_of(post, forwarding.adapters)
    if await connections.skip_if_expired(db, user_id, merchants):
        # Nothing of it will be forwarded: counted as all matched, so the operator
        # forwarding the post by hand (from their own account, also the listener) is
        # not taken for the listener.
        await db.execute(
            update(ListenerPickup)
            .where(ListenerPickup.id == pickup_id)
            .values(matched=len(post.message_ids))
        )
        logger.info("post skipped: its merchants' connections are expired")
        return None
    return pickup_id


def _origin(post: ChannelPost, kind: ChatKind) -> dict[str, Any]:
    """The origin the bot will see on the listener's forward of the post: where a repost
    came from, else the channel post itself; only a date for a group's own post."""
    repost = post.forwarded_from
    if repost is not None:
        channel = repost.chat_id is not None
        return {
            "origin_chat_id": repost.chat_id,
            "origin_message_ids": list(repost.message_ids) if channel else None,
            "origin_date": repost.date,
        }
    if kind is ChatKind.CHANNEL:
        return {
            "origin_chat_id": post.chat_id,
            "origin_message_ids": list(post.message_ids),
            "origin_date": post.date,
        }
    return {"origin_chat_id": None, "origin_message_ids": None, "origin_date": post.date}


async def _forward(
    sessionmaker: async_sessionmaker[AsyncSession],
    client: Client,
    pickup_id: uuid.UUID,
    post: ChannelPost,
    forwarding: ForwardingSettings,
) -> list[int] | None:
    """Forward the post to the bot, waiting out short FloodWaits. None if it can't be;
    raises LoginRefused (SESSION_ENDED) when the session no longer works. Each attempt is
    recorded, so the forward is matched however long the waits were."""
    for _ in range(_FORWARD_ATTEMPTS):
        async with sessionmaker() as db:
            await db.execute(
                update(ListenerPickup)
                .where(ListenerPickup.id == pickup_id)
                .values(attempted_at=datetime.now(UTC))
            )
            await db.commit()
        try:
            return await client.forward(post.chat_id, post.message_ids, forwarding.forward_to)
        except LoginRefused as refused:
            if refused.refusal is Refusal.SESSION_ENDED:
                raise
            if refused.refusal is not Refusal.FLOOD_WAIT:
                logger.warning("listened post not forwarded: %s", refused.reason)
                return None
            if refused.wait_seconds > forwarding.flood_wait_max_seconds:
                logger.error(
                    "listened post given up: Telegram asks to wait %d s", refused.wait_seconds
                )
                return None
            await asyncio.sleep(refused.wait_seconds)
    logger.error("listened post given up: Telegram kept asking to wait")
    return None


async def listener_owner(db: AsyncSession, sender_id: int) -> tuple[uuid.UUID, int] | None:
    """The operator whose active listener account this Telegram user is, and their own
    Telegram user ID (their operator chat with the bot); None if it isn't one, or its
    operator may no longer use the bot."""
    user_id = await connection.owner_of_account(db, sender_id)
    if user_id is None:
        return None
    operator_telegram_id = await may_use_bot(db, user_id)
    if operator_telegram_id is None:
        return None
    return user_id, operator_telegram_id


@dataclass(frozen=True)
class MatchedForward:
    pickup_id: uuid.UUID
    listened_channel_id: uuid.UUID
    # Whether to delete the listener's copy now: the first of the forward's messages to
    # reach the bot, after the listener recorded the copy's IDs.
    delete_copy: bool


async def match_forward(
    db: AsyncSession,
    user_id: uuid.UUID,
    sender_id: int,
    message: dict[str, Any],
    *,
    within: timedelta,
) -> MatchedForward | None:
    """The listener's pickup a forward the bot received is for, if the operator's listener
    account sent it and it matches a recent pickup with messages not yet matched, on the
    origin recorded at pickup: by chat and message ID for a channel origin (the listened
    channel's own post, or the channel a repost came from), else by date (a forward from
    a group, or of a person, doesn't say which chat). Not committed: it commits with the
    draft."""
    if await connection.active_account(db, user_id) != sender_id:
        return None
    origin = message.get("forward_origin") or {}
    found: ColumnElement[bool]
    if origin.get("type") == "channel":
        chat_id = int((origin.get("chat") or {}).get("id", 0))
        found = (ListenerPickup.origin_chat_id == chat_id) & (
            ListenerPickup.origin_message_ids.contains([int(origin.get("message_id", 0))])
        )
    elif "date" in origin:
        found = (ListenerPickup.origin_date == int(origin["date"])) & (
            ListenerPickup.origin_chat_id.is_(None)
        )
    else:
        return None
    pickup = await db.scalar(
        select(ListenerPickup)
        .where(
            ListenerPickup.user_id == user_id,
            ListenerPickup.attempted_at > datetime.now(UTC) - within,
            ListenerPickup.matched < func.jsonb_array_length(ListenerPickup.message_ids),
            found,
        )
        .order_by(ListenerPickup.picked_up_at)
        .limit(1)
        .with_for_update()
    )
    if pickup is None:
        if sender_id == await telegram_user_id_of(db, user_id):
            # The operator's own account listens: a forward by hand is expected.
            logger.info("forward from the operator's own account matched no pickup")
        else:
            logger.warning("listener forward matched no pickup: taken as forwarded by hand")
        return None
    first = pickup.matched == 0
    pickup.matched += 1
    return MatchedForward(
        pickup.id, pickup.listened_channel_id, first and bool(pickup.forwarded_message_ids)
    )


async def prune(sessionmaker: async_sessionmaker[AsyncSession], *, keep: timedelta) -> None:
    async with sessionmaker() as db:
        await db.execute(
            delete(ListenerPickup).where(ListenerPickup.picked_up_at < datetime.now(UTC) - keep)
        )
        await db.commit()


@tasks.task(name="delete_listener_forward", pass_context=True)
async def delete_listener_forward_job(context: procrastinate.JobContext, pickup_id: str) -> None:
    """Delete the listener's forward from its own side of its chat with the bot. Best
    effort: a failure is logged, not retried."""
    dependencies = context.additional_context
    sessionmaker: async_sessionmaker[AsyncSession] = dependencies["sessionmaker"]
    listener: Listener = dependencies["listener"]
    async with sessionmaker() as db:
        pickup = await db.get(ListenerPickup, uuid.UUID(pickup_id))
    if pickup is None or not pickup.forwarded_message_ids:
        logger.info("listener forward not deleted: not known")
        return
    with log_context(operator_id=pickup.user_id):
        try:
            await listener.delete_forward(pickup.user_id, pickup.forwarded_message_ids)
        except Exception:
            logger.warning("listener forward not deleted", exc_info=True)
            return
        logger.info("listener forward deleted")
