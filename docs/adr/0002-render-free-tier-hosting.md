# Render + Supabase hosting, Postgres as the only data store, external tick for timed work

The original brief (v2.1, §4.1, §10) planned Docker Compose on a VPS with Redis/ARQ, MinIO, and Next.js. The first sprint has to run with no credit card, so we use one Render free web service (FastAPI: API, bot webhook, publishing, scheduler), a Render static site for the React (Vite) portal, and Supabase free Postgres. Postgres also holds the job queue and the affiliate-link cache, so there is no Redis. No media is stored, because the bot republishes by Telegram `file_id`. A free service sleeps when idle, so an external cron (cron-job.org) calls `POST /tick` every minute to fire scheduled posts and merchant session checks.

## Consequences

- When the service is asleep, the first forwarded post can take 30–60 s to appear while it starts. Telegram retries the webhook, so the post is not lost.
- After the first sprint we move to a paid Render plan. `/tick` then switches to a Render Cron Job (or stays as it is), and the service no longer sleeps. The Postgres-only design stays. Redis comes back only if load shows it is needed.
