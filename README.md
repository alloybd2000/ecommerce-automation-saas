# Tech Stack

Everything runs on free tiers for now; paid tiers come later, based on traffic.
The architecture decisions behind this list are in [`docs/adr/`](docs/adr/).

| Area | Choice | Notes |
|---|---|---|
| Portal (frontend) | React, Vite, Tailwind CSS, TypeScript | `portal/`. Talks only to the portal API, on the same origin (system fonts, no web fonts). No component library: a small UI kit in `portal/src/ui.tsx`, and colours as theme tokens in `portal/src/index.css` for the light and dark themes. |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 (async, psycopg 3), Alembic | `backend/`. One process holds the portal API, the Telegram webhook, `/health` and the job worker ([ADR-0002](docs/adr/0002-render-free-tier-hosting.md)). |
| Jobs and queue | Procrastinate, a job queue stored in Postgres | Runs inside the backend process. No Redis ([ADR-0002](docs/adr/0002-render-free-tier-hosting.md)). |
| Database | PostgreSQL | Supabase (free) in production, Docker locally. The only data store: operator data, the job queue and the link cache. |
| Telegram | One shared bot, Bot API over HTTPS (httpx), webhook | Posts enter by being forwarded to the bot ([ADR-0001](docs/adr/0001-forward-to-bot-ingestion.md)); all operators share one bot ([ADR-0003](docs/adr/0003-one-shared-bot-multi-tenant-ready.md)). The portal logs in with Telegram ([ADR-0004](docs/adr/0004-telegram-login-as-identity.md)). |
| Daraz affiliate links | Not decided yet | Ticket 02 (spike) checks for an official API, otherwise how the dashboard's link generator is called with the operator's own connection. |
| Hosting | Render free web service (backend) and static site (portal) | Ticket 12. Timed work is triggered by an external cron (cron-job.org) calling `/tick` ([ADR-0002](docs/adr/0002-render-free-tier-hosting.md)). |
| Local development | Docker Compose, ngrok tunnel | See "Running locally" below. |
| Quality checks | pytest (real Postgres, Telegram faked at the HTTP layer), respx, mypy (strict), ruff; `tsc` for the portal | |

Not used, although the original brief planned them: Redis and Celery/ARQ (replaced by
Postgres and Procrastinate), Telethon listening to channels (replaced by forwarding to the
bot), aiogram (the bot calls the Bot API directly), and WebSockets/SSE (nothing needs
live updates yet). WhatsApp (Node.js, Baileys) is out of scope for now.

# Deployment

[`docs/deployment-render.md`](docs/deployment-render.md) deploys the system to Render and
Supabase, step by step.

# User manual

[`docs/user-manual.md`](docs/user-manual.md) explains how to onboard the Telegram bot
(system owner) and how to use it (operator), for what works so far.

# Running locally

Everything (Postgres, backend, portal, and an ngrok tunnel for the real Telegram bot) runs
with Docker Compose from `backend/`:

```sh
cd backend
docker compose --profile tunnel up -d
```

See [`backend/README.md`](backend/README.md) → "Quick start" for the URLs and everyday
commands, and "Against a real Telegram bot" for first-time setup (`.env`, bot token,
allowlist, @BotFather `/setdomain`).

# Deployment

The project will be deployed on [Render](https://render.com/), with Postgres on Supabase.
Steps are in [`backend/README.md`](backend/README.md) → "Deploying" (ticket 12).
