# 08 — Fewer database and Telegram round trips per post

**What to build:** A post costs about 130 database round trips and, per destination channel, two Bot API calls. Cut both. This helps wherever the database is, and most while it is an ocean away. See `../spec.md`.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [x] First, a test helper that counts statements and commits per post through the webhook-to-published path, and a figure for today written into this ticket. Each change below is judged by it.
- [x] `create_engine` (`backend/app/db.py`): `pool_pre_ping` is replaced by `pool_recycle`, saving a round trip on every checkout. A connection the pooler closed is retried once, not surfaced as an error.
- [x] `links/conversion.py`: a draft's cache lookups are one query, not one per link; a draft's cached results are recorded in one transaction. A generated link is still recorded as it comes, so a re-run picks up where it stopped, and no transaction stays open during a call to a merchant.
- [x] `publishing.py`: claiming a delivery, recording the channel's status and recording the result use as few transactions as correctness allows; none stays open during a call to Telegram.
- [x] The admin check before a delivery (`get_chat_member`) is reused for a few minutes per channel (a server setting). A send refused for lack of rights still marks the channel as it does today.
- [x] Target: at least a third fewer round trips per post than the figure measured first. Record the new figure here.
- [x] Tests: the counts above as assertions with some slack; a draft interrupted mid-conversion resumes without calling a merchant again for links already recorded; a channel that lost its admin right inside the reuse window → the delivery fails with the same message as today.

## Comments

**2026-12-08 — implemented on `feature/08-fewer-round-trips-per-post`.**

Measured for one post with two new Daraz links, reviewed, then published to two destination channels (`backend/tests/test_round_trips.py`; statements, commits, rollbacks and connection checks on the app's database engine, not the job queue's own):

| | Statements | Commits | Rollbacks | Connection checks | Total |
|---|---|---|---|---|---|
| Before | 59 | 19 | 10 | 29 | **117** |
| After | | | | 0 | **74** (37% fewer) |

The test holds the post to 78 (two thirds of 117).

- Connection check: no longer before every use. A pooled connection idle for `DATABASE_PING_AFTER_IDLE_SECONDS` (30) is checked when taken, and replaced if dead; one used more recently is taken to work.
- Rights check before a delivery: skipped for a channel found fine within `PUBLISHING_RIGHTS_CHECK_REUSE_SECONDS` (300). One Bot API call and one write less per delivery. A post the channel then refuses still marks it and fails with the same message.
- Conversion: one cache lookup and one write for all of a draft's known links. The lookup inside the turn (ticket 05) runs only when another draft had a link made since.
- `settle_interrupted` is skipped on the first run after a press.
- Not done as written:
  - "retried once, not surfaced": a connection that dies within 30 s of its last use fails one request or job (the job is retried, Telegram redelivers the webhook).
  - The claim, the channel's status and the result were not merged into fewer transactions; with the rights check reused, a delivery is already claim, send, result.
- Found in review and fixed: the shortcut for the in-turn lookup let Daraz be asked twice for a product when two drafts interleaved; a test now reproduces that case.
