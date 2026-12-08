"""Keeping what the bot sends within Telegram's limits: per channel (a destination
channel, or an operator's master channel), at most one message per interval and so many
per window (an album counts once per item), and an overall rate for the shared bot. A
send that has to wait long is given a turn of its own to come back for.

The limits are kept in memory, per process: there is one web service (ADR-0002). During
a deploy the old and new process overlap briefly and each keeps its own count, which can
overshoot for a moment; Telegram then answers 429, which is waited out and retried.
"""

import asyncio
import bisect
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Self

from app.config import Settings


class MustWait(Exception):
    """A chat's turn is so many seconds away: too long to wait for in a job."""

    def __init__(self, seconds: float) -> None:
        super().__init__(f"the chat's turn is {seconds:.1f} s away")
        self.seconds = seconds


@dataclass(frozen=True)
class Limits:
    channel_interval_seconds: float
    channel_max_per_window: int
    channel_window_seconds: float
    bot_max_per_second: int
    # A wait for a turn up to this long is waited out in the job, on the spot; a longer
    # one (a channel at its per-minute limit) frees the worker, and the job carries on
    # later.
    wait_on_the_spot_seconds: float = 3.0
    # A job comes back for a booked turn this long before it and waits the rest on the
    # spot (so it must be the shorter of the two): the worker that brings it back may be
    # a few seconds late, and a turn taken late is a turn the channel stood idle for.
    return_early_seconds: float = 2.0

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        """The limits of destination channels."""
        return cls(
            channel_interval_seconds=settings.publishing_channel_interval_seconds,
            channel_max_per_window=settings.publishing_channel_max_per_window,
            channel_window_seconds=settings.publishing_channel_window_seconds,
            bot_max_per_second=settings.publishing_bot_max_per_second,
            wait_on_the_spot_seconds=settings.turn_wait_on_the_spot_seconds,
            return_early_seconds=settings.turn_return_early_seconds,
        )

    @classmethod
    def of_master_channels(cls, settings: Settings) -> Self:
        """The limits of operators' master channels, under the same overall rate."""
        return cls(
            channel_interval_seconds=settings.master_channel_interval_seconds,
            channel_max_per_window=settings.master_channel_max_per_window,
            channel_window_seconds=settings.master_channel_window_seconds,
            bot_max_per_second=settings.publishing_bot_max_per_second,
            wait_on_the_spot_seconds=settings.turn_wait_on_the_spot_seconds,
            return_early_seconds=settings.turn_return_early_seconds,
        )


# A booked turn not taken this long after its time is forgotten: its draft is not coming
# back for it (it was rejected, its job failed, the process restarted).
BOOKING_KEPT_SECONDS = 5 * 60.0
# A booked turn overdue by no more than this still has others wait behind it: its job is
# on its way. Longer overdue, it no longer holds anyone up.
OVERDUE_HOLDS_SECONDS = 30.0


