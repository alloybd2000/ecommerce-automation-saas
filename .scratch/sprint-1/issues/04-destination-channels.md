# 04 — Destination channels

**What to build:** In the portal, the operator registers their destination channels by `@username` or chat ID, sees each one's title and status, re-verifies, and removes them. Nobody can register a channel they don't administer.

**Blocked by:** 03 — Portal login with Telegram.

**Status:** ready-for-agent

- [ ] Registration succeeds only when the bot is an admin with post rights **and** the registering operator is an admin with post rights (`getChatMember` for both). Each failure gives a clear reason.
- [ ] Stored per operator: chat ID (unique per operator), title, username, status (OK / Bot not admin / Unreachable), last checked.
- [ ] List, re-verify on demand, and remove.
- [ ] Portal page for all of the above.
- [ ] Tests (seam 1): happy path; bot not admin; operator not admin (operator 2 registering operator 1's channel) → refused; unreachable channel; re-verify updates status; operator 2 cannot see or remove operator 1's channels.
