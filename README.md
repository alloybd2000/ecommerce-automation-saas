# Tech Stack

## Initially all are free tier. Paid tier will be initiated later based on traffic

Frontend: React, Tailwind CSS

Backend API: Python (FastAPI), SQLAlchemy, WebSockets/SSE

Workers & Queue: Redis, Celery / ARQ

Automation & Bridges: Playwright (Daraz AdSense), Telethon & aiogram (Telegram), Node.js & Baileys (WhatsApp)

Database & Storage: PostgreSQL(supabase)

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

Render is the place where it will be deployed. For more detail: https://render.com/
