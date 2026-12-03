# 05 — Listener session expiry and alerts

**What to build:** When the operator's listener session stops working (logged out from another device, revoked, account limited or banned), the listener stops that client, marks the connection Expired, and sends one alert. Network drops reconnect on their own without an alert.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** done

- [x] Auth errors from Telethon (`AuthKeyUnregistered`, `SessionRevoked`, `UserDeactivated`, `UserDeactivatedBan`, `AuthKeyDuplicated`, and the like) are one atomic Active → Expired step, following the merchant connection pattern from sprint 1 ticket 10: sets expired at, keeps the reason, queues one alert. Other errors (network, timeouts) reconnect with backoff and change nothing.
- [x] Alert in the operator chat: "Your listener connection (‹account›) stopped working: ‹reason›. Reconnect it in the portal → Listener." One alert per expiry; connecting again resets it.
- [x] An Expired connection's client is stopped; the portal shows Expired with Reconnect, which runs the login steps from ticket 02 and keeps the listened channels.
- [x] Tests (fake MTProto raising errors): revoked session → one alert, status Expired, no more forwards; second error → no second alert; reconnect → listening resumes and a later expiry alerts again; network error → reconnect, no alert.

## Comments

**2026-12-04 (from ticket 03):** `connection.record_expired(db, user_id, connected_at, reason)` already exists: the atomic Active → Expired step, guarded by `connected_at`. Listing channels with a session Telegram ended calls it, and the portal shows Reconnect. This ticket adds the single alert (`alerted_at` is on the table, unused), and detection in the running listener. Telethon's auth errors already map to `Refusal.SESSION_ENDED` in `telethon_mtproto._refusal`.

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **One path for an ended session**, however it is found (listening, forwarding, reading the account's chats, deleting the forward): `Listener._session_ended` runs `connection.record_expired`, the guarded Active → Expired step, and halts that operator's listener. `record_expired` queues the alert only when its update changed a row, so finding it ended again doesn't alert again.
- **Alert** (`app/listener/expiry.py`, job `listener_expiry_alert`): "Your listener connection (‹name›, @‹username›) stopped working: ‹reason›" then "Reconnect it in the portal → Listener." Once per expiry, under the row lock (as the merchant alert in `app/expiry.py`); `/tick` re-queues an alert whose job gave up. Connecting again resets `alerted_at` and `connected_at` (ticket 02), so the next expiry alerts again and an old session's late expiry changes nothing.
- **Reason text:** `Refusal.SESSION_ENDED` now says only what happened; the portal's 409 adds "Log in again to reconnect." (`connection.RECONNECT`).
- **Network drops and other errors** reconnect with backoff (ticket 04's supervisor) and change nothing.
- **Review (two-axis) fixes:** an ended session found while forwarding was only logged, and one found through a borrowed client didn't stop the listener (spec); doubled wording in the 409, test docstring, a log line for the tick re-queue (standards). Not changed: the alert job repeats the merchant one's shape (two copies; extract a shared helper if a third appears); the row lock across the send is the existing one-send-per-expiry pattern.
- Tests: `tests/test_listener_expiry.py` (6). Full suite 290 passed; mypy and ruff clean.