@dataclass
class SendRateLimiter:
    """Ask `delay` how long a post must wait, and `reserve` its slots right before
    sending. `reserve` is synchronous: it checks and takes in one step, so of several
    jobs on the event loop only one gets a free slot.

    A send that would wait long can `book` its turn instead: the earliest moment free
    after every turn taken or booked, kept for it under a key. Its job lets go of the
    worker, comes back at that moment, asks again with the same key, and has its turn.
    Turns are then used in the order they were asked for, and none goes unused because
    its owner came back a moment after another had taken it.

    Two records are kept per channel. The turns, taken and booked, decide whose turn
    comes when. The messages really sent decide whether one may go now: a booked turn
    taken late is sent late, and the channel's limits hold for what was sent, whenever
    it was booked for."""

    limits: Limits
    clock: Callable[[], float] = time.monotonic
    # The moment after each channel's last turn, taken or booked, and its interval.
    _next_allowed: dict[int, float] = field(default_factory=dict)
    # The moment after each channel's last message really sent, and its interval; and
    # when each of its recent messages was really sent, in time order.
    _clear_from: dict[int, float] = field(default_factory=dict)
    _channel_sent: defaultdict[int, list[float]] = field(default_factory=lambda: defaultdict(list))
    # Each turn's time, per message, in time order: those taken lately and those booked
    # ahead, per channel and for the whole bot.
    _channel_turns: defaultdict[int, list[float]] = field(default_factory=lambda: defaultdict(list))
    _bot_turns: list[float] = field(default_factory=list)
    # When each of the bot's recent messages was really sent, in time order.
    _bot_sent: list[float] = field(default_factory=list)
    # The turns booked and not yet taken: key -> (channel, when, messages).
    _booked: dict[str, tuple[int, float, int]] = field(default_factory=dict)

    def sharing_the_bot_rate(self, limits: Limits) -> "SendRateLimiter":
        """A limiter for another kind of channel, with per-channel limits of its own,
        whose messages count toward the same overall rate of the bot as this one's."""
        return SendRateLimiter(
            limits, self.clock, _bot_turns=self._bot_turns, _bot_sent=self._bot_sent
        )

    def delay(self, chat_id: int, items: int = 1) -> float:
        """Seconds until `chat_id` may receive a post of `items` messages (0: now)."""
        now = self.clock()
        return max(self._earliest(chat_id, items, now) - now, 0.0)

    def reserve(self, chat_id: int, items: int = 1) -> float:
        """Count a post of `items` messages to `chat_id` as sent now if it may go now
        (returns 0); otherwise take nothing and return the seconds it must wait."""
        now = self.clock()
        self._forget_unused(now)
        at = self._earliest(chat_id, items, now)
        if at > now:
            return at - now
        self._take(chat_id, items, now)
        self._sent(chat_id, items, now)
        return 0.0

    def second_message_sent(self, chat_id: int) -> None:
        """The second message of a turn taken for two is really sent now, a pause after
        the first: the channel's next message keeps its pause after this one."""
        cleared = self.clock() + self.limits.channel_interval_seconds
        self._clear_from[chat_id] = max(self._clear_from.get(chat_id, cleared), cleared)

    def book(self, chat_id: int, items: int = 1, *, key: str) -> float:
        """The seconds until the turn of the send called `key`, a post of `items`
        messages to `chat_id`: 0 when it may go now, which counts it as sent. Asked for
        the first time, the send is given the earliest free turn; asked again, the time
        left to it."""
        now = self.clock()
        self._forget_unused(now)
        booked = self._booked.get(key)
        if booked is not None and (booked[0], booked[2]) != (chat_id, items):
            # Booked for another channel or another post (the operator changed their
            # master channel meanwhile): that turn goes unused, and this is a new send.
            del self._booked[key]
            booked = None
        if booked is None:
            at = self._earliest(chat_id, items, now)
            self._take(chat_id, items, at)
            if at <= now:
                self._sent(chat_id, items, now)
                return 0.0
            self._booked[key] = (chat_id, at, items)
            return at - now
        # Its time has come; taken late, the channel's limits still hold for what was
        # really sent.
        ready = max(booked[1], self._free_for_real(chat_id, items, now))
        if ready > now:
            return ready - now
        del self._booked[key]
        self._sent(chat_id, items, now)
        return 0.0

    def _earliest(self, chat_id: int, items: int, now: float) -> float:
        """The earliest moment, `now` or later, at which a post of `items` messages may
        go to `chat_id`, after every turn taken or booked."""
        limits = self.limits
        # After the turns booked for it; and, where booked turns are a little overdue
        # (their jobs are on their way, or the channel was late), after as many turns as
        # those will take. One long overdue is not coming, and holds nobody up.
        overdue = sum(
            messages
            for channel, booked_for, messages in self._booked.values()
            if channel == chat_id and now - OVERDUE_HOLDS_SECONDS < booked_for <= now
        )
        a_turn = max(
            limits.channel_interval_seconds,
            limits.channel_window_seconds / max(limits.channel_max_per_window, 1),
        )
        at = max(
            self._next_allowed.get(chat_id, now),
            self._free_for_real(chat_id, items, now) + overdue * a_turn,
        )
        # The channel's turns are all before `at`: so many of the latest may still be
        # within the window then.
        turns = self._channel_turns[chat_id]
        _drop_before(turns, now - limits.channel_window_seconds)
        room = limits.channel_max_per_window - min(items, limits.channel_max_per_window)
        if len(turns) > room:
            at = max(at, turns[len(turns) - room - 1] + limits.channel_window_seconds)
        # The bot's turns may lie either side of `at` (other channels book ahead too):
        # every second that holds `at` must have room, so the two around it must.
        _drop_before(self._bot_turns, now - 1.0)
        room = limits.bot_max_per_second - min(items, limits.bot_max_per_second)
        # (Each pass moves `at` past one more turn at least: the turns a second or more
        # before it are found by adding the second to them, as `at` is made, so that
        # rounding can never find the same turn in the way again.)
        for _ in range(len(self._bot_turns) + 1):
            first = bisect.bisect_right(self._bot_turns, at, key=_a_second_later)
            around = bisect.bisect_left(self._bot_turns, at + 1.0) - first
            if around <= room:
                break
            at = _a_second_later(self._bot_turns[first + around - room - 1])
        return at

    def _free_for_real(self, chat_id: int, items: int, now: float) -> float:
        """The earliest moment, `now` or later, at which the messages really sent leave
        room for `items` more to `chat_id`: its pause after the last one, its window,
        and the bot's second."""
        limits = self.limits
        at = max(now, self._clear_from.get(chat_id, now))
        sent = self._channel_sent[chat_id]
        _drop_before(sent, now - limits.channel_window_seconds)
        room = limits.channel_max_per_window - min(items, limits.channel_max_per_window)
        if len(sent) > room:
            at = max(at, sent[len(sent) - room - 1] + limits.channel_window_seconds)
        _drop_before(self._bot_sent, now - 1.0)
        room = limits.bot_max_per_second - min(items, limits.bot_max_per_second)
        if len(self._bot_sent) > room:
            at = max(at, _a_second_later(self._bot_sent[len(self._bot_sent) - room - 1]))
        return at

    def _take(self, chat_id: int, items: int, at: float) -> None:
        """A post of `items` messages to `chat_id` has the turn at `at`."""
        self._channel_turns[chat_id].extend([at] * items)
        for _ in range(items):
            bisect.insort(self._bot_turns, at)
        self._next_allowed[chat_id] = at + items * self.limits.channel_interval_seconds

    def _sent(self, chat_id: int, items: int, now: float) -> None:
        """A post of `items` messages to `chat_id` is really sent now."""
        self._channel_sent[chat_id].extend([now] * items)
        self._bot_sent.extend([now] * items)
        self._clear_from[chat_id] = now + items * self.limits.channel_interval_seconds

    def _forget_unused(self, now: float) -> None:
        """Drop the bookings whose time is long past."""
        stale = [key for key, (_, at, _) in self._booked.items() if at < now - BOOKING_KEPT_SECONDS]
        for key in stale:
            del self._booked[key]


