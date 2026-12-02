# 12 — Deploy to Render + Supabase

**What to build:** The backend from ticket 01 and the portal from ticket 03 run on a Render free web service against Supabase Postgres, and the operator's real bot points its webhook at it. An allowlisted operator forwards a post and gets the preview back from the deployed service.

**Blocked by:** 01 — Walking skeleton; 03 — Portal login with Telegram.

**Status:** ready-for-human

Needs the owner's Render and Supabase accounts and a git remote for Render to deploy from. Steps: [`docs/deployment-render.md`](../../../docs/deployment-render.md).

- [ ] Supabase project created; the **session pooler** connection string (port 5432) is used as `DATABASE_URL` (Render has no IPv6 egress; the transaction pooler does not support `LISTEN`).
- [ ] The connection mode is checked with `python -m app.cli check-listen-notify` against that URL: `LISTEN/NOTIFY` works (keep `JOBS_LISTEN_NOTIFY=true`), or the polling fallback is configured (`JOBS_LISTEN_NOTIFY=false`). The result is noted in this ticket.
- [ ] Render web service created from `render.yaml` (free plan, `rootDir: backend`); `DATABASE_URL` and `TELEGRAM_BOT_TOKEN` entered; migrations run on start; `/health` returns `{"status": "ok", "database": "ok"}`.
- [ ] The operator is allowlisted (`allowlist`) in the Supabase database and logs in to the portal once and the bot's webhook is set to the Render URL with Render's `TELEGRAM_WEBHOOK_SECRET` (`set-webhook`).
- [ ] Portal (ticket 03) deployed as a Render static site (Vite build), with a rewrite `/api/*` → the backend service so the portal and API share one origin. @BotFather `/setdomain` set to the portal's domain (a bot has one login domain at a time; this replaces the local tunnel domain).
- [ ] Live check: the operator forwards a post → preview arrives in the operator chat; a stranger messages the bot → nothing; a forward sent while the service sleeps still gets its preview after wake-up.
