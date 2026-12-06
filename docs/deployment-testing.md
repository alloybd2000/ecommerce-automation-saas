# Deploying a test environment (free plan, kept awake)

A hosted copy of the system for development and testing: free Render and Supabase plans,
with a cron-job.org ping that stops the backend from sleeping so that listening can be
tried without paying. It is not for operators who depend on it: use
[deployment-production.md](deployment-production.md) for that.

The steps themselves are in [deployment-render.md](deployment-render.md). This page says
what to do differently at each one. The limits and prices quoted here come from
[research/keep-awake-with-cron-job-org.md](research/keep-awake-with-cron-job-org.md),
which read Render's and cron-job.org's pages on 2026-12-06; check them again before
relying on them.

## What this environment is good for

| Good for | Not good for |
|---|---|
| Trying a release on real hosting, with a real bot and real Telegram channels | Operators who rely on auto-publish |
| Trying listening before paying for a plan | Anything that must not miss a post |
| Showing the system to someone | Real operators' Daraz cookies and listener sessions |

Why not: Render says of free instances "Do not use them for production applications" and
that it "might restart a Free web service at any time", and cron-job.org gives no uptime
guarantee. Render's terms say nothing for or against a keep-awake ping.

## Keep it apart from production

Give the test environment its own copy of everything below. Sharing any of them breaks
production or mixes its data.

| Thing | Why it must be separate |
|---|---|
| Telegram bot (a second one from @BotFather) | A bot has one webhook and one login domain. Pointing the production bot at the test backend stops production. |
| Supabase project | Test drafts, operators and the job queue must not reach production data. Never give a test service the production `DATABASE_URL`. |
| `CREDENTIALS_MASTER_KEY`, `TICK_SECRET` | New values, generated in step 2. |
| Render services | A second backend and a second portal, with their own URLs. |
| cron-job.org jobs | They call the test backend's URL with the test secret. |
| Master channel and destination channels | Use test channels. A draft published here goes to whatever channels are registered in this environment's portal. |

`TELEGRAM_API_ID` and `TELEGRAM_API_HASH` can be the same as production's: they identify
the system's Telegram application, not an environment.

## The steps, and what differs

Follow [deployment-render.md](deployment-render.md) from step 1 to step 9 with these
differences.

| Step | Difference |
|---|---|
| 1. Database | A new Supabase project for testing. |
| 2. Secrets | New ones. Don't reuse production's or your local ones. |
| 3. Backend | Create a second Blueprint from the same `render.yaml` and give it its own name. Render allows this: "You can create multiple Blueprints from a single YAML file. Each Blueprint creates and manages a completely independent set of resources." Keep `plan: free`. See "The plan in `render.yaml`" below. |
| 4. Portal | A second static site, with its `/api/*` rewrite pointing at the test backend. |
| 5. Login domain | Run `/setdomain` on the **test** bot with the test portal's host. |
| 6. Webhook | Run `set-webhook` with the **test** bot's token, the test backend's URL and the test service's `TELEGRAM_WEBHOOK_SECRET`. |
| 7. Let yourself in | Allowlist yourself in the test database and set a test master channel. |
| 8. Tick | A 6-hourly `/tick` job for the test backend, plus the keep-awake job below. |
| 9. Live check | Skip the "wait until the backend sleeps" check: with the ping it shouldn't sleep. Do the checks under "Check that it stays awake" instead. |

Which branch the test services deploy is your choice when you create them. `main` shows
what the client has. Deploying `development` here would test a batch on real hosting, but
[branching.md](branching.md) describes `development` as tested locally only, so decide
that there first.

### The plan in `render.yaml`

`render.yaml` says `plan: free` today, which is what this environment needs. When sprint
2 ticket 01 changes it to a paid plan, a Blueprint made from that file would move the
test backend to the paid plan too, because a sync overwrites dashboard settings that
conflict with the file. From then on, either set **Auto Sync** to **No** on the test
Blueprint and set the instance type back to Free in the dashboard, or create the test
backend by hand (**New → Web Service**) with the settings from `render.yaml`.

## Keep the backend awake (cron-job.org)

Render spins a free web service down after 15 minutes without inbound traffic. A request
every 5 minutes prevents that, and allows two missed pings in a row.

Create a second cron job, next to the `/tick` job:

| Field | Value |
|---|---|
| URL | `<backend>/health` |
| Method | `GET`, no headers, no body |
| Schedule | Every 5 minutes |
| Timeout | The default (30 s) |
| Save responses | Off. The body lists operators' internal IDs and connection states. |
| Notify on failure | On, after 2 or 3 failures in a row |
| Notify when it works again | On |
| Notify when the job is disabled | On. cron-job.org disables a job after more than 25 failures in a row, and listening then stops without any other sign. |

Don't use `/tick` as the ping: it needs the secret and does work on every call.

Then, in the portal's **Publishing settings**, raise each listening operator's
**Catch-up window** from 30 to between 60 and 120 minutes. A gap shorter than the window
loses nothing; a longer one loses the posts older than the window.

## Limits to watch

| Limit | What happens |
|---|---|
| 750 free instance hours per workspace per month | One service awake all month uses 744 hours in a 31-day month. A second free web service in the same workspace uses the same allowance, and when it runs out Render suspends all free web services until the next month. Keep one free web service per workspace. |
| Bandwidth (5 GB a month on a Hobby workspace) | With no payment method, Render suspends free services for the rest of the month when it runs out. |
| Render restarts | Any time. The listener reconnects and catches up within the window. |
| cron-job.org outage or disabled job | The backend sleeps after 15 minutes. Posts older than the catch-up window when it wakes are skipped. |
| Supabase free project | Pauses after a long period without activity. Resume it in the Supabase dashboard. |

## Check that it stays awake

- [ ] Leave the environment alone for an hour, then `curl <backend>/health`: it answers
      at once, not after a minute.
- [ ] In that answer, each connected operator under `listeners` has `"listening": true`.
- [ ] Post in a listened channel: the draft appears in the test master channel.
- [ ] In cron-job.org, the ping job's history shows no run of failures.
- [ ] In Render, **Billing → Monthly Included Usage** shows the hours of one service only.

## Troubleshooting

[deployment-render.md](deployment-render.md), "Troubleshooting", applies. In addition:

| Symptom | Likely cause |
|---|---|
| Listened posts arrive late or not at all | The ping job is disabled or failing, so the backend slept. Enable it again and check its history. |
| The ping job's first run after a deploy or a sleep fails | The backend takes about a minute to start, longer than the 30 s timeout. The next run succeeds. The same applies to a `/tick` that finds the backend asleep. |
| Every service is suspended | The free hours or the bandwidth ran out. They come back at the start of the next month. |
| The production bot stopped getting updates | Its webhook was pointed at this environment. Run step 6 for production again, and use the test bot here. |
