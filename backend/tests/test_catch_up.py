"""Catch-up after downtime (sprint 2 ticket 06): when the listener (re)starts, it picks up
the posts it missed in each listened channel, if at most 30 minutes old."""

import time

import pytest

from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, RunJobs, Webhook, master_channel_of
from tests.fake_mtproto import FakeMtproto, FakePost
from tests.fake_telegram import FakeTelegram
from tests.test_listened_posts import (
    DEALS_BD,
    GADGET_DEALS,
    PHONE,
    daraz_post,
    deliver,
    listening,
    summaries_to,
)

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")


def ago(minutes: float) -> int:
    return int(time.time() - minutes * 60)


async def restart(fake: FakeMtproto) -> None:
    """The listener loses its connection and starts again, catching up."""
    await fake.drop_connection(PHONE)
    await fake.wait_listening(PHONE)


def offline_lines(fake: FakeTelegram) -> list[str]:
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == OPERATOR_TELEGRAM_ID and "offline" in p["text"]
    ]


async def test_posts_missed_for_ten_minutes_become_drafts_in_order(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    for message_id, minutes in [(1, 12), (2, 11), (3, 10)]:
        fake_mtproto.post_unheard(DEALS_BD, daraz_post(message_id, date=ago(minutes)))

    await restart(fake_mtproto)
    await deliver(fake_mtproto, send_update, run_jobs)

    assert [f.posts[0].message_id for f in fake_mtproto.forwards] == [1, 2, 3]
    assert len(summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))) == 3
    assert offline_lines(fake_telegram) == []


async def test_after_two_hours_only_recent_posts_are_picked_up_and_the_rest_counted(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    for message_id, minutes in [(1, 120), (2, 100), (3, 60), (4, 20), (5, 5)]:
        fake_mtproto.post_unheard(DEALS_BD, daraz_post(message_id, date=ago(minutes)))
    # Old chatter without a deal link is no skipped deal.
    fake_mtproto.post_unheard(DEALS_BD, FakePost(6, text="Good morning", date=ago(90)))

    await restart(fake_mtproto)
    await deliver(fake_mtproto, send_update, run_jobs)

    assert [f.posts[0].message_id for f in fake_mtproto.forwards] == [4, 5]
    [line] = offline_lines(fake_telegram)
    assert line == "Listener was offline about 2 h; skipped 3 posts older than 30 min."


async def test_a_channel_switched_on_for_the_first_time_has_no_backlog(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    portal = await listening(log_in, fake_mtproto)
    fake_mtproto.post_unheard(GADGET_DEALS, daraz_post(7, date=ago(5)))

    switched = await portal.set_listened_channel(GADGET_DEALS, listening=True)
    assert switched.status_code == 200
    await restart(fake_mtproto)

    assert fake_mtproto.forwards == []


async def test_a_post_both_caught_up_and_heard_live_is_one_draft(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    missed = daraz_post(1, date=ago(1))
    fake_mtproto.post_unheard(DEALS_BD, missed)

    async def heard_live_too() -> None:
        fake_mtproto.during_history = None
        await fake_mtproto.post(DEALS_BD, missed)

    fake_mtproto.during_history = heard_live_too
    await restart(fake_mtproto)
    await deliver(fake_mtproto, send_update, run_jobs)

    assert len(fake_mtproto.forwards) == 1
    assert len(summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))) == 1


async def test_a_channel_switched_off_and_on_again_has_no_backlog_from_while_it_was_off(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)
    assert (await portal.set_listened_channel(DEALS_BD, listening=False)).status_code == 200
    fake_mtproto.post_unheard(DEALS_BD, daraz_post(1, date=ago(120)))
    fake_mtproto.post_unheard(DEALS_BD, daraz_post(2, date=ago(5)))

    assert (await portal.set_listened_channel(DEALS_BD, listening=True)).status_code == 200
    await restart(fake_mtproto)
    await run_jobs()

    assert fake_mtproto.forwards == []
    assert offline_lines(fake_telegram) == []
