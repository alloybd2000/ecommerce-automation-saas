# 02 — Run several jobs at once, with publishing and replies in their own queues

**What to build:** The worker stops being a single line. Conversion, publishing and quick replies each have a queue and a concurrency of their own, so a button press is answered at once and a publish never waits behind conversions. See `../spec.md`.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [x] Server settings for each queue's concurrency. `Jobs._run_worker` (`backend/app/jobs.py`) passes them; today it passes none and Procrastinate's default is 1.
- [x] Three queues: conversion (`send_preview`, `flush_album`), publishing (`publish`), quick replies (everything else: `answer_button`, notes, alerts, `edit_message`, `redraw_summary`, checks). Each has its own worker in the one process, restarted like today's.
- [x] A channel's turn is checked and taken in one step. Today `publishing.claim_next` asks `limiter.delay` and `deliver` calls `limiter.take` later, which is safe only while "The job's sends run one at a time". Two publish jobs must not both send to one channel inside its limit, nor together pass the bot-wide limit.
- [x] Two jobs for the same draft cannot run at once (a lock per draft, or Procrastinate's `lock`), so a draft is never converted or published twice.
- [x] Connection pools fit the pooler: `create_engine` (`backend/app/db.py`) takes `pool_size` and `max_overflow` from settings; SQLAlchemy plus Procrastinate's pool plus the LISTEN connection stay under the Supabase pool size (15 today; ticket 09 raises it). A session waiting for a connection fails with a clear log line, not a 30-second silence.
- [x] Finished jobs are deleted (`delete_jobs`), so the queue tables stop growing.
- [x] The Daraz pacer and the rate limiter stay one per process; check both are safe when several jobs await them.
- [x] Tests: with 50 conversions queued, a button answer runs before they finish; with conversions queued, a publish starts at once; two publish jobs to one channel keep to its per-second and per-minute limits; two publish jobs never claim the same delivery; a draft's two jobs do not overlap; succeeded jobs leave no rows.
- [x] `docs/deployment-render.md`: the new settings and their defaults.

## Comments

**2026-12-08 — implemented on `feature/02-several-jobs-at-once`.**

- Queues `conversion`, `publishing` and `default` (quick replies; Procrastinate's default, so jobs queued before the deploy still run). Defaults: 2, 3 and 2 jobs at once.
- A channel's turn is checked and taken in one step right before the send (`SendRateLimiter.reserve`). A failed admin check still costs no turn.
- One job per draft at a time: Procrastinate `lock` in `mutex` mode on `send_preview`, `flush_album`, `publish` and `redraw_summary`.
- Found in review: a job whose process is killed would hold its draft's lock for good. Jobs left by a worker with no heartbeat for 30 s are queued again, at start, on `/tick` and every 30 s.
- Connections: defaults add up to 13 of the pooler's 15 (app 5 + 2, job queue 3, LISTEN 3); the service refuses to start over `DATABASE_CONNECTION_LIMIT`.
- Not done as written: "fails with a clear log line" is SQLAlchemy's own pool-timeout error after `DATABASE_POOL_TIMEOUT_SECONDS` (15), not a log line of ours. The queue tests hold 12 conversions, not 50. No test runs `send_preview` against `flush_album` for one draft; the lock is tested with two publish jobs.
- Jobs queued before the deploy carry no lock, so one may overlap a new job for the same draft once. Deliveries are still sent at most once.
