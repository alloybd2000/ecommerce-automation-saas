# Spec: Campaign burst — keep listening, converting and publishing fast when every source posts at once

Status: ready-for-agent

## Problem Statement

At midnight on 2026-12-08 a Daraz campaign started and every source channel posted at once. Operators reported that picking posts up, converting them and publishing them all became very slow. One operator can listen to as many as 500 source channels and publish to 20 to 50 destination channels, so a burst is thousands of posts and tens of thousands of sends.

The investigation is in `docs/research/slow-pipeline-under-a-campaign-burst.md`. In short:

- Every step after the webhook is a job, and the worker runs one job at a time. Conversion, publishing and button answers wait in one line.
- The backend is in Oregon and the database in Tokyo. A post costs about 130 database round trips, one after another.
- The backend runs on Render's free instance (0.1 CPU), not the paid plan ADR-0002 calls for since the listener arrived.
- The database was not the limit: its CPU was 95 to 100 percent idle during the burst. The cron was not the limit either: it only does housekeeping.

## Solution

Run jobs side by side, with publishing and button answers never waiting behind conversion. Put the backend and the database in one region on a paid backend instance. Make each post cost fewer round trips. Stop losing work under Telegram's and Daraz's limits. Tell the operator when there is a backlog.

Two ceilings stay by design and are not removed: Telegram's 20 messages a minute per destination channel, and a deliberate gap between one operator's calls to Daraz (ticket 07 decides its size).

## User Stories

### Speed

1. As an operator, I want a post picked up during a campaign to show in my master channel within a minute or two, not hours.
2. As an operator, I want pressing Publish now to answer at once, however many posts are converting.
3. As an operator, I want publishing to one destination channel not to wait for another.
4. As an operator, I want a product that ten of my sources post at once converted once, not ten times.

### Nothing lost

5. As an operator, I want no draft left showing "Converting…" for good.
6. As an operator, I want every post my listener hears to reach the bot, even when Telegram asks my account to slow down.
7. As an operator, I want a publish that gave up resumed within minutes, not at the next 6-hourly tick.

### Knowing what is happening

8. As an operator, I want one message in my master channel when there is a backlog, saying about how long it is, so that I don't take slow for broken.
9. As the system owner, I want the backend's CPU and memory graphs, so that the next slowdown can be read and not guessed.

## Implementation Decisions

- **Worker:** `Jobs._run_worker` (`backend/app/jobs.py`) passes `concurrency` (a server setting). Jobs go to separate queues, each with its own worker and concurrency, so that one cannot starve another: conversion (`send_preview`, `flush_album`), publishing (`publish`), and quick replies (`answer_button`, notes, alerts, edits). Finished jobs are deleted (`delete_jobs`).
- **Channel turns:** `publishing.claim_next` relies on "The job's sends run one at a time". With several publish jobs, checking a channel's turn and taking it become one step, so two jobs cannot both send in the same second.
- **Connections:** SQLAlchemy's pool, Procrastinate's pool and the LISTEN connection together stay under the Supabase pooler's pool size. Both sides are settings.
- **Master channel:** its sends go through `SendRateLimiter` like deliveries. A 429 waits `retry_after` and does not use up one of the job's retries. `/tick` re-queues drafts stuck in converting, as it does for publishing.
- **Listener:** forwards to the bot are paced per account, and a post whose forward was given up is not marked seen, so the next catch-up finds it.
- **Conversion:** the cache is asked again inside the operator's turn with the merchant, so a product is generated once however many drafts wait for it. The size of the gap is ticket 07's decision, after ticket 06 finds what Daraz allows.
- **Round trips:** `pool_pre_ping` is replaced by `pool_recycle`; the short transactions in `links/conversion.py` and `publishing.py` are merged where no call to Telegram or a merchant sits between them; a destination channel's admin check is reused for a few minutes.
- **Hosting:** a new Render web service in Singapore on a paid instance and a new Supabase project in ap-southeast-1 (Singapore), on the free plan. Neither provider changes a region in place. `render.yaml` names the region and the plan. cron-job.org calls `/tick` every minute. ADR-0002 gains a dated consequence.
- **Schema:** no change is expected. If a ticket needs one, it goes on the `migration` branch, additive only.

## Testing Decisions

Seam as before: the webhook and the fake listener, real Postgres, the fake Telegram API recording calls and times. New: a burst test that feeds a few hundred posts and asserts what no unit test can: a button is answered while conversions wait, no channel gets two sends inside its limit, a product is generated once, and no draft is left converting. Each ticket lists its cases.

## Out of Scope

- Supabase Pro. It does not change speed. Buy it for backups and memory headroom when the data must not be lost.
- Sending faster than Telegram allows (paid broadcasts).
- More than one backend process. The rate limiter and the Daraz pacer live in one process and stay there.
- Redis or another queue.
- Changing how Duplicates are held (ADR-0008) or the auto-publish limit of 200 an hour.
