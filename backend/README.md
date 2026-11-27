# Backend

One FastAPI process holds the Telegram webhook, `/health`, and the Postgres-backed job
worker (Procrastinate). See `docs/adr/` for why.

## Local development (Docker)

Everything runs in Docker: Postgres, and the backend with live reload (the source is
bind-mounted, so edits restart the server). Tests, mypy, ruff and the CLI run in the same
container.

```sh
cp .env.example .env        # fill in TELEGRAM_BOT_TOKEN; set TELEGRAM_WEBHOOK_SECRET
docker compose up -d --wait # Postgres + backend on http://localhost:8000 (migrations run on start)
docker compose logs -f backend
```

| Task | Command |
|---|---|
| Tests | `docker compose run --rm backend pytest` |
| Typecheck | `docker compose run --rm backend mypy` |
| Lint / format | `docker compose run --rm backend sh -c "ruff check . && ruff format --check ."` |
| CLI | `docker compose exec backend python -m app.cli <command>` |
| New migration | `docker compose exec backend alembic revision -m "<message>"` |
| Rebuild after changing dependencies | `docker compose build backend` |
| Stop (keep data) / wipe data | `docker compose down` / `docker compose down -v` |

Postgres data lives in the `pgdata` volume. The tests create and drop their own
`app_test` database, so they never touch development data. Inside the compose network the
database is `postgres:5432`; from the host it is `localhost:54329`.

The image's `prod` stage (`docker build --target prod .`) runs migrations, then the server
on `$PORT`. Render currently deploys with its native Python runtime (`render.yaml`); see
ticket 12.

### Against a real Telegram bot

Telegram only delivers webhooks to a public HTTPS URL. The compose `tunnel` profile
starts an ngrok tunnel to the backend and, once the tunnel is up, a one-shot
`telegram-webhook` service points the bot's webhook at it.

1. In Telegram, create a bot with @BotFather (`/newbot`) and put its token in `.env` as
   `TELEGRAM_BOT_TOKEN`. Set `TELEGRAM_WEBHOOK_SECRET` to a random string
   (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`).
2. Put your ngrok authtoken in `.env` as `NGROK_AUTHTOKEN` (ngrok dashboard → Your
   Authtoken, or the `authtoken:` line of the file `ngrok config check` names). The token
   stays in `.env`, never in the image or the repo.
3. Start everything: `docker compose --profile tunnel up -d`. Check it worked with
   `docker compose logs telegram-webhook` (prints `Webhook set to https://…`); the tunnel
   is also visible at http://localhost:4040. Without a token, `docker compose logs ngrok`
   says so and the webhook is left unchanged.
4. Find your Telegram user ID (e.g. message @userinfobot) and allowlist yourself:
   `docker compose exec backend python -m app.cli add-operator --telegram-id <id> --name "<name>"`
5. Forward any post (text or photo) to your bot: the preview comes back in the chat.
   A message from another Telegram account gets no reply.
6. `docker compose exec backend python -m app.cli check-listen-notify` confirms the job
   queue's connection mode.

Re-running step 3 re-registers the webhook, which is needed whenever the tunnel URL changes.
After editing `.env`, use `docker compose --profile tunnel up -d` (it recreates containers
whose settings changed). `docker compose restart` and Docker Desktop's start button reuse
the old environment, so a newly added token is not seen.
When done, `docker compose --profile tunnel stop ngrok`. Telegram retries the webhook and
then gives up; point it elsewhere with `set-webhook --url …` (a bot has one webhook at a time).

## Without Docker for the backend

Postgres still comes from compose (`docker compose up -d postgres`); the backend runs
from a virtualenv and reads `DATABASE_URL=postgresql://app:app@localhost:54329/app` from `.env`.

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.asgi:app --reload --port 8000
.venv/bin/pytest && .venv/bin/mypy && .venv/bin/ruff check .
```

Run the tunnel on the host instead (`ngrok http 8000`) and the CLI as `.venv/bin/python -m app.cli`.

## How the tests work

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
