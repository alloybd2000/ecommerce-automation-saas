"""The publisher: sends an approved draft to each destination channel at most once, then
reports the result in the review summary and deletes the draft.

At most once: a delivery is committed as `sending` before its post is sent. It is sent
again only when the send certainly did not happen (Telegram refused it, or the
connection never opened). When that is unclear (no answer came back, or the process
died mid-send), it is reported as unknown rather than risking a second post.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import procrastinate
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import channels, drafts
from app.channels import ChannelStatus
from app.config import Settings
from app.drafts import DraftStatus
from app.jobs import MAX_RETRIES, Jobs, tasks
from app.log import log_context
from app.models import Channel, Delivery, Draft
from app.telegram.client import TelegramClient, TelegramError
from app.telegram.tasks import permanent_errors_ignored
from app.telegram.updates import ForwardedContent

logger = logging.getLogger(__name__)


class DeliveryStatus(StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    # The post may or may not have gone out; it is not sent again.
    UNKNOWN = "unknown"
    FAILED = "failed"


CHANNEL_PROBLEM = {
    ChannelStatus.BOT_NOT_ADMIN: "bot not admin",
    ChannelStatus.UNREACHABLE: "unreachable",
}
MAYBE_POSTED = "may have been posted; check the channel"


async def start(db: AsyncSession, draft: Draft) -> bool:
    """Queue one delivery per destination channel of the draft's operator and mark the
    draft publishing; the caller commits. False (and nothing changes) when the operator
    has no channels."""
    channel_ids = list(
        await db.scalars(
            select(Channel.id).where(Channel.user_id == draft.user_id).order_by(Channel.created_at)
        )
    )
    if not channel_ids:
        return False
    db.add_all(
        Delivery(draft_id=draft.id, channel_id=c, status=DeliveryStatus.QUEUED) for c in channel_ids
    )
    draft.status = DraftStatus.PUBLISHING
    return True


async def resume_interrupted(sessionmaker: async_sessionmaker[AsyncSession], jobs: Jobs) -> None:
    """Queue publishing again for drafts a previous process left half-published."""
    async with sessionmaker() as db:
        draft_ids = list(
            await db.scalars(select(Draft.id).where(Draft.status == DraftStatus.PUBLISHING))
        )
    for draft_id in draft_ids:
        await jobs.defer_publish(draft_id)
    if draft_ids:
        with log_context(drafts=len(draft_ids)):
            logger.info("resumed interrupted publishing")


@tasks.task(name="publish", pass_context=True)
async def publish_job(context: procrastinate.JobContext, draft_id: str) -> None:
    settings: Settings = context.additional_context["settings"]
    assert context.job is not None
    publisher = _Publisher(
        context.additional_context["sessionmaker"],
        context.additional_context["telegram"],
        uuid.UUID(draft_id),
        send_timeout=timedelta(seconds=settings.publishing_send_timeout_seconds),
    )
    with log_context(draft_id=draft_id):
        await publisher.show_progress()
        await publisher.settle_interrupted()
        while (claimed := await publisher.claim_next()) is not None:
            await publisher.deliver(claimed, last_attempt=context.job.attempts >= MAX_RETRIES)
        if not await publisher.finish():
            # Another process may still be sending; look again once it must have finished.
            await context.app.configure_task(
                "publish", schedule_in={"seconds": settings.publishing_send_timeout_seconds}
            ).defer_async(draft_id=draft_id)


@dataclass(frozen=True)
class _Claimed:
    delivery_id: uuid.UUID
    channel_id: uuid.UUID
    chat_id: int
    content: ForwardedContent


@dataclass(frozen=True)
class _Result:
    status: DeliveryStatus
    last_error: str | None
    channel_name: str

    @property
    def line(self) -> str:
        if self.status == DeliveryStatus.SENT:
            return f"✓ {self.channel_name}"
        if self.status == DeliveryStatus.UNKNOWN:
            return f"? {self.channel_name}: {MAYBE_POSTED}"
        return f"✗ {self.channel_name}: {self.last_error}"


@dataclass
class _Publisher:
    sessionmaker: async_sessionmaker[AsyncSession]
    telegram: TelegramClient
    draft_id: uuid.UUID
    send_timeout: timedelta

    async def show_progress(self) -> None:
        """Replace the review buttons with "Publishing…" in the summary."""
        async with self.sessionmaker() as db:
            draft = await db.get(Draft, self.draft_id)
            if draft is None or draft.summary_message_id is None:
                return
            total = await db.scalar(select(func.count()).where(Delivery.draft_id == self.draft_id))
        with permanent_errors_ignored("progress not shown"):
            await self.telegram.edit_message_text(
                draft.operator_chat_id, draft.summary_message_id, _progress(total or 0)
            )

    async def settle_interrupted(self) -> None:
        """A delivery still `sending` long after it started was interrupted: its post may
        or may not have gone out, so it is never sent again."""
        async with self.sessionmaker() as db:
            await db.execute(
                update(Delivery)
                .where(
                    Delivery.draft_id == self.draft_id,
                    Delivery.status == DeliveryStatus.SENDING,
                    Delivery.claimed_at <= datetime.now(UTC) - self.send_timeout,
                )
                .values(status=DeliveryStatus.UNKNOWN, last_error="interrupted while sending")
            )
            await db.commit()

    async def claim_next(self) -> _Claimed | None:
        """Mark the next queued delivery as sending, committed before anything is sent."""
        async with self.sessionmaker() as db:
            row = (
                await db.execute(
                    select(Delivery, Channel.chat_id, Draft.forwarded_content)
                    .join(Channel, Channel.id == Delivery.channel_id)
                    .join(Draft, Draft.id == Delivery.draft_id)
                    .where(
                        Delivery.draft_id == self.draft_id,
                        Delivery.status == DeliveryStatus.QUEUED,
                    )
                    .order_by(Channel.created_at, Channel.id)
                    .limit(1)
                    .with_for_update(of=Delivery, skip_locked=True)
                )
            ).one_or_none()
            if row is None:
                return None
            delivery: Delivery = row[0]
            delivery.status = DeliveryStatus.SENDING
            delivery.claimed_at = datetime.now(UTC)
            delivery.attempts += 1
            await db.commit()
            return _Claimed(
                delivery.id,
                delivery.channel_id,
                row.chat_id,
                ForwardedContent.from_json(row.forwarded_content),
            )

    async def deliver(self, claimed: _Claimed, *, last_attempt: bool) -> None:
        """Re-check the bot's rights, then send. A transient error before anything was
        sent queues the delivery again and re-raises, so the job's retry policy
        (app.jobs.TransientErrorRetry) runs it later."""
        try:
            status = await channels.bot_status(self.telegram, claimed.chat_id)
        except channels.TelegramUnavailable as unavailable:
            await self._not_sent(claimed, unavailable.error, last_attempt)
            if last_attempt:
                return
            raise unavailable.error from None
        await self._record_channel_status(claimed.channel_id, status)
        if status is not ChannelStatus.OK:
            await self._settle(claimed.delivery_id, DeliveryStatus.FAILED, CHANNEL_PROBLEM[status])
            return
        try:
            message_id = await drafts.send_post(self.telegram, claimed.chat_id, claimed.content)
        except TelegramError as error:
            if error.outcome_unknown:
                await self._settle(claimed.delivery_id, DeliveryStatus.UNKNOWN, error.description)
                return
            await self._not_sent(claimed, error, last_attempt)
            if error.is_transient and not last_attempt:
                raise
            return
        await self._settle(claimed.delivery_id, DeliveryStatus.SENT, message_ids=[message_id])

    async def finish(self) -> bool:
        """Once every delivery has finished: show the result in the review summary and
        delete the draft with its deliveries. False while a delivery is still sending."""
        async with self.sessionmaker() as db:
            draft = await db.get(Draft, self.draft_id, with_for_update=True)
            if draft is None:
                return True
            rows = (
                await db.execute(
                    select(Delivery.status, Delivery.last_error, Channel.title, Channel.username)
                    .join(Channel, Channel.id == Delivery.channel_id)
                    .where(Delivery.draft_id == self.draft_id)
                    .order_by(Channel.created_at, Channel.id)
                )
            ).all()
            if any(r.status in (DeliveryStatus.QUEUED, DeliveryStatus.SENDING) for r in rows):
                return False
            results = [
                _Result(DeliveryStatus(r.status), r.last_error, _name(r.title, r.username))
                for r in rows
            ]
            draft.status = _draft_outcome(results)
            if draft.summary_message_id is not None:
                with permanent_errors_ignored("publishing result not shown"):
                    await self.telegram.edit_message_text(
                        draft.operator_chat_id, draft.summary_message_id, _report(results)
                    )
            await db.delete(draft)
            await db.commit()
            sent = sum(1 for r in results if r.status == DeliveryStatus.SENT)
            with log_context(status=draft.status, sent=sent, channels=len(results)):
                logger.info("draft finished")
            return True

    async def _record_channel_status(self, channel_id: uuid.UUID, status: ChannelStatus) -> None:
        async with self.sessionmaker() as db:
            channel = await db.get(Channel, channel_id)
            if channel is not None:
                channels.record_status(channel, status)
                await db.commit()

    async def _not_sent(self, claimed: _Claimed, error: TelegramError, last_attempt: bool) -> None:
        """Nothing went out: queue it for the job's retry, unless retrying cannot help."""
        retry = error.is_transient and not last_attempt
        status = DeliveryStatus.QUEUED if retry else DeliveryStatus.FAILED
        await self._settle(claimed.delivery_id, status, error.description)

    async def _settle(
        self,
        delivery_id: uuid.UUID,
        status: DeliveryStatus,
        error: str | None = None,
        *,
        message_ids: list[int] | None = None,
    ) -> None:
        values: dict[str, object] = {"status": status, "last_error": error}
        if message_ids is not None:
            values["message_ids"] = message_ids
        async with self.sessionmaker() as db:
            await db.execute(update(Delivery).where(Delivery.id == delivery_id).values(**values))
            await db.commit()


def _draft_outcome(results: list[_Result]) -> DraftStatus:
    if all(r.status == DeliveryStatus.SENT for r in results):
        return DraftStatus.PUBLISHED
    if all(r.status == DeliveryStatus.FAILED for r in results):
        return DraftStatus.FAILED
    return DraftStatus.PARTIALLY_PUBLISHED


def _progress(total: int) -> str:
    return f"Publishing to {total} channel{'s' if total != 1 else ''}…"


def _report(results: list[_Result]) -> str:
    sent = sum(1 for r in results if r.status == DeliveryStatus.SENT)
    total = len(results)
    if sent == total:
        headline = f"Published to {total} channel{'s' if total != 1 else ''} ✓"
    elif all(r.status == DeliveryStatus.FAILED for r in results):
        headline = "Publishing failed"
    else:
        headline = f"Published to {sent} of {total} channels"
    return "\n".join([headline, *(r.line for r in results)])


def _name(title: str, username: str | None) -> str:
    return f"{title} (@{username})" if username else title
