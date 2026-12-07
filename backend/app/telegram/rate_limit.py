"""Keeping what the bot sends within Telegram's limits: per channel (a destination
channel, or an operator's master channel), at most one message per interval and so many
per window (an album counts once per item), and an overall rate for the shared bot.

The limits are kept in memory, per process: there is one web service (ADR-0002). During
a deploy the old and new process overlap briefly and each keeps its own count, which can
overshoot for a moment; Telegram then answers 429, which is waited out and retried.
"""

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Self

from app.config import Settings

# A wait for a turn up to this long is waited out in the job; a longer one (a channel
# at its per-minute limit) frees the worker and the job carries on later.
INLINE_WAIT_SECONDS = 3.0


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

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        """The limits of destination channels."""
        return cls(
            channel_interval_seconds=settings.publishing_channel_interval_seconds,
            channel_max_per_window=settings.publishing_channel_max_per_window,
            channel_window_seconds=settings.publishing_channel_window_seconds,
            bot_max_per_second=settings.publishing_bot_max_per_second,
        )

    @classmethod
    def of_master_channels(cls, settings: Settings) -> Self:
        """The limits of operators' master channels, under the same overall rate."""
        return cls(
            channel_interval_seconds=settings.master_channel_interval_seconds,
            channel_max_per_window=settings.master_channel_max_per_window,
            channel_window_seconds=settings.master_channel_window_seconds,
            bot_max_per_second=settings.publishing_bot_max_per_second,
        )


@dataclass
class SendRateLimiter:
    """Ask `delay` how long a post must wait, and `reserve` its slots right before
    sending. `reserve` is synchronous: it checks and takes in one step, so of several
    jobs on the event loop only one gets a free slot."""

    limits: Limits
    clock: Callable[[], float] = time.monotonic
    # When each channel may next receive a message.
    _next_allowed: dict[int, float] = field(default_factory=dict)
    # When each recent item went out: per channel, and for the whole bot.
    _channel_sent: defaultdict[int, deque[float]] = field(
        default_factory=lambda: defaultdict(deque)
    )
    _bot_sent: deque[float] = field(default_factory=deque)

    def sharing_the_bot_rate(self, limits: Limits) -> "SendRateLimiter":
        """A limiter for another kind of channel, with per-channel limits of its own,
        whose messages count toward the same overall rate of the bot as this one's."""
        return SendRateLimiter(limits, self.clock, _bot_sent=self._bot_sent)

    def delay(self, chat_id: int, items: int = 1) -> float:
        """Seconds until `chat_id` may receive a post of `items` messages (0: now)."""
        now = self.clock()
        limits = self.limits
        return max(
            self._next_allowed.get(chat_id, now) - now,
            _window_wait(
                self._channel_sent[chat_id],
                now,
                limits.channel_window_seconds,
                limits.channel_max_per_window,
                items,
            ),
            _window_wait(self._bot_sent, now, 1.0, limits.bot_max_per_second, items),
            0.0,
        )

    def reserve(self, chat_id: int, items: int = 1) -> float:
        """Count a post of `items` messages to `chat_id` as sent now if it may go now
        (returns 0); otherwise take nothing and return the seconds it must wait."""
        wait = self.delay(chat_id, items)
        if wait > 0:
            return wait
        now = self.clock()
        self._channel_sent[chat_id].extend([now] * items)
        self._bot_sent.extend([now] * items)
        self._next_allowed[chat_id] = now + items * self.limits.channel_interval_seconds
        return 0.0


async def take_turn(limiter: SendRateLimiter, chat_id: int, items: int = 1) -> None:
    """Take the chat's turn for a post of `items` messages, waiting for it when it is
    near. Raises MustWait when it is far: the job then lets go and comes back later."""
    while (wait := limiter.reserve(chat_id, items)) > 0:
        if wait > INLINE_WAIT_SECONDS:
            raise MustWait(wait)
        await asyncio.sleep(wait)


def _window_wait(sent: deque[float], now: float, window: float, limit: int, items: int) -> float:
    """How long until `items` more fit in the window (`sent` is in time order)."""
    while sent and sent[0] <= now - window:
        sent.popleft()
    # An album larger than the whole window's allowance waits only for an empty window.
    room_needed = len(sent) + min(items, limit) - limit
    if room_needed <= 0:
        return 0.0
    return sent[room_needed - 1] + window - now
