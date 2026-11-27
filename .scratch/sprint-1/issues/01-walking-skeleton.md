# 01 — Walking skeleton: forward → echo preview

**What to build:** An allowlisted operator forwards any post to the bot and gets back, in the operator chat, a copy of that post as a draft preview. A stranger who messages the bot gets nothing. This puts the backend service, Postgres, the job queue, the Telegram webhook, and the test harness in place, and deploys them.

**Blocked by:** None — can start immediately.

**Status:** ready-for-agent

- [x] Backend service (FastAPI) runs the Telegram webhook, `/health`, and the Postgres-backed job runner (Procrastinate) in one process.
- [x] The webhook rejects requests without Telegram's secret-token header, records the forward, enqueues a job, and returns quickly. The job sends the preview.
- [x] The operator is identified by Telegram user ID through an allowlist and login identities scoped by `user_id` (ADR-0003, ADR-0004). Updates from non-operators are ignored.
- [x] A forwarded post becomes a draft in status `ready`, and the preview copies its text, entities, and media `file_id` back to the operator chat.
- [x] `/health` reports database reachability.
- [x] Structured JSON logs carry the draft ID and operator ID.
- [x] Test harness: drives the webhook with crafted updates, fakes the Telegram Bot API at the outbound HTTP layer, and uses a real Postgres. Scenarios: operator forward → preview sent; stranger → nothing sent; missing secret → refused.
- [ ] Deployed to a Render free web service with Supabase Postgres. The connection mode is checked: `LISTEN/NOTIFY` works, or polling fallback is configured. The result is noted in the ticket.
- [x] Jobs survive a restart (a queued job enqueued before a restart runs after it).

## Comments

**2026-11-27 — implementation (agent):** Everything except the deploy is done in `backend/` (tests: `cd backend && .venv/bin/pytest`).

- The operator is seeded with `python -m app.cli add-operator --telegram-id … --name …` until portal login (ticket 03) creates login identities.
- Webhook redelivery is idempotent: an update ID seen again within 24 h (`TELEGRAM_UPDATE_DEDUP_WINDOW_SECONDS`) is a redelivery, tracked in `telegram_updates`; after that the ID may be reused by Telegram and is treated as new. The preview job also has a queueing lock. Old `telegram_updates` rows are not pruned yet (a `/tick` job later).
- Forwards of unsupported kinds (sticker, voice, poll…) and operator messages that are not forwards are ignored silently.
- Jobs retry only transient Telegram failures (network errors, 5xx with exponential backoff from `JOBS_RETRY_BASE_DELAY_SECONDS`, 429 after `retry_after`), up to 3 retries. Permanent errors (400/403) fail the job immediately; the draft then stays `converting`.
- Jobs that were *running* when the process was killed are not recovered automatically (Procrastinate stalled-job recovery); queued jobs are.

**Still open, needs a human (Render + Supabase accounts, git remote):** deploy per `backend/README.md` → "Deploying". Run `python -m app.cli check-listen-notify` against the Supabase session-pooler URL and record the result here: LISTEN/NOTIFY works → keep `JOBS_LISTEN_NOTIFY=true`; otherwise set it to `false` (polling every `JOBS_POLLING_INTERVAL_SECONDS`). Locally against Postgres 16, LISTEN/NOTIFY works.
