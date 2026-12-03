# 05 — Listener session expiry and alerts

**What to build:** When the operator's listener session stops working (logged out from another device, revoked, account limited or banned), the listener stops that client, marks the connection Expired, and sends one alert. Network drops reconnect on their own without an alert.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** ready-for-agent

- [ ] Auth errors from Telethon (`AuthKeyUnregistered`, `SessionRevoked`, `UserDeactivated`, `UserDeactivatedBan`, `AuthKeyDuplicated`, and the like) are one atomic Active → Expired step, following the merchant connection pattern from sprint 1 ticket 10: sets expired at, keeps the reason, queues one alert. Other errors (network, timeouts) reconnect with backoff and change nothing.
- [ ] Alert in the operator chat: "Your listener connection (‹account›) stopped working: ‹reason›. Reconnect it in the portal → Listener." One alert per expiry; connecting again resets it.
- [ ] An Expired connection's client is stopped; the portal shows Expired with Reconnect, which runs the login steps from ticket 02 and keeps the listened channels.
- [ ] Tests (fake MTProto raising errors): revoked session → one alert, status Expired, no more forwards; second error → no second alert; reconnect → listening resumes and a later expiry alerts again; network error → reconnect, no alert.

## Comments

**2026-12-04 (from ticket 03):** `connection.record_expired(db, user_id, connected_at, reason)` already exists: the atomic Active → Expired step, guarded by `connected_at`. Listing channels with a session Telegram ended calls it, and the portal shows Reconnect. This ticket adds the single alert (`alerted_at` is on the table, unused), and detection in the running listener. Telethon's auth errors already map to `Refusal.SESSION_ENDED` in `telethon_mtproto._refusal`.
