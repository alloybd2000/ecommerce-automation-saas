# 01 — Always-on hosting and Telegram app credentials

**What to build:** The backend runs on a paid Render plan that never sleeps, so the listener can hold its Telegram connections open (ADR-0002 note, ADR-0005). The system has its own Telegram application ID and hash for MTProto.

**Blocked by:** Sprint 1 ticket 12 — Deploy to Render + Supabase.

**Status:** ready-for-human

- [ ] `render.yaml`: the web service is on `plan: starter` (or the plan chosen), and the free plan's sleep notes are removed from `docs/deployment-render.md`.
- [ ] A Telegram application is created at https://my.telegram.org → API development tools, under the system owner's account. `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` are added to `render.yaml` (`sync: false`), `backend/.env.example` and the Render dashboard.
- [ ] The cron-job.org `/tick` job is left as it is (6-hourly): it no longer has to wake the service, but its timed work still runs.
- [ ] After the switch, `/health` answers immediately after an hour of no traffic (the service didn't sleep).
