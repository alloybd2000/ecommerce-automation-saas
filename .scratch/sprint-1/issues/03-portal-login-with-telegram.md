# 03 — Portal login with Telegram

**What to build:** The operator opens the portal, clicks "Log in with Telegram", confirms in Telegram, and lands logged in, seeing their name. Non-allowlisted accounts are refused. Logging out ends the session.

**Blocked by:** 01 — Walking skeleton.

**Status:** ready-for-agent

- [ ] React (Vite) portal deployed as a Render static site, talking only to the portal API.
- [ ] The Telegram Login Widget's data is verified on the backend (hash checked with the bot token, freshness window enforced).
- [ ] The login identity `(telegram, telegram_user_id)` maps to an operator with their own uuid. The first allowlisted login creates the operator.
- [ ] Non-allowlisted Telegram accounts are refused.
- [ ] Session is an HTTP-only secure cookie, with CSRF protection on state-changing requests. Logout clears it.
- [ ] Portal API tests (seam 1): valid login → session; tampered or stale data → refused; non-allowlisted → refused; logout → subsequent calls unauthorised.
