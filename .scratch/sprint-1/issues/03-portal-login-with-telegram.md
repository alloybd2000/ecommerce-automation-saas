# 03 — Portal login with Telegram

**What to build:** The operator opens the portal, clicks "Log in with Telegram", confirms in Telegram, and lands logged in, seeing their name. Non-allowlisted accounts are refused. Logging out ends the session.

**Blocked by:** 01 — Walking skeleton.

**Status:** ready-for-agent

- [ ] React (Vite) portal, talking only to the portal API on the same origin (`/api` proxied to the backend), so the session cookie is first-party. Verified locally against the real bot through the tunnel domain (registered with @BotFather `/setdomain`). Deploying it as a Render static site is ticket 12.
- [ ] The Telegram Login Widget's data is verified on the backend (hash checked with the bot token, freshness window enforced).
- [ ] The login identity `(telegram, telegram_user_id)` maps to an operator with their own uuid. The first allowlisted login creates the operator.
- [ ] Non-allowlisted Telegram accounts are refused.
- [ ] Session is an HTTP-only secure cookie, with CSRF protection on state-changing requests. Logout clears it.
- [ ] Portal API tests (seam 1): valid login → session; tampered or stale data → refused; non-allowlisted → refused; logout → subsequent calls unauthorised.

## Comments

**2026-11-27 — scope (operator + agent):** The Render static-site deploy moved to ticket 12. The portal and API share one origin: locally, the Vite dev server proxies `/api` (and the bot webhook) to the backend, and the ngrok domain points at the portal; on Render, a static-site rewrite `/api/*` → backend does the same. This keeps the session cookie first-party (SameSite=Lax) and avoids third-party cookie blocking.
