"""Booked turns (campaign-burst ticket 12): a send that has to wait for a channel's turn
is given one of its own, at a set time, so that the draft can let go of its worker, come
back for exactly that turn, and find it kept."""

import time
from dataclasses import dataclass

import pytest

from app.telegram.rate_limit import Limits, MustWait, SendRateLimiter, take_turn

CHAT = -1001900000001
OTHER_CHAT = -1001900000002


@dataclass
class Clock:
    now: float = 1000.0

    def __call__(self) -> float:
        return self.now


def limiter(clock: Clock, *, interval: float = 1.0, per_window: int = 20) -> SendRateLimiter:
    return SendRateLimiter(
        Limits(
            channel_interval_seconds=interval,
            channel_max_per_window=per_window,
            channel_window_seconds=60.0,
            bot_max_per_second=25,
        ),
        clock,
    )


def test_sends_asked_for_at_once_are_booked_in_order_an_interval_apart_and_so_many_a_window() -> (
    None
):
    clock = Clock()
    turns = limiter(clock)

    waits = [turns.book(CHAT, key=f"draft-{n}") for n in range(30)]

    # The first goes now; the next nineteen follow a second apart; the twenty-first has
    # to wait for the first to be a minute old, and the rest follow it a second apart.
    assert waits[:20] == [float(n) for n in range(20)]
    assert waits[20:] == [60.0 + n for n in range(10)]


def test_a_send_asked_for_again_keeps_its_booking_and_has_its_turn_once_the_time_has_come() -> None:
    clock = Clock()
    turns = limiter(clock)
    assert turns.book(CHAT, key="first") == 0.0
    assert turns.book(CHAT, key="second") == 1.0
    assert turns.book(CHAT, key="third") == 2.0

    clock.now += 0.4
    still_waiting = turns.book(CHAT, key="third")
    clock.now += 1.6
    has_its_turn = turns.book(CHAT, key="third")

    assert still_waiting == pytest.approx(1.6)
    assert has_its_turn == 0.0
    # Its turn is used: asked for once more, the same send is a new one. It goes behind
    # the second, which is overdue: a turn's length (a twentieth of the minute) after
    # the channel is next free.
    assert turns.book(CHAT, key="third") == 4.0


def test_a_post_of_several_messages_is_booked_as_so_many() -> None:
    clock = Clock()
    turns = limiter(clock)

    assert turns.book(CHAT, 3, key="album") == 0.0
    assert turns.book(CHAT, key="next") == 3.0


def test_a_send_without_a_booking_waits_behind_the_booked_ones() -> None:
    clock = Clock()
    turns = limiter(clock)
    for n in range(5):
        turns.book(CHAT, key=f"draft-{n}")

    # Booked up to 4 s from now: the next free moment is the one after.
    assert turns.reserve(CHAT) == 5.0
    assert turns.reserve(OTHER_CHAT) == 0.0


def test_a_booked_turn_never_taken_costs_the_others_nothing() -> None:
    clock = Clock()
    turns = limiter(clock)
    turns.book(CHAT, key="first")
    assert turns.book(CHAT, key="never-comes-back") == 1.0
    assert turns.book(CHAT, key="third") == 2.0

    # The second never comes back. The third has its turn at its own time all the same.
    clock.now += 2.0
    assert turns.book(CHAT, key="third") == 0.0


def test_a_turn_a_little_overdue_is_waited_behind_and_one_long_overdue_is_not() -> None:
    clock = Clock()
    turns = limiter(clock)
    turns.book(CHAT, key="first")
    assert turns.book(CHAT, key="late") == 1.0

    # A few seconds past its time, its job is on its way: a new send goes behind it.
    clock.now += 5.0
    assert turns.reserve(CHAT) == 3.0
    # Half a minute past, it is not coming: a send that can go, goes.
    clock.now += 30.0
    assert turns.reserve(CHAT) == 0.0


def test_a_booked_turn_long_unused_is_forgotten() -> None:
    clock = Clock()
    turns = limiter(clock, per_window=1)
    turns.book(CHAT, key="first")
    assert turns.book(CHAT, key="never-comes-back") == 60.0

    # Ten minutes on, the channel's one message of the minute has just gone. Were the
    # old booking remembered, its turn would be due now; forgotten, the send is a new
    # one and waits a minute like any other.
    clock.now += 600.0
    assert turns.reserve(CHAT) == 0.0
    assert turns.book(CHAT, key="never-comes-back") == 60.0
    clock.now += 1.0
    assert turns.book(CHAT, key="never-comes-back") == 59.0


