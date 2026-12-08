# 12 — Book the master channel's turns, so none goes unused

**What to build:** A draft that has to wait long for its master channel's turn lets go of its worker and comes back after the wait (ticket 03). Coming back, it finds the turn taken by another and waits again, later each time. The burst test (ticket 11) shows the cost: the same 150 posts are shown at 4 to 9 drafts a minute from run to run, where the channel's limit allows about 9. Give each waiting send a turn of its own, at a set time, and have the draft come back for exactly that.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [x] `SendRateLimiter` can book a turn in the future for a named send (the draft and the step): the earliest time the channel's interval and window allow after every turn taken or booked. Asking again for the same send returns its booking; once its time has come, the turn is the send's.
- [x] `take_turn` books when a key is given. A wait of up to 3 s is slept out; a longer one raises `MustWait` with the time to the booking.
- [x] `send_preview` and the result line of an auto-published draft come back at the booked time, with no growing delay (`MAX_TURN_WAIT_FACTOR` and `turn_waits` go).
- [x] A draft's post and review summary are booked together, so the summary never trails its post by a queue's length. The same for an auto-published draft's post and its "Publishing…" line.
- [x] A booking never used (the draft was rejected, the job failed, the process restarted) is dropped after a while and costs at most its own turn.
- [x] The bot's overall rate still holds with turns booked ahead.
- [x] Tests: 30 sends asked for at once are booked one interval apart and 20 a window, in the order asked; a send asked for twice keeps its first booking; an unused booking is forgotten; the burst test's floor for drafts shown is raised to about 7 a shortened minute and holds over five runs.

## Comments

**2026-12-08 — implemented on `feature/12-book-the-master-channels-turns`.**

The same burst of 150 posts, eleven runs in a row on the final code (`pytest -m burst -s`):

| | Before (ticket 11) | Now |
|---|---|---|
| Time for the burst | 64 to 193 s | 64.6 to 65.1 s |
| Drafts shown in the master channel, a shortened minute | 4.2 to 9.3 | 9.2 to 9.3 |
| First posts published to the destinations | 9.0 to 18.5 | 18.0 to 18.7 |
| Button answered after | 25 to 34 ms | 27 to 34 ms |

- `SendRateLimiter.book` gives a named send the earliest free turn and keeps it. The limiter keeps two records per channel: the turns (taken and booked), which decide whose turn comes when, and the messages really sent, which decide whether one may go now. A turn taken late therefore still keeps the channel's pause, its window and the bot's overall rate.
- A draft's post and review summary take one turn of two messages. So do an auto-published draft's post and its line.
- A draft back for its turn comes back in the `results` queue, a little early (`TURN_RETURN_EARLY_SECONDS`, 2), and waits the rest where it is (`TURN_WAIT_ON_THE_SPOT_SECONDS`, 3). Every wait on the spot is bounded in all.
- "Converting…" and an auto-published draft's own post in the master channel are sent only while the channel has room. They no longer wait for it, and no turn is booked for them.
- A booked turn overdue by up to 30 s has new sends wait behind it; longer overdue it holds nobody up; after 5 minutes it is forgotten.

Found by the two reviews and the burst test on the way, all fixed and each with a test: a rounding case that made the search for a free moment never end; turns taken late putting more than 20 messages in a minute, or more than the bot's 25 a second; best-effort sends sleeping for a turn for up to 99 s and blocking the publish queue; drafts back for their turn crowding out drafts still to convert; the clock read twice in one check.

Not done as written:
- `turn_waits` stays as a job argument (jobs already queued carry it); it only marks a draft that is coming back.
- The bot's overall rate with turns booked ahead is kept by a cautious rule (room in the two seconds around a moment), not an exact one.
- "An unused booking is forgotten" cannot be seen from outside except through the two tests on overdue turns.

Known gap: during the seconds of a deploy, an old process that picks up a result-line job made by the new one fails it (it does not know the new argument), and that one line is lost.
