"""A listener account's forwards to the bot go one at a time (campaign-burst ticket 04):
paced, paused as a whole when Telegram says to wait, and kept until they are made. A post
that waits longer than the operator's catch-up window is given up, and they are told."""

import asyncio
import time
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.listener.mtproto import LoginRefused, Refusal, TelegramUnreachable
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    LogIn,
    RunJobs,
)
from tests.fake_mtproto import FakeMtproto, FakePost
from tests.fake_telegram import FakeTelegram
from tests.test_listened_posts import (
    DEALS_BD,
    OTHER_LISTENER_ID,
    OTHER_PHONE,
    daraz_post,
    listening,
)

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")

# Scheduling jitter allowed when checking a wait happened.
SLACK = 0.05


def forwarded(fake: FakeMtproto) -> list[int]:
    """The message ID of each post forwarded to the bot, in the order they went."""
    return [f.posts[0].message_id for f in fake.forwards]


async def happens(condition: Callable[[], bool], *, within: float = 3.0) -> bool:
    """Whether `condition` comes true within so many seconds."""
    try:
        async with asyncio.timeout(within):
            while not condition():  # noqa: ASYNC110 (what is watched has no event)
                await asyncio.sleep(0.01)
    except TimeoutError:
        return False
    return True


async def post_at_once(fake: FakeMtproto, *message_ids: int) -> None:
    """Posts that arrive together, as in a campaign: each is heard before the one before
    it has been forwarded."""
    await asyncio.gather(*(fake.post(DEALS_BD, daraz_post(m)) for m in message_ids))


@pytest.mark.settings(listener_forward_gap_seconds=0.2)
async def test_posts_heard_together_are_forwarded_one_at_a_time_with_a_gap(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)

    await post_at_once(fake_mtproto, 1, 2, 3)

    assert sorted(forwarded(fake_mtproto)) == [1, 2, 3]
    times = [f.at for f in fake_mtproto.forwards]
    assert all(b - a >= 0.2 - SLACK for a, b in zip(times, times[1:], strict=False))


async def test_a_flood_wait_holds_up_every_forward_of_the_account(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=1))

    started = time.monotonic()
    await post_at_once(fake_mtproto, 1, 2, 3)

    # None goes while one waits: Telegram's wait is for the account, not for one post.
    assert sorted(forwarded(fake_mtproto)) == [1, 2, 3]
    assert min(f.at for f in fake_mtproto.forwards) - started >= 1.0 - SLACK


@pytest.mark.settings(listener_flood_wait_max_seconds=0, listener_check_seconds=0.1)
async def test_a_post_telegram_made_wait_too_long_for_is_forwarded_later_without_being_heard_again(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    # Longer than the listener waits within one forward: it lets go and comes back.
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=1))

    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    await fake_mtproto.post(DEALS_BD, daraz_post(2))
    forwarded_at_once = forwarded(fake_mtproto)

    assert forwarded_at_once == []
    assert await happens(lambda: len(fake_mtproto.forwards) == 2)
    assert forwarded(fake_mtproto) == [1, 2]


@pytest.mark.settings(listener_flood_wait_max_seconds=0, listener_check_seconds=0.1)
async def test_a_post_that_waited_past_the_catch_up_window_is_given_up_and_the_operator_told(
    app: FastAPI,
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=1))
    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    # It has waited longer than the operator's catch-up window (30 minutes).
    async with app.state.sessionmaker() as db:
        await db.execute(
            text("UPDATE listener_pickups SET picked_up_at = now() - interval '31 minutes'")
        )
        await db.commit()

    await asyncio.sleep(1.5)
    await run_jobs()

    assert forwarded(fake_mtproto) == []
    notes = [
        p["text"]
        for p in fake_telegram.posts("sendMessage")
        if p["chat_id"] == OPERATOR_TELEGRAM_ID
    ]
    assert notes == [
        "Telegram slowed your listener account down; skipped 1 post that waited more than 30 min."
    ]


@pytest.mark.settings(listener_flood_wait_max_seconds=0)
async def test_one_operators_held_up_forwards_do_not_hold_up_anothers(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=30))
    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    await listening(
        log_in,
        fake_mtproto,
        operator=OTHER_OPERATOR_TELEGRAM_ID,
        phone=OTHER_PHONE,
        account_id=OTHER_LISTENER_ID,
    )

    await fake_mtproto.post(DEALS_BD, daraz_post(2))

    # The first operator's account is told to wait; the second's forwards at once.
    assert [
        (f.account.account.telegram_user_id, f.posts[0].message_id) for f in fake_mtproto.forwards
    ] == [(OTHER_LISTENER_ID, 2)]


@pytest.mark.settings(listener_check_seconds=0.1)
async def test_a_post_whose_forward_could_not_reach_telegram_is_forwarded_once_it_can(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(TelegramUnreachable("connection lost"))

    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    forwarded_at_once = forwarded(fake_mtproto)

    # Not heard again: the listener's regular check finds it still in line.
    assert forwarded_at_once == []
    assert await happens(lambda: forwarded(fake_mtproto) == [1])


@pytest.mark.settings(listener_flood_wait_max_seconds=0, listener_check_seconds=0.1)
async def test_an_album_that_had_to_wait_is_still_one_forward(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=1))

    await fake_mtproto.post(DEALS_BD, daraz_post(1, photo="photo-a"), FakePost(2, photo="photo-b"))

    assert await happens(lambda: len(fake_mtproto.forwards) == 1)
    assert [p.message_id for p in fake_mtproto.forwards[0].posts] == [1, 2]