def test_turns_taken_late_all_at_once_still_keep_the_bots_overall_rate() -> None:
    clock = Clock()
    turns = limiter(clock, interval=10.0)
    for chat in range(40):
        clock.now += 0.1
        turns.book(-1001700000000 - chat, key=f"first-{chat}")
        assert turns.book(-1001700000000 - chat, key=f"late-{chat}") == 10.0

    # All forty come back late, in the same instant: twenty-five go, fifteen wait.
    clock.now += 20.0
    waits = [turns.book(-1001700000000 - chat, key=f"late-{chat}") for chat in range(40)]
    assert waits.count(0.0) == 25
    assert all(wait == pytest.approx(1.0) for wait in waits if wait > 0)


def test_turns_taken_late_never_put_more_messages_in_a_window_than_the_channel_may_have() -> None:
    clock = Clock()
    turns = limiter(clock)
    started = clock.now
    booked = {f"draft-{n}": started + turns.book(CHAT, key=f"draft-{n}") for n in range(40)}
    # The first twenty come back five seconds late, the rest on time.
    back_at = {key: at + (5.0 if n < 20 else 0.0) for n, (key, at) in enumerate(booked.items())}
    sent_at: list[float] = []

    waiting = dict(back_at)
    while waiting:
        clock.now += 0.25
        for key in [key for key, back in waiting.items() if back <= clock.now]:
            if turns.book(CHAT, key=key) == 0.0:
                sent_at.append(clock.now)
                del waiting[key]

    assert len(sent_at) == 40
    most_in_a_minute = max(
        sum(1 for t in sent_at if start <= t < start + 60.0) for start in sent_at
    )
    assert most_in_a_minute <= 20
    assert all(b - a >= 1.0 for a, b in zip(sent_at, sent_at[1:], strict=False))


def test_a_booking_asked_for_again_for_another_channel_is_a_new_send_there() -> None:
    clock = Clock()
    turns = limiter(clock)
    turns.book(CHAT, key="first")
    assert turns.book(CHAT, key="draft") == 1.0

    # The operator changed their master channel while the draft waited.
    assert turns.book(OTHER_CHAT, key="draft") == 0.0
    assert turns.reserve(OTHER_CHAT) == 1.0


def test_a_full_second_just_below_a_power_of_two_does_not_stop_the_clock() -> None:
    # The bot's second is full at a moment whose next second rounds differently when
    # taken away again: finding the next free moment must still end.
    clock = Clock(65535.76377461898)
    turns = limiter(clock)
    for chat in range(25):
        assert turns.reserve(-1001800000000 - chat) == 0.0

    assert turns.delay(CHAT, 5) == pytest.approx(1.0)


async def test_a_turn_a_moment_away_is_waited_for_and_one_far_away_is_left_booked() -> None:
    near = SendRateLimiter(
        Limits(
            channel_interval_seconds=0.05,
            channel_max_per_window=20,
            channel_window_seconds=60.0,
            bot_max_per_second=25,
        )
    )
    await take_turn(near, CHAT, key="first")
    started = time.monotonic()
    await take_turn(near, CHAT, key="second")
    assert time.monotonic() - started >= 0.04

    clock = Clock()
    far = limiter(clock, interval=10.0)
    await take_turn(far, CHAT, key="first")
    with pytest.raises(MustWait) as must_wait:
        await take_turn(far, CHAT, key="second")
    assert must_wait.value.seconds == 10.0
    # Back at its time, the turn is there.
    clock.now += 10.0
    await take_turn(far, CHAT, key="second")


async def test_a_turn_that_keeps_moving_away_is_not_waited_for_on_the_spot_for_ever() -> None:
    clock = Clock()
    turns = limiter(clock, interval=0.02)
    await take_turn(turns, CHAT)

    # The clock stands still, so the turn stays 0.02 s away however long is slept: the
    # waiting stops once it adds up to the patience given.
    with pytest.raises(MustWait):
        await take_turn(turns, CHAT, patience=0.1)
