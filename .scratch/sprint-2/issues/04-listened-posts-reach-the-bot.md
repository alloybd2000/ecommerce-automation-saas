# 04 — Listened posts reach the bot

**What to build:** A post with a Daraz link in a listened channel is forwarded by the operator's listener account to the bot and becomes a draft, exactly as if they had forwarded it themselves. The preview names the listened channel. The listener's forward is then removed from the chat. All drafts are still Manual.

**Blocked by:** 03 — Choosing listened channels.

**Status:** ready-for-agent

- [ ] The listener runs inside the web process as a supervised asyncio task: one client per Active listener connection, restarted with backoff if it crashes, stopped and started again when the connection or listened channels change.
- [ ] Only messages and albums in listened channels are handled. Posts by the bot itself are ignored.
- [ ] A post (all parts of an album) is forwarded only if a link in its text, text-link entities or URL buttons `matches()` a merchant the operator has enabled (Daraz until ticket 11 adds the setting). Others are skipped and logged at debug level.
- [ ] Before forwarding, a `listener_pickups` row (operator, master chat ID, message ID, listened channel) is recorded. An album is forwarded as one grouped forward. The channel's last seen message ID is advanced after the forward.
- [ ] Webhook: a forward from the Telegram user ID of an Active listener connection is routed to that connection's operator (as well as forwards from the operator's own login identity, as today). A forward whose `forward_origin` chat and message ID match an unmatched pickup of that operator is a *listened* forward: the pickup is marked matched, and the draft records the listened channel. Previews and review summaries go to the **operator chat** (the operator's own chat with the bot), not the listener account's.
- [ ] After a listened forward is stored, a job deletes it from the listener account's chat with the bot. A failed delete is logged, not retried.
- [ ] A listened draft's review summary names its listened channel ("From ‹title›").
- [ ] FloodWait on forward: wait and retry; over 5 minutes, log an error.
- [ ] `listener_pickups` older than 24 h are pruned by `/tick`.
- [ ] The listener connection's "last post received" is updated.
- [ ] Tests (fake MTProto → webhook update → seam 1): Daraz post in a listened channel → draft and preview naming the channel; channel off → nothing; post without merchant link → nothing; bot's own post → nothing; album with a Daraz link in one part → one draft; listener is the operator's own account and they also forward by hand → the manual one has no listened channel; operator 2's listener forward never becomes operator 1's draft; two operators listening to the same channel → a draft each; forward deleted after storing.
