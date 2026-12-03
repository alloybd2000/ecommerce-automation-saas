# 04 — Listened posts reach the bot

**What to build:** A post with a Daraz link in a listened channel is forwarded by the operator's listener account to the bot and becomes a draft, exactly as if they had forwarded it themselves. The preview names the listened channel. The listener's forward is then removed from the chat. All drafts are still Manual.

**Blocked by:** 03 — Choosing listened channels.

**Status:** done

- [x] The listener runs inside the web process as a supervised asyncio task: one client per Active listener connection, restarted with backoff if it crashes, stopped and started again when the connection or listened channels change.
- [x] Only messages and albums in listened channels are handled. Posts by the bot itself are ignored.
- [x] A post (all parts of an album) is forwarded only if a link in its text, text-link entities or URL buttons `matches()` a merchant the operator has enabled (Daraz until ticket 11 adds the setting). Others are skipped and logged at debug level.
- [x] Before forwarding, a `listener_pickups` row (operator, master chat ID, message ID, listened channel) is recorded. An album is forwarded as one grouped forward. The channel's last seen message ID is advanced after the forward.
- [x] Webhook: a forward from the Telegram user ID of an Active listener connection is routed to that connection's operator (as well as forwards from the operator's own login identity, as today). A forward whose `forward_origin` chat and message ID match an unmatched pickup of that operator is a *listened* forward: the pickup is marked matched, and the draft records the listened channel. Previews and review summaries go to the **operator chat** (the operator's own chat with the bot), not the listener account's.
- [x] After a listened forward is stored, a job deletes it from the listener account's chat with the bot. A failed delete is logged, not retried.
- [x] A listened draft's review summary names its listened channel ("From ‹title›").
- [x] FloodWait on forward: wait and retry; over 5 minutes, log an error.
- [x] `listener_pickups` older than 24 h are pruned by `/tick`.
- [x] The listener connection's "last post received" is updated.
- [x] Tests (fake MTProto → webhook update → seam 1): Daraz post in a listened channel → draft and preview naming the channel; channel off → nothing; post without merchant link → nothing; bot's own post → nothing; album with a Daraz link in one part → one draft; listener is the operator's own account and they also forward by hand → the manual one has no listened channel; operator 2's listener forward never becomes operator 1's draft; two operators listening to the same channel → a draft each; forward deleted after storing.


## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Runtime** (`app/listener/runtime.py`): one supervised client per Active connection in the web process, backoff 1 s → 5 min; stops when the connection is gone or Telegram ended the session (marked Expired). Telethon allows one live client per session, so everything done as the account (channel listing, deleting the forward) borrows the live client through `Listener.client()`, waiting for a reconnect rather than opening a second one. Only one process may run the listener (`listener_run`), and its jobs run in that process.
- **Seam:** `Mtproto.connect(session)` gives a connected `Client` (`list_dialogs`, `listen`, `forward`, `delete_own`); it replaces ticket 03's `Mtproto.list_dialogs(session)`.
- **Deviation, channel changes:** the listened chats are refreshed in memory rather than restarting the client (no reconnect per switch).
- **Deviation, last seen message ID:** not advanced here; ticket 06 adds the column with catch-up.
- **Matching** (`app/listener/pickups.py`): a channel post by chat + message ID. A forward from a *group* carries no chat or message ID, so group posts are matched by the post's date, among the operator's listened groups only. Each pickup matches as many forwards as it has messages, so the operator forwarding the same post again by hand (their own account also the listener) is a manual draft. Matched within `listener_pickup_match_seconds` of the latest forward attempt, so long FloodWaits still match.
- **Deleting the copy:** needs the bot to have stored the forward *and* the listener to have recorded the copy's IDs (`forward` returns them). Either side may finish first; the one finishing second queues the delete, ordered by the pickup's row lock. Best effort, not retried.
- **Also:** posts from the operator's own destination channels are never picked up; an operator off the allowlist is not listened for (nor are their listener's forwards routed); a failed forward drops its pickup so the post can be picked up if heard again; an account that is another operator's own login can't be connected as a listener; "last post received" counts any post heard in a listened channel.
- **Review (two-axis) fixes:** pickup matched more than once, group matching across chats, FloodWait outlasting the match window, delete before the IDs were saved, removed operator still listened for, failed forward blocking re-pickup, another operator's own account as listener (spec); `ForwardRules` → `ForwardingSettings` ("rule" is an avoided term), active-connection queries moved to `app.listener.connection`, the runtime no longer exposes `forward_to`, typed webhook helper, second client during reconnect, stale listened-chat reads, supervisor dying silently (standards). Not changed: `operator_chat_id`/`listened_channel_id` threaded through the draft recorders (two parameters; revisit if more join them), and the `noqa: F401` import that registers the job (the existing pattern).
- Tests: `tests/test_listened_posts.py` (20) and one more in `tests/test_listener_connection.py`. Full suite 284 passed; mypy and ruff clean.
