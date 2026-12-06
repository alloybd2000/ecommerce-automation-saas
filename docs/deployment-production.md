# Deploying production (paid plan, never sleeps)

The environment the client's operators use. The backend runs on a paid Render plan that
never sleeps, so the listener keeps its Telegram connections open
([ADR-0002](adr/0002-render-free-tier-hosting.md), Phase 2 note;
[ADR-0005](adr/0005-listener-connection-forwards-to-the-bot.md)). For a free environment
to develop and test on, see [deployment-testing.md](deployment-testing.md).

The steps themselves are in [deployment-render.md](deployment-render.md). This page says
what to do differently at each one. Prices and plan names come from
[research/keep-awake-with-cron-job-org.md](research/keep-awake-with-cron-job-org.md),
which read Render's pages on 2026-12-06; check them again before paying.

## What differs from the free setup

| | Production |
|---|---|
| Backend plan | The cheapest paid web service: `0.5c-512mb` (its older name, `starter`, still works), $7 a month, 0.5 CPU and 512 MB. It needs a payment method on the Render workspace. |
| Sleeping | None, so no keep-awake ping. The 6-hourly `/tick` job stays for timed work. |
| Portal | A Render static site, as in the guide. |
| Database | Supabase, as in the guide. The free plan works. A free project pauses after a long period without activity; resume it in the Supabase dashboard. |
| Catch-up window | The default, 30 minutes, covers deploys and restarts. |

## The steps, and what differs

Follow [deployment-render.md](deployment-render.md) from step 1 to step 9 with these
differences.

| Step | Difference |
|---|---|
| Before you start | Add a payment method to the Render workspace. |
| 2. Secrets | Generate new ones for production and keep them in a password manager. Never reuse a test or local `CREDENTIALS_MASTER_KEY`. |
| 3. Backend | After the Blueprint is applied, put the service on the paid plan: see "Putting the backend on the paid plan" below. |
| 3.5 and 9 | Ignore the notes about the first request after a sleep being slow: the service doesn't sleep. |
| 5 and 6 | Use the production bot, and never run the local tunnel with its token: `docker compose --profile tunnel up` points the bot's webhook at your machine and production stops getting updates. |
| 8. Tick | The 6-hourly `/tick` job only. No keep-awake job. |
| 9. Live check | Replace the "wait until the backend sleeps" check with the ones under "Check that it never sleeps". |

### Putting the backend on the paid plan

`render.yaml` still says `plan: free`; changing it is sprint 2 ticket 01
(`.scratch/sprint-2/issues/01-always-on-hosting.md`).

- **Once ticket 01 has landed**, the Blueprint creates the service on the paid plan and
  there is nothing more to do.
- **Until then**, change the backend's instance type in the Render dashboard and set **Auto Sync** to **No** on the Blueprint's **Settings** page.
  Without that, the next push to `main` syncs the Blueprint and puts the service back on
  the free plan: Render's docs say that when dashboard changes "conflict with
  Blueprint-defined configuration, the next Blueprint sync overwrites them".

## Check that it never sleeps

- [ ] Leave the backend without traffic for an hour, then `curl <backend>/health`: it
      answers at once (ticket 01's acceptance check).
- [ ] In that answer, each connected operator under `listeners` has `"listening": true`.
- [ ] Post in a listened channel: the draft appears in the operator's master channel.
- [ ] The Render dashboard shows the paid instance type on the backend.

## Releasing

Auto-deploy is off on both services. A release is tagged on `main` and deployed by hand:
[branching.md](branching.md), "Release", and [deployment-render.md](deployment-render.md),
"Routine deploys". After a deploy:

- Run `set-webhook` again if the release handles a new kind of Telegram update (step 6).
- Check `/health`, and that each listener is listening again.

Roll back by redeploying the previous tag. The database is not rolled back.

## Things to know

- **Deploys and the listener.** Render keeps the old instance running for a short time
  after the new one is live, so two processes may hold the same listener session at once.
  Whether Telegram then ends that session, which would show as an expired listener
  connection in the portal, has not been checked (open question 5 in the research note).
  After each deploy, look at the portal's Listener card or `/health`.
- **Monitoring.** Nothing watches production today. A cron-job.org job calling
  `GET <backend>/health` every 5 minutes, with failure notifications on and "save
  responses" off, would report an outage by email. It is optional here, since the service
  doesn't need waking.
- **Secrets.** "Changing secrets" in [deployment-render.md](deployment-render.md) says
  what to do after changing each one. Changing `CREDENTIALS_MASTER_KEY` makes every
  operator paste their Daraz cookies again and reconnect their listener.
- **Going back to free.** The plan can be changed back at any time; listening then needs
  the keep-awake ping from [deployment-testing.md](deployment-testing.md) and loses its
  reliability.
