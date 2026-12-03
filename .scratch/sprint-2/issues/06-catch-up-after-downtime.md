# 06 — Catch-up after downtime

**What to build:** When the listener starts (a redeploy, a crash, a reconnect), it picks up the posts it missed in each listened channel, but only those from the last 30 minutes. Older ones are skipped and the operator gets one line with the count.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** done

- [x] On client start, for each listened channel with a last seen message ID, fetch the history after it (through the MTProto interface), oldest first, and handle each post as in ticket 04 (filter, pickup, forward).
- [x] Posts older than the catch-up window are skipped and counted. The window is a publishing setting (minutes, default 30); until ticket 08 adds it there, use the default.
- [x] A channel switched on for the first time has no last seen message ID: start from its latest message, with no catch-up.
- [x] If any post was skipped, one line in the operator chat: "Listener was offline ‹duration›; skipped N posts older than 30 min."
- [x] Catch-up and live posts don't double-forward: the unique pickup (operator, chat, message) makes a second attempt a no-op.
- [x] Tests: restart after 10 min with 3 missed Daraz posts → 3 drafts in order, no line; after 2 h with 5 missed (2 recent) → 2 drafts, one line "skipped 3"; newly switched-on channel → no backlog; a post seen by both catch-up and the live handler → one draft.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **When:** catch-up runs each time the listener's client connects (start, redeploy, reconnect), inside `Client.listen`'s new `on_ready` step: after the live handlers are registered, so posts arriving meanwhile are still heard; the unique pickup makes a post seen both ways one draft.
- **Seam:** `Client.history(chat_id, after_id)` (oldest first, an album as one post, at most the newest 1,000 messages) and `Client.latest_message_id(chat_id)`.
- **Last seen message** (`listened_channels.last_seen_message_id`, migration 0016): advanced after each post handled (forwarded or not; never backwards), not when Telegram ended the session mid-post, so catch-up after reconnecting finds it. **Switching a channel on** (first time or again) sets it to the chat's latest message: no backlog from before, nor from while it was off.
- **Window:** `listener_catch_up_minutes` (30) until ticket 08 makes it a publishing setting. Only posts that would have gone to the bot (a merchant link, not the bot's own) count as skipped.
- **Deviation, ‹duration›:** the system doesn't record when it went offline, so "offline about ‹duration›" is measured from the oldest missed post. It reads low after a quiet outage.
- **Known limits:** beyond the newest 1,000 missed messages per chat nothing is read or counted; a post landing between reading a chat's latest message and switching it on is missed until the next catch-up; if reading a chat's history fails while live posts advance its last seen message, that backlog is lost.
- **Review (two-axis) fixes:** off-then-on caught up the backlog from while off (and claimed days offline); chatter counted as skipped posts; one post's failure aborted the channel's catch-up (spec); unused test fixture (standards). Not changed: the note's values travel as three job arguments (a small clump), and the `during_history` test hook.
- Tests: `tests/test_catch_up.py` (5). Full suite 295 passed; mypy and ruff clean.
