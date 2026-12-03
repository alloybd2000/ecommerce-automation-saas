# 02 — Listener connection in the portal

**What to build:** An operator connects their own Telegram account in the portal (phone → login code → 2FA password if set), sees its status, and can disconnect it, which logs the session out and wipes it. Nothing is listened to yet. This also puts the MTProto client seam and its fake in place for every later ticket.

**Blocked by:** None — can start immediately (live use needs ticket 01's API ID and hash).

**Status:** ready-for-agent

- [ ] Telethon is added. All MTProto access goes through one narrow interface (log in steps, get me, list dialogs, subscribe to new messages and albums, fetch history after a message ID, forward, delete own messages, log out). The real implementation wraps Telethon with `StringSession`; `tests/fake_mtproto.py` implements the same interface for tests.
- [ ] Portal API: start login (phone) → Telegram sends a code; verify code → done, or "password needed"; verify password → done. The pending login (phone code hash) is kept server-side, per operator, and expires after 10 minutes. Wrong code, expired code, wrong password and FloodWait give clear messages.
- [ ] On success, `listener_connections` stores (per operator, one row) the session string encrypted with the credential vault, the account's Telegram user ID and display name, status Active. The session string is never returned by the API.
- [ ] One Telegram account can be the active listener of only one operator (refused with a clear message otherwise).
- [ ] Disconnect calls `log_out()` (best effort) and deletes the session; status becomes Not connected.
- [ ] Portal: a new **Listener** page with the connect steps, status (account name, Active / Expired / Not connected, last post received — empty for now), and Disconnect. Before connecting, a note recommends a spare Telegram account and explains the ban risk.
- [ ] `/health` lists each operator's listener connection status.
- [ ] Tests (seam 1 + fake MTProto): connect without 2FA; with 2FA; wrong code; expired pending login; same account by a second operator → refused; disconnect → logged out and wiped; operator 2 can't read or change operator 1's connection; session never in an API response.
