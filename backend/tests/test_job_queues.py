"""Jobs run side by side (campaign-burst ticket 02): conversion, publishing and quick
replies each have a queue and a worker of their own, so one never waits behind another,
and several publish jobs together still keep to Telegram's limits."""

import asyncio
from collections.abc import Callable

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.config import Settings
from app.main import create_app
from tests.conftest import OPERATOR_TELEGRAM_ID, TICK_SECRET, LogIn, RunJobs, Webhook
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.review_helpers import CHANNELS, forward_and_review, operator_with_channels, press
from tests.updates import forwarded_post

FIRST, SECOND = CHANNELS
# Scheduling jitter allowed when checking a wait happened.
SLACK = 0.05


def posts_received_by(fake: FakeTelegram, chat_id: int) -> list[SentRequest]:
    return [
        r
        for r in fake.requests
        if r.delivered and r.method.startswith("send") and r.payload.get("chat_id") == chat_id
    ]


async def happens(condition: Callable[[], bool], *, within: float = 3.0) -> bool:
    """Whether `condition` comes true within so many seconds."""
    try:
        async with asyncio.timeout(within):
            while not condition():  # noqa: ASYNC110 (what is watched has no event)
                await asyncio.sleep(0.01)
    except TimeoutError:
        return False
    return True


async def a_draft_approved_while_others_convert(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake: FakeTelegram
) -> None:
    """One draft reviewed and approved with Publish now, behind twelve posts forwarded
    just before the press: their conversions are queued ahead of everything the press
    queues, and are more than all the workers together run at once."""
    await operator_with_channels(log_in, fake)
    summary = await forward_and_review(
        send_update, run_jobs, fake, forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal 0")
    )
    for i in range(1, 13):
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}"))
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)


def during_every_conversion(fake: FakeTelegram, condition: Callable[[], bool]) -> list[bool]:
    """Hold every conversion (at the moment it removes its "Converting…" message, which
    only a conversion does) until `condition` comes true or time runs out. The list gets
    which, per conversion. Were conversions sharing their worker with other jobs, they
    would fill it and the condition would never come true."""
    seen: list[bool] = []

    async def hold() -> None:
        fake.while_next("deleteMessage", hold)
        seen.append(await happens(condition, within=1.0 if False in seen else 3.0))

    fake.while_next("deleteMessage", hold)
    return seen


async def test_a_button_is_answered_while_posts_are_still_converting(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await a_draft_approved_while_others_convert(log_in, send_update, run_jobs, fake_telegram)
    answered = during_every_conversion(
        fake_telegram, lambda: bool(fake_telegram.calls("answerCallbackQuery"))
    )

    await run_workers()

    assert answered and all(answered)


async def test_publishing_starts_while_posts_are_still_converting(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await a_draft_approved_while_others_convert(log_in, send_update, run_jobs, fake_telegram)
    published = during_every_conversion(
        fake_telegram,
        lambda: all(posts_received_by(fake_telegram, chat_id) for chat_id in CHANNELS),
    )

    await run_workers()

    assert published and all(published)


async def approve_all_at_once(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake: FakeTelegram, drafts: int
) -> None:
    """So many drafts reviewed, then all approved before any is published: their publish
    jobs are queued together."""
    await operator_with_channels(log_in, fake)
    for i in range(drafts):
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}"))
    await run_jobs()
    for summary in fake.review_summaries():
        await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)


@pytest.mark.settings(publishing_channel_interval_seconds=0.3, jobs_publishing_concurrency=4)
async def test_publish_jobs_running_together_keep_a_channel_to_one_message_per_interval(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=4)

    await run_workers()

    for chat_id in CHANNELS:
        times = [r.at for r in posts_received_by(fake_telegram, chat_id)]
        assert len(times) == 4
        assert all(b - a >= 0.3 - SLACK for a, b in zip(times, times[1:], strict=False))


@pytest.mark.settings(
    publishing_channel_interval_seconds=0,
    publishing_channel_max_per_window=2,
    publishing_channel_window_seconds=0.6,
    jobs_publishing_concurrency=4,
)
async def test_publish_jobs_running_together_keep_a_channel_to_its_messages_per_window(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=4)

    await run_workers()

    for chat_id in CHANNELS:
        times = [r.at for r in posts_received_by(fake_telegram, chat_id)]
        assert len(times) == 4
        # Never a third message within the window of the first of any three.
        assert all(c - a >= 0.6 - SLACK for a, c in zip(times, times[2:], strict=False))


@pytest.mark.settings(
    publishing_channel_interval_seconds=0,
    publishing_bot_max_per_second=3,
    jobs_publishing_concurrency=4,
)
async def test_publish_jobs_running_together_keep_the_bot_to_its_overall_rate(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=4)

    await run_workers()

    times = sorted(r.at for chat_id in CHANNELS for r in posts_received_by(fake_telegram, chat_id))
    assert len(times) == 8
    # Never a fourth message within a second of the first of any four.
    assert all(d - a >= 1.0 - SLACK for a, d in zip(times, times[3:], strict=False))


async def test_a_draft_is_never_published_by_two_jobs_at_once(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    client: httpx.AsyncClient,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=1)
    overlapped: list[bool] = []

    async def tick_while_publishing() -> None:
        # The tick queues publishing again for a draft it finds half-published. That
        # second job would send to the second channel while this one is held at the first.
        tick = await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})
        tick.raise_for_status()
        overlapped.append(
            await happens(lambda: bool(posts_received_by(fake_telegram, SECOND)), within=1.0)
        )

    fake_telegram.while_next("getChatMember", tick_while_publishing)

    # The workers as production runs them: they pick up a job queued while another runs.
    app.state.jobs.start_worker()

    assert await happens(
        lambda: all(posts_received_by(fake_telegram, chat_id) for chat_id in CHANNELS)
    )
    assert overlapped == [False]
    await asyncio.sleep(0.3)
    assert [len(posts_received_by(fake_telegram, chat_id)) for chat_id in CHANNELS] == [1, 1]


async def test_jobs_that_succeeded_leave_nothing_behind(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=2)

    await run_workers()

    assert len(posts_received_by(fake_telegram, FIRST)) == 2
    async with app.state.sessionmaker() as db:
        kept = (await db.execute(text("SELECT task_name, status FROM procrastinate_jobs"))).all()
    assert kept == []


async def test_a_job_whose_process_was_killed_does_not_keep_its_draft_locked(
    app: FastAPI,
    settings: Settings,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await approve_all_at_once(log_in, send_update, run_jobs, fake_telegram, drafts=1)
    # The process was killed outright while running the publish job: the job is left as
    # running, by a worker that no longer exists.
    async with app.state.sessionmaker() as db:
        await db.execute(
            text("UPDATE procrastinate_jobs SET status = 'doing' WHERE task_name = 'publish'")
        )
        await db.commit()

    restarted = create_app(settings)
    async with restarted.router.lifespan_context(restarted):
        await restarted.state.jobs.run_until_idle()

    assert [len(posts_received_by(fake_telegram, chat_id)) for chat_id in CHANNELS] == [1, 1]
