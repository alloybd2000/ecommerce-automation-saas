"""The master channel under a burst (campaign-burst ticket 03): what the bot sends there
keeps to Telegram's limits like a delivery does, a 429 is waited out without using up the
job's retries, and a draft whose job was lost is picked up again by the tick."""

import asyncio
import time

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    TICK_SECRET,
    LogIn,
    RunJobs,
    Webhook,
    master_channel_of,
)
from tests.fake_daraz import FakeDaraz
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.review_helpers import forward_and_review, operator_with_channels, press, summary_edits
from tests.test_auto_publish import DESTINATIONS, published_to
from tests.test_listened_posts import DEALS_BD, daraz_post, deliver
from tests.test_master_channel_auto_publish import (
    auto_listening_with_master_channel,
    in_master_channel,
)
from tests.updates import forwarded_post

MASTER = master_channel_of(OPERATOR_TELEGRAM_ID)
# Scheduling jitter allowed when checking a wait happened.
SLACK = 0.05


def sent_to_master(fake: FakeTelegram) -> list[SentRequest]:
    return [
        r
        for r in fake.requests
        if r.delivered and r.method.startswith("send") and r.payload.get("chat_id") == MASTER
    ]


def converting_messages(fake: FakeTelegram) -> list[SentRequest]:
    return [r for r in sent_to_master(fake) if r.payload.get("text") == "Converting…"]


async def forward(send_update: Webhook, posts: int) -> None:
    for i in range(posts):
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}"))


@pytest.mark.settings(master_channel_interval_seconds=0.2)
async def test_the_master_channel_gets_at_most_one_message_per_interval(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=3)

    await run_jobs()

    # Per draft: "Converting…", the post, the review summary.
    times = [r.at for r in sent_to_master(fake_telegram)]
    assert len(times) == 9
    assert all(b - a >= 0.2 - SLACK for a, b in zip(times, times[1:], strict=False))


@pytest.mark.settings(master_channel_max_per_window=3, master_channel_window_seconds=3.5)
async def test_a_draft_that_must_wait_long_for_the_master_channel_frees_the_worker(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=2)

    started = time.monotonic()
    await run_jobs()
    worker_free_after = time.monotonic() - started
    shown_at_first = len(fake_telegram.review_summaries())
    await asyncio.sleep(3.6)
    await run_jobs()

    # The first draft's three messages fill the window; the second waits for the next.
    assert worker_free_after < 2.0
    assert shown_at_first == 1
    assert len(fake_telegram.review_summaries()) == 2


async def test_a_rate_limited_draft_is_shown_however_often_telegram_says_to_wait(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    # More 429s than the three retries a job has for other failures.
    for _ in range(5):
        fake_telegram.fail_next(
            "sendMessage", status=429, description="Too Many Requests: retry after 0", retry_after=0
        )
    await forward(send_update, posts=1)

    await run_jobs()

    assert len(fake_telegram.review_summaries()) == 1


async def lose_the_jobs(app: FastAPI) -> None:
    """The queued jobs are gone, as when one fails for good or its process dies."""
    async with app.state.sessionmaker() as db:
        await db.execute(text("DELETE FROM procrastinate_jobs"))
        await db.commit()


@pytest.mark.settings(converting_stuck_after_seconds=0)
async def test_tick_picks_up_a_draft_left_converting(
    app: FastAPI,
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=1)
    await lose_the_jobs(app)
    await run_jobs()
    shown_before_the_tick = len(fake_telegram.review_summaries())

    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()

    assert shown_before_the_tick == 0
    assert len(fake_telegram.review_summaries()) == 1


@pytest.mark.settings(converting_stuck_after_seconds=0)
async def test_tick_does_not_convert_twice_a_draft_whose_job_is_still_waiting(
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=1)

    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()

    assert len(converting_messages(fake_telegram)) == 1
    assert len(fake_telegram.review_summaries()) == 1


async def test_tick_leaves_a_draft_that_only_just_started_converting(
    app: FastAPI,
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=1)
    await lose_the_jobs(app)

    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()

    # Not yet stuck by the default measure (minutes): its job may be about to run.
    assert fake_telegram.review_summaries() == []


@pytest.mark.settings(converting_message_max_waiting=2)
async def test_in_a_deep_queue_drafts_are_shown_without_a_converting_message(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=4)

    await run_jobs()

    # Four are waiting when the first starts and three when the second does: more than
    # two. The last two start with two or fewer waiting, and say "Converting…".
    assert len(converting_messages(fake_telegram)) == 2
    assert len(fake_telegram.review_summaries()) == 4


@pytest.mark.settings(converting_stuck_after_seconds=0.3)
async def test_a_draft_picked_up_by_one_tick_is_left_alone_by_the_next(
    app: FastAPI,
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=1)
    await lose_the_jobs(app)
    await asyncio.sleep(0.35)

    # The job the first tick queues is lost too: the next tick, right after, does not
    # queue another. One that long after the first does.
    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await lose_the_jobs(app)
    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()
    shown_right_after = len(fake_telegram.review_summaries())
    await asyncio.sleep(0.35)
    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()

    assert shown_right_after == 0
    assert len(fake_telegram.review_summaries()) == 1


async def test_a_rate_limited_delivery_is_sent_however_often_telegram_says_to_wait(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await operator_with_channels(log_in, fake_telegram)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal!")
    )
    # More 429s than the three retries a publish job has for other failures.
    for _ in range(5):
        fake_telegram.fail_next(
            "sendMessage", status=429, description="Too Many Requests: retry after 0", retry_after=0
        )

    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


@pytest.mark.settings(
    telegram_bot_username="helper_test_bot",
    master_channel_max_per_window=2,
    master_channel_window_seconds=3.5,
)
async def test_a_full_master_channel_does_not_hold_up_an_auto_published_draft(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)
    published_at_once = sorted(published_to(fake_telegram))
    shown_at_once = len(in_master_channel(fake_telegram))
    await asyncio.sleep(3.6)
    await run_jobs()

    # "Converting…" takes one of the master channel's two turns. The post and its result
    # line go together, so they wait for the next two, and the destination channels
    # don't wait for them.
    assert published_at_once == sorted(DESTINATIONS)
    assert shown_at_once == 0
    post, result = in_master_channel(fake_telegram)
    assert result["text"].startswith("✅ Auto-published")


@pytest.mark.settings(master_channel_max_per_window=4, master_channel_window_seconds=3.5)
async def test_drafts_waiting_for_the_master_channel_are_shown_whole_and_in_turn(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await forward(send_update, posts=3)

    await run_jobs()
    shown_at_once = len(fake_telegram.review_summaries())
    for _ in range(12):
        if len(fake_telegram.review_summaries()) == 3:
            break
        await asyncio.sleep(1.0)
        await run_jobs()

    # The first draft's three messages and the second's "Converting…" fill the window.
    # The third says nothing while it converts: the channel has no turn free soon.
    assert shown_at_once == 1
    assert len(converting_messages(fake_telegram)) == 2
    # Each draft that waited is shown whole at its turn: its post, and its review summary
    # right under it, never another draft's message in between.
    shown = [r for r in sent_to_master(fake_telegram) if r.payload.get("text") != "Converting…"]
    posts = [r.payload["text"].split("\n")[0] for r in shown[0::2]]
    assert posts == ["Deal 0", "Deal 1", "Deal 2"]
    assert all("reply_markup" in r.payload for r in shown[1::2])
    assert len(shown) == 6