async def pause_within_a_turn(limiter: SendRateLimiter, chat_id: int) -> None:
    """Between two messages sent to `chat_id` in one turn (taken for both, so that the
    second follows the first at once): the pause every two messages to a channel keep.
    The second is sent right after."""
    await asyncio.sleep(limiter.limits.channel_interval_seconds)
    limiter.second_message_sent(chat_id)


async def take_turn(
    limiter: SendRateLimiter,
    chat_id: int,
    items: int = 1,
    *,
    key: str | None = None,
    patience: float | None = None,
) -> None:
    """Take the chat's turn for a post of `items` messages, waiting for it on the spot
    while that takes no longer than `patience` in all (the limits' wait on the spot,
    unless given). Raises MustWait when it would: the job then lets go and comes back
    later. With a `key` (the draft and the step) the turn is booked meanwhile: coming
    back with the same key after the wait, the job has it.

    Without a key, nothing is kept for the caller: a send that can do without its turn
    (one that says a draft is being worked on, say) gives it little patience and goes
    without when the channel is busy."""
    if patience is None:
        patience = limiter.limits.wait_on_the_spot_seconds
    waited = 0.0
    while True:
        if key is None:
            wait = limiter.reserve(chat_id, items)
        else:
            wait = limiter.book(chat_id, items, key=key)
        if wait <= 0:
            return
        # In all: a turn that keeps going to others is not waited for on the spot for
        # ever, a worker held all the while.
        if waited + wait > patience:
            raise MustWait(wait)
        await asyncio.sleep(wait)
        waited += wait


def _a_second_later(turn: float) -> float:
    return turn + 1.0


def _drop_before(turns: list[float], moment: float) -> None:
    """Forget the turns at or before `moment` (`turns` is in time order)."""
    del turns[: bisect.bisect_right(turns, moment)]
