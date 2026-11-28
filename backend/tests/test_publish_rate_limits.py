"""Publishing keeps to Telegram's limits (ticket 06): per channel at most 1 message a
second and 20 a minute (an album counts once per item), and an overall rate for the
shared bot. The limits are shortened here."""

import asyncio
import time
from typing import Any

import pytest

from app.config import Settings
from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, RunJobs, Webhook
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.review_helpers import CHANNELS, operator_with_channels, press
from tests.updates import forwarded_album, forwarded_post

FIRST, SECOND = CHANNELS
# Scheduling jitter allowed when checking a wait happened.
SLACK = 0.05


@pytest.fixture
def settings(settings: Settings, request: pytest.FixtureRequest) -> Settings:
    marker = request.node.get_closest_marker("settings")
    return settings.model_copy(update=marker.kwargs if marker else {})


async def publish_one_after_another(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake: FakeTelegram,
    posts: list[list[dict[str, Any]]],
) -> None:
    """Forward each post (a list of updates: one, or an album's parts) and wait for its
    draft, then approve them all at once, in the order they were forwarded."""
    await operator_with_channels(log_in, fake)
    for updates in posts:
        for update in updates:
            await send_update(update)
        await run_jobs()
    for summary in fake.review_summaries():
        await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()


def posts_received_by(fake: FakeTelegram, chat_id: int) -> list[SentRequest]:
    return [
        r
        for r in fake.requests
        if r.delivered and r.method.startswith("send") and r.payload.get("chat_id") == chat_id
    ]


def text_posts(n: int) -> list[list[dict[str, Any]]]:
    return [[forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}")] for i in range(n)]


@pytest.mark.settings(publishing_channel_interval_seconds=0.3)
async def test_a_channel_gets_at_most_one_message_per_interval(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await publish_one_after_another(log_in, send_update, run_jobs, fake_telegram, text_posts(3))

    for chat_id in CHANNELS:
        times = [r.at for r in posts_received_by(fake_telegram, chat_id)]
        assert len(times) == 3
        assert all(b - a >= 0.3 - SLACK for a, b in zip(times, times[1:], strict=False))


@pytest.mark.settings(publishing_channel_interval_seconds=0.2)
async def test_an_album_counts_once_per_item(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    album = forwarded_album(OPERATOR_TELEGRAM_ID, ["p0", "p1", "p2"])
    await publish_one_after_another(
        log_in,
        send_update,
        run_jobs,
        fake_telegram,
        [album, *text_posts(1)],
    )

    album_send, text_send = posts_received_by(fake_telegram, FIRST)
    assert album_send.method == "sendMediaGroup"
    assert text_send.at - album_send.at >= 3 * 0.2 - SLACK


@pytest.mark.settings(
    publishing_channel_interval_seconds=0,
    publishing_channel_max_per_window=2,
    publishing_channel_window_seconds=0.6,
)
async def test_a_channel_gets_at_most_so_many_messages_per_window(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await publish_one_after_another(log_in, send_update, run_jobs, fake_telegram, text_posts(3))

    first, second, third = (r.at for r in posts_received_by(fake_telegram, FIRST))
    assert second - first < 0.3
    assert third - first >= 0.6 - SLACK


@pytest.mark.settings(publishing_channel_interval_seconds=0, publishing_bot_max_per_second=3)
async def test_the_bot_as_a_whole_keeps_to_its_overall_rate(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await publish_one_after_another(log_in, send_update, run_jobs, fake_telegram, text_posts(2))

    times = sorted(r.at for chat_id in CHANNELS for r in posts_received_by(fake_telegram, chat_id))
    assert len(times) == 4
    assert times[3] - times[0] >= 1.0 - SLACK


@pytest.mark.settings(
    publishing_channel_interval_seconds=0,
    publishing_channel_max_per_window=1,
    publishing_channel_window_seconds=1.0,
)
async def test_a_channel_at_its_limit_does_not_hold_up_the_others(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    # The first channel gets a post, then a second channel is registered: the next post
    # finds the first channel at its limit and the second one free.
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    for chat_id, username in CHANNELS.items():
        fake_telegram.add_channel(chat_id, title=username, username=username)
        fake_telegram.set_member(chat_id, fake_telegram.bot_id, "administrator")
        fake_telegram.set_member(chat_id, OPERATOR_TELEGRAM_ID, "administrator")
    (await portal.register("@deals_one")).raise_for_status()

    async def publish(text: str) -> None:
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=text))
        await run_jobs()
        summary = fake_telegram.review_summaries()[-1]
        await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
        await run_jobs()

    await publish("Deal 1")
    (await portal.register("@deals_two")).raise_for_status()
    await publish("Deal 2")

    second_post_to_first = posts_received_by(fake_telegram, FIRST)[1]
    [post_to_second] = posts_received_by(fake_telegram, SECOND)
    assert post_to_second.at < second_post_to_first.at


@pytest.mark.settings(
    publishing_channel_interval_seconds=0,
    publishing_channel_max_per_window=1,
    publishing_channel_window_seconds=3.5,
)
async def test_a_long_wait_frees_the_worker_and_the_post_follows_later(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    started = time.monotonic()
    await publish_one_after_another(log_in, send_update, run_jobs, fake_telegram, text_posts(2))
    worker_free_after = time.monotonic() - started
    sent_at_first = len(posts_received_by(fake_telegram, FIRST))
    await asyncio.sleep(3.6)
    await run_jobs()

    assert worker_free_after < 2.0
    assert sent_at_first == 1
    assert len(posts_received_by(fake_telegram, FIRST)) == 2
