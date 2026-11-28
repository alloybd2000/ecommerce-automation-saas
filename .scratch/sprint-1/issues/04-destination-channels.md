# 04 — Destination channels

**What to build:** In the portal, the operator registers their destination channels by `@username` or chat ID, sees each one's title and status, re-verifies, and removes them. Nobody can register a channel they don't administer.

**Blocked by:** 03 — Portal login with Telegram.

**Status:** ready-for-agent

- [x] Registration succeeds only when the bot is an admin with post rights **and** the registering operator is an admin with post rights (`getChatMember` for both). Each failure gives a clear reason.
- [x] Stored per operator: chat ID (unique per operator), title, username, status (OK / Bot not admin / Unreachable), last checked.
- [x] List, re-verify on demand, and remove.
- [x] Portal page for all of the above.
- [x] Tests (seam 1): happy path; bot not admin; operator not admin (operator 2 registering operator 1's channel) → refused; unreachable channel; re-verify updates status; operator 2 cannot see or remove operator 1's channels.

## Comments

**2026-11-28 — implemented (agent):** Portal API `GET/POST /api/channels`, `POST /api/channels/{id}/verify`, `DELETE /api/channels/{id}` (state changes need the CSRF token; another operator's channel is a 404). Migration 0005 adds `channels`. Portal: a "Destination channels" section under the login card.

- A channel can be typed as `@username`, `username` or a numeric chat ID. Anything else is refused before Telegram is asked.
- Refusals (422, each with a reason): can't reach the channel, not a channel (groups and private chats are refused), the bot can't post, you can't post. The same channel twice gives 409. If Telegram doesn't answer, the result is 502 "try again", and nothing is stored or changed.
- "Can post" means the channel's creator, or an administrator with `can_post_messages`.
- Re-verify checks only the bot (status OK / Bot not admin / Unreachable) and refreshes the title and username. Whether the operator is still an admin is checked once, at registration. The statuses describe the bot, and publishing (05) re-checks the bot's rights before each send.
- The fake Telegram models channels: a private channel the bot is not in is "chat not found", and only an admin bot may look up other members.
- Not yet verified against the real bot; the portal page was typechecked and built only.
