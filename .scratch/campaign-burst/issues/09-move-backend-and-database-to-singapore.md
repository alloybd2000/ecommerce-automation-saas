# 09 — Move the backend and the database to Singapore, on a paid backend instance

**What to build:** Production runs the backend in Oregon on Render's free instance (0.1 CPU, no metrics) and the database in Tokyo. Put both in Singapore and the backend on a paid instance. Neither provider changes a region in place, so both are new resources and a short planned outage. See `../spec.md`.

**Blocked by:** nothing. Do it in a quiet hour, not during a campaign.

**Status:** ready-for-human

Agent part (a pull request, before the move):

- [ ] `render.yaml`: `region: singapore` and the paid plan, so a Blueprint cannot create a free Oregon service again.
- [ ] `docs/deployment-render.md` and `docs/deployment-production.md`: the regions, the plan, the pool size, the tick interval, and the move steps below as a runbook.
- [ ] ADR-0002: a dated consequence recording that production ran on the free instance until this move, and why it moved.

Human part:

- [ ] Measure first: from the current backend, time 20 `select 1` round trips to the database. Write the median here.
- [ ] Create a Supabase project in ap-southeast-1 (Singapore), free plan. Set the pooler's pool size to fit ticket 02's settings (about 40).
- [ ] Create a Render web service in Singapore on the Starter instance ($7 a month), with the environment of the current one. Keep the current service running until the cutover.
- [ ] Cutover: stop the old service (so nothing writes), dump the old database and restore it into the new one, point the new service at it, start it, run `set-webhook` for the new URL, point the portal's API URL and cron-job.org at the new URL.
- [ ] Check: a forwarded post becomes a draft; the listener reconnects and catches up; a merchant connection still opens (the vault key moved with the environment); Publish now reaches a destination channel.
- [ ] cron-job.org calls `/tick` every minute, as ADR-0002 planned.
- [ ] Measure again: the same 20 round trips. Write the median here.
- [ ] Keep the old database for a week, then delete the old service and project.
- [ ] After the next busy hour, read Render's CPU and memory graphs. Move to the 1 CPU, 2 GB instance ($25 a month) only if CPU sits at its limit.

## Comments
