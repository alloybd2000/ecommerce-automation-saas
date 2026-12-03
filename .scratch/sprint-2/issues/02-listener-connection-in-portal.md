# 02 — Listener connection in the portal

**What to build:** An operator connects their own Telegram account in the portal (phone → login code → 2FA password if set), sees its status, and can disconnect it, which logs the session out and wipes it. Nothing is listened to yet. This also puts the MTProto client seam and its fake in place for every later ticket.

**Blocked by:** None — can start immediately (live use needs ticket 01's API ID and hash).

**Status:** done (live login against Telegram waits for ticket 01's API ID and hash)

- [x] Telethon is added. All MTProto access goes through one narrow interface (log in steps, get me, list dialogs, subscribe to new messages and albums, fetch history after a message ID, forward, delete own messages, log out). The real implementation wraps Telethon with `StringSession`; `tests/fake_mtproto.py` implements the same interface for tests.
- [x] Portal API: start login (phone) → Telegram sends a code; verify code → done, or "password needed"; verify password → done. The pending login (phone code hash) is kept server-side, per operator, and expires after 10 minutes. Wrong code, expired code, wrong password and FloodWait give clear messages.
- [x] On success, `listener_connections` stores (per operator, one row) the session string encrypted with the credential vault, the account's Telegram user ID and display name, status Active. The session string is never returned by the API.
- [x] One Telegram account can be the active listener of only one operator (refused with a clear message otherwise).
- [x] Disconnect calls `log_out()` (best effort) and deletes the session; status becomes Not connected.
- [x] Portal: a new **Listener** page with the connect steps, status (account name, Active / Expired / Not connected, last post received — empty for now), and Disconnect. Before connecting, a note recommends a spare Telegram account and explains the ban risk.
- [x] `/health` lists each operator's listener connection status.
- [x] Tests (seam 1 + fake MTProto): connect without 2FA; with 2FA; wrong code; expired pending login; same account by a second operator → refused; disconnect → logged out and wiped; operator 2 can't read or change operator 1's connection; session never in an API response.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Seam** (`app/listener/mtproto.py`): `Mtproto` with `send_code`, `sign_in_with_code`, `sign_in_with_password`, `log_out`. Each call opens a Telethon client for one session string and closes it, so the multi-request login stays stateless: the half-logged-in session travels between steps, sealed, in `listener_logins`. **Deviation:** the interface has only what this ticket uses. List dialogs, subscribe, fetch history, forward and delete are added by tickets 03/04/06 with their tests, rather than written now untested. Telethon errors are mapped to `Refusal` kinds with operator-facing reasons; FloodWait is passed on, not slept through (`flood_sleep_threshold=0`).
- **Real adapter** (`app/listener/telethon_mtproto.py`): the only module that imports Telethon (1.46.0; mypy ignores its missing types). It isn't exercised against Telegram by the tests; one test checks that it refuses without `TELEGRAM_API_ID`/`TELEGRAM_API_HASH`.
- **Domain** (`app/listener/connection.py`): start login (replaces one in progress), code (wrong → try again; expired → start again), 2FA password, cancel, disconnect (wipes first, then `log_out()` best effort; wipes even if Telegram can't be reached). A login runs out after `LISTENER_LOGIN_SECONDS` (10 min). Sessions are sealed with the vault, bound to `listener_connection:<user>` / `listener_login:<user>`.
- **One account, one operator:** `listener_connections.telegram_user_id` is unique. A second operator logging in with a taken account is refused, and the new session is logged out; a race between two hits the unique constraint and is treated the same. Connecting another account replaces the operator's connection and logs the old session out.
- **Portal API:** `GET /api/listener`, `POST /api/listener/login` `{phone}`, `POST /api/listener/login/code` `{code}`, `POST /api/listener/login/password` `{password}`, `DELETE /api/listener/login`, `DELETE /api/listener`. Bodies are read by hand, as with Daraz cookies, so a validation error never echoes the password.
- **Portal:** a "Listener" card on the settings page, after Destination channels. **Deviation:** the portal is one page, so it's a card rather than a separate page. Ticket 03 adds the channel list to the same card. "Last post received" shows nothing until ticket 04 sets it.
- **Found while testing:** reads after an upsert returned the old row, because sessions don't expire on commit and Core upserts don't refresh objects already loaded. The listener's reads use `populate_existing`.
- `/health` gains `listeners`: status, last post, found expired, per operator.
- Tests: `tests/test_listener_connection.py` (22), with `tests/fake_mtproto.py`. Full suite 250 passed; mypy and ruff clean; portal builds.
- **Not done here:** `render.yaml` env vars (ticket 01); a live login against real Telegram, which needs the API ID and hash from ticket 01.
