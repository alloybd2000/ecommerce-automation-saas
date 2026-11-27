# Backend

One FastAPI process holds the Telegram webhook, `/health`, and the Postgres-backed job
worker (Procrastinate). See `docs/adr/` for why.

## Local development

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
docker compose up -d                  # Postgres on localhost:54329
cp .env.example .env                  # fill in the bot token and webhook secret
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.asgi:app --reload
```

## Checks

```sh
.venv/bin/pytest          # needs the docker compose Postgres; creates/drops `app_test`
.venv/bin/mypy
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

Tests drive the HTTP edges (the Telegram webhook, `/health`) with crafted updates, fake the
Telegram Bot API at the outbound HTTP layer (`tests/fake_telegram.py`), run against a real
Postgres, and run the job worker until the queue is empty before asserting.

## Operations

```sh
python -m app.cli add-operator --telegram-id <id> --name "<name>"   # allowlist an operator
python -m app.cli set-webhook --url https://<service>.onrender.com/telegram/webhook
python -m app.cli check-listen-notify                                # LISTEN/NOTIFY or polling?
```

## Deploying (Render free + Supabase)

1. Supabase: create a project; copy the **Session pooler** connection string (port 5432).
   Render has no IPv6 egress, so the direct connection is not reachable; the transaction
   pooler (port 6543) does not support `LISTEN`.
2. Locally, with `DATABASE_URL` set to that string, run `python -m app.cli check-listen-notify`.
   If it fails, set `JOBS_LISTEN_NOTIFY=false` on Render (the worker polls every
   `JOBS_POLLING_INTERVAL_SECONDS`).
3. Render: New → Blueprint → this repo (`render.yaml`). Enter `DATABASE_URL` and
   `TELEGRAM_BOT_TOKEN`. `TELEGRAM_WEBHOOK_SECRET` is generated.
4. Run `add-operator` for the operator's Telegram ID, then `set-webhook` with the Render URL
   (use the same `TELEGRAM_WEBHOOK_SECRET` locally as Render generated).
5. Forward a post to the bot; the preview comes back in the operator chat.
