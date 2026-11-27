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

## Running locally against a real Telegram bot

Telegram only delivers webhooks to a public HTTPS URL, so the local server is exposed
through a tunnel (ngrok here; any tunnel works).

1. In Telegram, create a bot with @BotFather (`/newbot`) and put its token in `.env` as
   `TELEGRAM_BOT_TOKEN`. Set `TELEGRAM_WEBHOOK_SECRET` to a random string
   (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
2. Find your Telegram user ID (e.g. message @userinfobot) and allowlist yourself:
   `.venv/bin/python -m app.cli add-operator --telegram-id <id> --name "<name>"`.
3. Start the server: `.venv/bin/uvicorn app.asgi:app --port 8000`.
4. In another terminal: `ngrok http 8000`, and copy the `https://…` forwarding URL.
5. `.venv/bin/python -m app.cli set-webhook --url https://<tunnel-host>/telegram/webhook`
6. Forward any post (text or photo) to your bot: the preview comes back in the chat.
   A message from another Telegram account gets no reply.
7. `.venv/bin/python -m app.cli check-listen-notify` confirms the job queue's connection mode.

When done, stop the tunnel. Telegram will retry the webhook and then give up; point it
elsewhere with `set-webhook` again (a bot has one webhook at a time).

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
