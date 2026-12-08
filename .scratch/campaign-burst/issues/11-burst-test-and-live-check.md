# 11 — A burst test, and a live check on the testing deployment

**What to build:** Proof that the fixes hold together: an automated burst through the usual test seam, and one real burst on the testing deployment with the numbers written down next to ticket 01's.

**Blocked by:** 02, 03, 04, 05, 08. The live check also waits for 09.

**Status:** ready-for-agent

- [x] Automated: feed posts from 50 fake listened channels in a few seconds (the count from ticket 01, a few hundred at least), with repeated products, albums and three destination channels, against the fake Telegram API with its limits enforced (429 when a chat gets more than its limit).
- [x] It asserts: every post heard becomes a draft or a Duplicate; no draft is left converting; a button pressed mid-burst is answered within a second; no chat receives a 429; each product is generated once; every delivery is sent once.
- [x] It records posts per minute through conversion and through publishing, and fails if they fall below a floor set from the first green run.
- [x] It runs outside the default test run (a marker), since it takes minutes.
- [ ] Live (human): on the testing deployment, post the same burst from test source channels. Record time from post to master channel and to destination channel for the first, the median and the last post; Render's CPU graph; any 429 or FloodWait in the logs. Write them here beside ticket 01's figures.
- [x] `docs/user-manual.md`: what the operator sees in a backlog (ticket 10's notice) and the two limits that stay: 20 messages a minute per destination channel, and the pause between Daraz links.

## Comments

**2026-12-08 — the automated part, on `feature/11-burst-test-and-live-check`.** The live check is still to do, after ticket 09.

`docker compose run --rm backend pytest -m burst -s` (`backend/tests/test_burst.py`, one to two and a half minutes): 150 posts from 50 listened channels in three rounds, 40 products, every tenth an album, three destination channels, the production workers. Time is shortened fifteen times (20 messages per 4 s per channel) and the fake Telegram answers 429 above that.

Measured over the green runs, in posts a shortened minute:

| | Lowest | Highest | The limit allows |
|---|---|---|---|
| Drafts shown in the master channel | 4.2 | 9.3 | about 9 |
| First posts published to the destinations | 9.0 | 18.5 | 20 per channel |
| Button answered after | 25 ms | 34 ms | |

Found by the test, and fixed here:

- The result lines of auto-published drafts waited for the master channel's turn among the quick jobs, so a button press was answered after 883 ms in the test, and would be after seconds in a real burst. They have a queue of their own now (`results`, `JOBS_RESULTS_CONCURRENCY` 2); the service holds 14 of the pooler's 15 connections.
- The growing delay of a draft waiting for its turn (ticket 03) had no useful bound: the last drafts of a burst stayed away long after the channel had room (the same burst took 64 to 193 s). It is capped at three times the wait.
- A test of ticket 05 assumed which of two drafts reaches Daraz first, and failed one run in eight.

Found, and not fixed here: drafts shown still vary from 4 to 9 a minute between runs. Ticket 12.

Also seen: with the master channel's limit switched off, Telegram answered 429 about 400 times in one burst, and still every post got through once and nothing was left converting.

Not done as written: 150 posts, not "a few hundred" (ticket 01's count is still missing); the fake enforces the per-window limit, not the pause between two messages or the bot's overall rate; the manual does not describe ticket 10's backlog notice, which does not exist yet.
