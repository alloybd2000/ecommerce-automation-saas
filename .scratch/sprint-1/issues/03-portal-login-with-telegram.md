# 03 — Portal login with Telegram

**What to build:** The operator opens the portal, clicks "Log in with Telegram", confirms in Telegram, and lands logged in, seeing their name. Non-allowlisted accounts are refused. Logging out ends the session.

**Blocked by:** 01 — Walking skeleton.

**Status:** ready-for-agent

- [x] React (Vite) portal, talking only to the portal API on the same origin (`/api` proxied to the backend), so the session cookie is first-party. Verified locally against the real bot through the tunnel domain (registered with @BotFather `/setdomain`). Deploying it as a Render static site is ticket 12.
- [x] The Telegram Login Widget's data is verified on the backend (hash checked with the bot token, freshness window enforced).
- [x] The login identity `(telegram, telegram_user_id)` maps to an operator with their own uuid. The first allowlisted login creates the operator.
- [x] Non-allowlisted Telegram accounts are refused.
- [x] Session is an HTTP-only secure cookie, with CSRF protection on state-changing requests. Logout clears it.
- [x] Portal API tests (seam 1): valid login → session; tampered or stale data → refused; non-allowlisted → refused; logout → subsequent calls unauthorised.

## Comments

**2026-11-27 — scope (operator + agent):** The Render static-site deploy moved to ticket 12. The portal and API share one origin: locally, the Vite dev server proxies `/api` (and the bot webhook) to the backend, and the ngrok domain points at the portal; on Render, a static-site rewrite `/api/*` → backend does the same. This keeps the session cookie first-party (SameSite=Lax) and avoids third-party cookie blocking.

**2026-11-27 — verified locally (operator + agent):** Real bot @rootless_95_bot, Docker stack (`docker compose --profile tunnel up -d`), login domain set to the ngrok domain with @BotFather `/setdomain`.

- Log in with Telegram → portal shows the operator's name; reload keeps the session; Log out → login button again. Backend logs: 2 logins (200), 2 logouts (204), `/api/me` 200 while logged in and 401 after; no sessions left in the database after logout.
- A forward after login came back as a preview (the portal login links the operator to the bot, ADR-0004).
- The `add-operator` CLI command is now `allowlist`: the owner allowlists, and the first portal login creates the operator.
- Not covered: expired-session cleanup (rows past `expires_at` are ignored but not deleted yet; a `/tick` job later).

**2026-11-27 — review fixes (agent):** Taking an operator off the allowlist (`allowlist --remove`) ends their portal sessions. Login data must contain only strings and integers. A login signed independently with openssl pins the hash check to Telegram's algorithm. Login data is single-use: each hash is remembered until it would go stale, so a captured copy cannot open another session (`used_telegram_logins`). Logout always clears the cookie. The operator's name follows their Telegram profile.
