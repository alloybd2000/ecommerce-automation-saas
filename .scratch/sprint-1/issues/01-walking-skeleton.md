# 01 — Walking skeleton: forward → echo preview

**What to build:** An allowlisted operator forwards any post to the bot and gets back, in the operator chat, a copy of that post as a draft preview. A stranger who messages the bot gets nothing. This puts the backend service, Postgres, the job queue, the Telegram webhook, and the test harness in place, and deploys them.

**Blocked by:** None — can start immediately.

**Status:** ready-for-agent

- [ ] Backend service (FastAPI) runs the Telegram webhook, `/health`, and the Postgres-backed job runner (Procrastinate) in one process.
- [ ] The webhook rejects requests without Telegram's secret-token header, records the forward, enqueues a job, and returns quickly. The job sends the preview.
- [ ] The operator is identified by Telegram user ID through an allowlist and login identities scoped by `user_id` (ADR-0003, ADR-0004). Updates from non-operators are ignored.
- [ ] A forwarded post becomes a draft in status `ready`, and the preview copies its text, entities, and media `file_id` back to the operator chat.
- [ ] `/health` reports database reachability.
- [ ] Structured JSON logs carry the draft ID and operator ID.
- [ ] Test harness: drives the webhook with crafted updates, fakes the Telegram Bot API at the outbound HTTP layer, and uses a real Postgres. Scenarios: operator forward → preview sent; stranger → nothing sent; missing secret → refused.
- [ ] Deployed to a Render free web service with Supabase Postgres. The connection mode is checked: `LISTEN/NOTIFY` works, or polling fallback is configured. The result is noted in the ticket.
- [ ] Jobs survive a restart (a queued job enqueued before a restart runs after it).
