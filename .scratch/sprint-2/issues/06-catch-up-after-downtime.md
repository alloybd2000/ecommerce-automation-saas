# 06 — Catch-up after downtime

**What to build:** When the listener starts (a redeploy, a crash, a reconnect), it picks up the posts it missed in each listened channel, but only those from the last 30 minutes. Older ones are skipped and the operator gets one line with the count.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** ready-for-agent

- [ ] On client start, for each listened channel with a last seen message ID, fetch the history after it (through the MTProto interface), oldest first, and handle each post as in ticket 04 (filter, pickup, forward).
- [ ] Posts older than the catch-up window are skipped and counted. The window is a publishing setting (minutes, default 30); until ticket 08 adds it there, use the default.
- [ ] A channel switched on for the first time has no last seen message ID: start from its latest message, with no catch-up.
- [ ] If any post was skipped, one line in the operator chat: "Listener was offline ‹duration›; skipped N posts older than 30 min."
- [ ] Catch-up and live posts don't double-forward: the unique pickup (operator, chat, message) makes a second attempt a no-op.
- [ ] Tests: restart after 10 min with 3 missed Daraz posts → 3 drafts in order, no line; after 2 h with 5 missed (2 recent) → 2 drafts, one line "skipped 3"; newly switched-on channel → no backlog; a post seen by both catch-up and the live handler → one draft.
