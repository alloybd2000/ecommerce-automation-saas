# Research: keeping the free Render service awake with cron-job.org, in place of a paid plan

Date: 2026-12-06. Status: research note. No code, `render.yaml` or guide has been changed,
the app was not run, and no Render or cron-job.org account or API was touched. Render's and
cron-job.org's public pages were fetched on 2026-12-06; limits, prices and terms change, so
check them again before acting.

## Question

The deployment guide says listening needs a paid plan that never sleeps
(`docs/deployment-render.md:25-35`). The operator asks: can a free cron-job.org job
("cron-jobs.org" in the question) ping the backend often enough to keep the free Render
service awake, so that listening works without paying?

Asked as a decision: does it work, is it allowed, how reliable is listening compared with a
paid plan, and what does it cost or risk?

Claims marked **[docs]** are quoted from the provider's own pages. **[code]** were read in
this repo. **[inferred]** follows from those but was not observed. **[unverified]** could
not be backed by a primary source.

## Short answer

1. **It works technically.** Render spins a free web service down after 15 minutes with no
   *inbound* traffic; any inbound HTTP request resets that. cron-job.org can call a URL as
   often as every minute. A `GET <backend>/health` every 5 minutes keeps the service
   running, and one service running all month uses 744 of the workspace's 750 free
   instance hours in a 31-day month. **[docs] + [inferred]**; nobody has run it on this
   deployment.
2. **It is not expressly forbidden, and not expressly allowed.** Render's free-tier page,
   terms and acceptable use policy say nothing about pinging or keep-alive. The policy does
   have general clauses against misusing the service "to avoid payment" and against
   circumventing "usage restrictions", Render's free page says "Do not use them for
   production applications", and Render may suspend any account "for any reason ... or for
   no reason". cron-job.org's terms allow calling your own site. So the risk is Render's
   discretion, not a written rule.
3. **Listening would be good, not guaranteed.** The catch-up window (30 minutes by default)
   covers every short interruption: a missed ping costs about 5 to 20 minutes of delay and
   no posts. Posts are lost only when the backend is down for longer than the window. With
   a ping that takes one of: cron-job.org out for 45 minutes or more, its job
   auto-disabled and unnoticed, or Render suspending the free service (hours or bandwidth
   used up, or at its discretion). The first two can be made noisy with cron-job.org's
   email notifications; the third stops listening until the next month or until you pay.
4. **Recommendation.** Use the ping as a stopgap for testing sprint 2's listener and for a
   trial period, with the catch-up window raised (60 to 120 minutes) and failure emails
   on. Do not close sprint 2 ticket 01 with it: for operators who depend on auto-publish,
   pay the $7/month for the `0.5c-512mb` plan (legacy name `starter`). The paid plan buys
   three things the ping cannot: no monthly hour ceiling with only 6 hours of headroom, no
   "Render might restart a Free web service at any time", and no dependence on a second
   free service that gives "no guarantees of any form".

## How Render's sleep works, and what a ping changes

Source: <https://render.com/docs/free> (fetched 2026-12-06 as `free.md`). **[docs]**

| Fact | Render's wording |
|---|---|
| When it sleeps | "Render *spins down* a Free web service that goes 15 minutes without receiving any inbound traffic. This includes both HTTP requests and WebSocket messages from existing connections." |
| How it wakes | "A Free web service spins back *up* whenever it next receives an HTTP request or new WebSocket connection. This process takes about one minute." |
| What does not wake it | "While a Free web service is spun down, incoming requests to the path `/robots.txt` automatically receive a standard "disallow all" response ... These requests to do *not* reach your service or trigger a spin-up." |
| Free hours | "Render grants *750 Free instance hours* to each workspace per calendar month" |
| What uses them | "A Free web service consumes these hours as long as it's running (spun-down services don't consume Free instance hours)." |
| When they run out | "If you consume all of your Free instance hours during a given month, Render *suspends* all of your Free web services until the start of the next month." |
| Reset | "At the start of each month, your Free instance hours reset to 750 (remaining hours don't roll over)." |
| Size | `free`: 0.1 CPU, 512 MB RAM (<https://render.com/docs/compute-plans>) |

What follows from that:

- **Outbound connections do not count.** The rule names inbound traffic only. The
  listener's connection to Telegram and the job worker's connection to Supabase are opened
  by the service, so they do not keep it awake. **[inferred]** from the wording; this is
  also what the guide already assumes (`docs/deployment-render.md:12`).
- **An inbound request every N < 15 minutes prevents the idle spin-down.** Render does not
  say this in so many words; it follows from the 15-minute rule. **[inferred]**
- **Telegram's webhook calls are inbound traffic too**, so a busy bot already keeps the
  service awake during the day. The ping matters for quiet hours. **[inferred]**
- **Whether Render's own health checks count as inbound traffic** is not stated. The
  service has `healthCheckPath: /health` (`render.yaml:12`) and the guide expects it to
  sleep anyway (`docs/deployment-render.md:226`). **[unverified]**

### The free-hour arithmetic

| Month length | Hours running 24/7 | Left of 750 |
|---|---|---|
| 31 days | 31 × 24 = 744 | 6 |
| 30 days | 720 | 30 |
| 28 days | 672 | 78 |

- One free web service running all month fits, with 6 hours to spare in a 31-day month.
- The allowance is **per workspace**, shared by every free web service in it. A second
  free web service that runs even 7 hours in a 31-day month (a staging copy, a service
  preview, another project in the same workspace) uses up the allowance, and then *all*
  free web services are suspended until the 1st. **[docs]** for the rule, **[inferred]**
  for the example.
- The portal is a static site (`docs/deployment-render.md:13`). The hours rule names web
  services only, so the portal should not consume instance hours. **[inferred]**
- During a deploy the old and new instance run side by side for a minute or more (see
  below). Whether both count against the 750 hours is not stated. **[unverified]** With 6
  hours of headroom it would take many deploys to matter.
- Render emails "when you're approaching a usage limit, and then again if you exceed that
  limit". **[docs]**

### Other free-tier limits a never-sleeping service meets

All **[docs]**, <https://render.com/docs/free>,
<https://render.com/docs/outbound-bandwidth>, <https://render.com/docs/build-pipeline>.

- **Bandwidth.** A Hobby workspace includes 5 GB of outbound bandwidth a month. "If you
  consume all of your outbound bandwidth during a given month, Render bills you for a
  supplementary amount. If you haven't added a payment method, Render instead suspends all
  of your Free services for the remainder of the month." Outbound bandwidth includes "HTTP
  responses, third-party API calls, and so on", so Telegram and Supabase traffic count.
  The ping itself is negligible: 8,928 small responses a month at a 5-minute interval.
  The system stores no media (ADR-0002), so 5 GB is unlikely to be reached. **[inferred]**
- **Service-initiated traffic.** "Render may suspend a Free web service that initiates an
  uncommonly high volume of traffic over the public internet. ... If your service is
  suspended this way, you can restore it by moving it to any paid compute plan." The
  listener and the Supabase connection are exactly this kind of traffic. Volume is low, but
  the threshold is not published. **[unverified]** what "uncommonly high" means.
- **Build minutes.** Hobby: 500 pipeline minutes a month; when used up without a payment
  method, new builds are disabled and "your services remain active using their existing
  build artifacts".
- **Free Postgres expiry does not apply.** `render.yaml` defines one web service and no
  database (`render.yaml:2-12`); Postgres is on Supabase (`docs/deployment-render.md:14`).
  Supabase's free plan has its own pause after inactivity
  (`docs/deployment-render.md:282`); that was not researched here.

## Is it allowed?

**Render: silent on pinging.** None of these pages mention pinging, keep-alive, uptime
monitors or preventing spin-down: <https://render.com/docs/free>,
<https://render.com/terms> ("Last Modified: July 10, 2026"),
<https://render.com/acceptable-use> ("Last Modified: August 22, 2025"). All fetched
2026-12-06. That is silence, not permission. The wording that could be applied to it:

- Free-tier page: "*Free instances have important limitations, described below. Do not use
  them for production applications.* However, they're perfect for testing out a new
  technology, working on a hobby project, or previewing Render's developer experience."
- Acceptable use policy, "You agree not to use the Service to":
  - "*Abuse Network Resources or Service Capacity*: Impose an unreasonable or
    disproportionately large load on our infrastructure, including intentionally uploading
    excessive amounts of data or otherwise abusing the Service in a manner that degrades
    performance for others, especially for the purpose of evading payment or financial
    obligations."
  - "*Resell or Misuse the Service*: Resell, rent, lease, or otherwise provide the Service
    to third parties, use the Service for cryptocurrency mining or other unauthorized
    commercial purposes, or intentionally misuse the Service to avoid payment or financial
    responsibility."
  - "*Bypass Access or Usage Restrictions*: Attempt to bypass, circumvent, or defeat any
    access or usage restrictions, authentication, or security measures ..."
- Terms: "We may, without prior notice, change the Service; stop providing the Service or
  features of the Service, to you or to Users generally; or create usage limits for the
  Service. We may permanently or temporarily terminate or suspend your access to the
  Service without notice and liability for any reason ... or for no reason."

Reading **[inferred]**: a ping stays inside the limit Render actually publishes (750 hours;
one service 24/7 is 744), which argues that it is use of the allowance and not
circumvention. Against that, the purpose is plainly "to avoid payment", a multi-operator
affiliate system is closer to "production" than "hobby", and Render decides "in its sole
discretion". Only Render can settle it; asking their support is the way to turn silence
into an answer.

**cron-job.org: allowed.** Terms of Service, <https://cron-job.org/en/tos/>, fetched
2026-12-06. **[docs]**

- "§ 3 You may only create cronjobs for websites which you own or for which you have the
  explicit permission of its owner to use it with this service." The backend is the
  operator's own.
- FAQ: "We do not limit the number of cronjobs per account, but we expect fair usage of
  our services. We reserve the right to delete accounts which use our service for abusive
  or excessive purposes." One job every 5 minutes is far below the stated maximum of
  every minute.
- The FAQ itself describes the pattern: "Just create a job which fetches a small file on
  your website and enable the failure email notification".
- "§ 7 The service is not intended for the processing of personal data, sensitive company
  data, or other confidential data. Users are themselves responsible for not transmitting
  security-critical secrets, passwords, or personal data in URLs, headers, payloads, or the
  like." A ping to `/health` needs no secret. The **existing** `/tick` job does send
  `X-Tick-Secret` in a header (`docs/deployment-render.md:212`), which this paragraph
  makes the operator's own risk.

## cron-job.org: limits and reliability

Sources: <https://cron-job.org/en/faq/>, <https://cron-job.org/en/tos/>,
<https://docs.cron-job.org/rest-api.html>, fetched 2026-12-06. **[docs]**

| Fact | cron-job.org's wording |
|---|---|
| Price | "Our service is entirely free of charge." |
| Minimum interval | "Every cronjob can be executed up to 60 times an hour, i.e. every minute." |
| Timeout | "If your URL/script does not finish after 30 seconds, it will timeout and we will close the connection" |
| Response size | "Our system reads up to 64 KB of the output of your URLs/scripts. In case your script sends more data, job execution will be aborted." |
| Punctuality | "there may be slight delays during peak hours, i.e. we cannot give a promise or a guarantee on punctuality." and "In some rare cases, we might delay your job on purpose ... e.g. when your job failed lots of times in the past or took very long to execute." |
| Auto-disable | "In some cases we disable your cronjob automatically, e.g. when it subsequently fails more than 25 times ... You can enable an email notification for this event if you like." |
| Failure emails | "We offer an email notification feature in case of failed cronjobs. ... We can also send you an email as soon as we were able to reach your server again." |
| Guarantee | "§ 4 ... Although we aim to provide a reliable service, we cannot provide guarantees of any form (including uptime and performance gurarantees)" (their spelling) |
| May end | "§ 6 We reserve the right to shut down this service at any time without prior notice. We also reserve the right to delete/lock user accounts without prior notice and without giving reasons" |
| History | "for every cronjob you can view the last 50 executions ... We store response headers and bodies for 2 days." |

Notes:

- **A cold start counts as a failure.** Render's spin-up "takes about one minute";
  cron-job.org gives up after 30 seconds, and its API lists "Failed (timeout)" as a job
  status. So the first ping after any sleep is recorded as failed. **[docs]** for both
  numbers. Whether that timed-out request still triggers the spin-up was not tested;
  Render says the service spins up "whenever it next receives an HTTP request", so it
  should, and the next ping then succeeds. **[inferred]**
- **The timeout may be adjustable.** The REST API has a per-job `requestTimeout` ("Job
  timeout in seconds", default "-1 (i.e. use default timeout)") and shows 300 in an
  example. Whether a free account can set more than 30 seconds was not checked (no
  account was created). **[unverified]**
- Sustaining memberships exist but "A sustaining membership does not result in additional
  entitlements, especially no entitlements with regard to the scope, features and
  availability of the service." Paying cron-job.org does not buy reliability.
- cron-job.org's historical uptime: its status page (<https://status.cron-job.org/>) needs
  JavaScript and could not be read. **[unverified]**

## What an interruption costs: the listener in this repo

All **[code]**.

- The listener runs inside the web process: one supervised task per active listener
  connection, started in the app's lifespan (`backend/app/main.py:77`, `:92-97`;
  `backend/app/listener/runtime.py:78-86`, `:158-161`). When the process stops, the
  lifespan closes it (`backend/app/main.py:101`); nothing listens until a new process
  starts.
- A dropped connection inside a running process is retried with backoff from 1 second,
  doubling to at most 300 seconds (`runtime.py:46`, `:189-232`;
  `backend/app/config.py:119-120`). A client that is connected but deaf is replaced after
  a failed check, made every 60 seconds (`runtime.py:234-258`; `config.py:103-105`).
- **Catch-up runs on every (re)connect**, including after a process start
  (`runtime.py:239-243`, `:260-270`; `backend/app/listener/telethon_mtproto.py:140-162`).
  For each listened channel it reads the messages after `last_seen_message_id`
  (`backend/app/listener/catch_up.py:39-56`) and handles those at most `window` old as if
  heard live (`catch_up.py:75-76`).
- **The window is the operator's `catch_up_minutes`**: default 30, settable from 1 to 1440
  in the portal (`backend/app/publishing_settings.py:29`;
  `backend/app/portal/publishing_settings.py:20`; `docs/user-manual.md:396`).
- **Older posts are skipped for good.** A missed post older than the window is marked seen
  and never retried (`catch_up.py:67-74`); the operator gets one line, "Listener was
  offline about 2 h; skipped 3 posts older than 30 min." (`catch_up.py:84-92`, `:105-110`).
- Two smaller limits: a channel that has never had a post seen is not caught up
  (`catch_up.py:45`), and catch-up reads at most the newest 1,000 messages per channel
  (`telethon_mtproto.py:29`, `:166-174`).

So the damage of an interruption depends only on its length **[inferred]**:

| Backend down for | Effect on listened posts |
|---|---|
| Less than the catch-up window | None lost. Posts made during the gap arrive late, by up to the length of the gap. |
| Longer than the window | Posts older than the window at reconnect are skipped, with a note to the operator. Posts from the last `window` minutes are still picked up. |

Late matters as well as lost: with auto-publish, a deal posted 20 minutes late may have
expired. And a restart never loses forwarded-by-hand posts: Telegram retries the webhook
(ADR-0002, `docs/adr/0002-render-free-tier-hosting.md:7`).

## What still interrupts listening, even with a ping

| Interruption | Applies to | Source | Expected length | Posts lost? |
|---|---|---|---|---|
| Render restarts the instance: "Render might restart a Free web service at any time." | Free only | [docs] free page | Not stated. A restart is "a special form of manual deploy" and "a zero-downtime action" (<https://render.com/docs/deploys>), so probably the start-up time of the app. [unverified] for free instances | No, if under the window |
| Deploys (manual, `docs/deployment-render.md:248`) | Both | [docs] deploys page; ADR-0005 (`docs/adr/0005-listener-connection-forwards-to-the-bot.md:17`) | Start-up time; the listener reconnects and catches up | No |
| Health check restart: "If an instance fails consecutive health checks for 60 seconds, Render automatically restarts the instance." `/health` answers 503 whenever the database is unreachable (`backend/app/health.py:29-39`) | Both | [docs] <https://render.com/docs/health-checks>; [code] | Repeats while Supabase is unreachable | No, unless the outage outlasts the window |
| One ping missed or late | Free + ping | [docs] "no guarantee on punctuality" | At a 5-minute interval, none: it takes a 15-minute gap. At a 10-minute interval, one missed ping gives a 20-minute gap: about 5 minutes asleep plus about 1 minute of start-up | No |
| cron-job.org outage or account locked (ToS § 6) | Free + ping | [docs] | Service sleeps 15 minutes after the last inbound request and stays asleep until any inbound request (a webhook update, a portal visit, the 6-hourly `/tick`) | **Yes**, once asleep longer than the window |
| Ping job auto-disabled after more than 25 consecutive failures | Free + ping | [docs] | 25 failures at 5 minutes is about 2 hours of the backend failing (for example Supabase down, so `/health` is 503). After that nothing pings until someone re-enables the job | **Yes**, on later quiet periods, until noticed |
| Free hours used up (another free web service in the workspace) | Free + ping | [docs] | Suspended "until the start of the next month" | **Yes**, everything stops, the bot included |
| Bandwidth used up with no payment method, or service-initiated traffic suspension | Free | [docs] | "for the remainder of the month", or until moved to a paid plan | **Yes** |
| Render changes or enforces free-tier rules | Free | [docs] terms | Unknown | Unknown |
| Memory limit | Both: `free` and `0.5c-512mb` both have 512 MB | [docs] compute plans | What Render does when a service exceeds its memory was not found on the pages read. [unverified] | - |

One more thing that applies to **both** plans and that this note did not resolve: during a
zero-downtime deploy the old instance keeps running for at least 60 seconds after the new
one is live ("After 60 seconds, Render sends a `SIGTERM` signal to your app's process on
the *original* instance."). In that overlap both processes run a listener on the same
Telegram session, which `runtime.py:4` and `:11-12` say must not happen ("a second one
risks AuthKeyDuplicated ... Only one process may run the listener"). See Open questions.

## Comparison

| | Free plan + cron-job.org ping | Paid: `0.5c-512mb` (legacy `starter`) |
|---|---|---|
| Cost | $0 | "$7/month", "512 MB RAM", "Less than 1 CPU" (<https://render.com/pricing>, fetched 2026-12-06); workspace plan stays Hobby at "$0/mo + compute". "billing is prorated to the second" |
| CPU / RAM | 0.1 CPU / 512 MB | 0.5 CPU / 512 MB |
| Sleeps when idle | Yes, after 15 minutes without inbound traffic; the ping prevents it | No. Spin-down is described only for Free web services ("Most limitations below are specific to web services on the Free compute plan.") |
| Monthly ceiling | 750 instance hours per workspace; 744 used in a 31-day month | None |
| Restarts outside deploys | "at any time" | Health-check failures and platform maintenance, both described as zero-downtime for services without a disk |
| Expected gaps in listening | Short gaps (seconds to about 20 minutes) on each restart or missed ping; covered by catch-up. Long gaps when the ping service fails or Render suspends the service | Short gaps on deploys and restarts; covered by catch-up |
| Ways to lose posts | cron-job.org outage, lock or auto-disable; hours or bandwidth used up; Render's discretion | Backend down longer than the window for its own reasons (a crash loop, Supabase down, a failed deploy) |
| Third parties listening depends on | Render, Supabase, Telegram, cron-job.org | Render, Supabase, Telegram |
| Terms | Not addressed by Render; general "avoid payment" clauses and "Do not use them for production applications" | Ordinary paid use |
| Effort | One cron job, notification settings, a raised catch-up window, guide text. Then ongoing: watch failure emails, keep the workspace to one free web service | One line in `render.yaml` or one click in the dashboard, and a payment method; guide text (ticket 01) |
| Reverses to the other | Any time | Any time |

## If you go ahead: the setup

Described, not done.

**Which URL.** `GET <backend>/health`.

- It is unauthenticated, changes nothing, and needs no secret (`backend/app/health.py:26-58`).
- It is not free of database work: one `SELECT 1` and three reads, inside a 3-second
  timeout (`health.py:30-36`). That is acceptable: Render already calls the same path
  "every few seconds" as the health check (`render.yaml:12`), so one more call per 5
  minutes adds nothing.
- It returns 503 when the database is unreachable (`health.py:37-39`), which cron-job.org
  counts as a failure. That is useful as monitoring and is also the road to the 25-failure
  auto-disable.
- Its body lists each operator's internal ID and connection states (`health.py:40-58`). Do
  not turn on "save responses" for the job (ToS § 7). The body grows with the number of
  operators; it would need hundreds of them to reach the 64 KB limit. **[inferred]**
- Do not use `POST /tick` as the ping: it needs the secret, queues jobs and prunes tables
  on every call (`backend/app/tick.py:18-42`). Do not use `/robots.txt`: Render answers it
  itself without waking the service.
- The repo has no endpoint that is unauthenticated *and* does no database work. FastAPI's
  default `/docs` page is not switched off (`backend/app/main.py:108`) and would do, but
  relying on it is fragile. **[inferred]**, not tested. A dedicated `GET /ping` returning
  `200 OK` would be the clean target if the 503-on-database-trouble behaviour is unwanted.

**Which interval.** Every 5 minutes.

- The limit is 15 minutes. At 5 minutes, two pings in a row can be missed or late with no
  sleep. At 10 minutes one miss means a sleep; at 14 minutes ordinary lateness does.
- 288 requests a day, well under cron-job.org's maximum of every minute.
- Every minute would add nothing against Render's 15-minute rule. If the `/tick` job is
  moved to every minute when scheduled posts arrive (ADR-0002,
  `docs/adr/0002-render-free-tier-hosting.md:9`), that job becomes the keep-awake by
  itself and this one can go.

**cron-job.org settings.**

| Field | Value |
|---|---|
| URL | `<backend>/health` |
| Method | `GET`, no headers, no body |
| Schedule | Every 5 minutes |
| Timeout | The default (30 s). A healthy answer takes well under a second |
| Save responses | Off |
| Notify on failure | On, after 2 or 3 failures in a row, so that one cold start does not send mail |
| Notify when it works again | On |
| Notify when the job is disabled | On. This is the one that matters most |

Keep the existing 6-hourly `/tick` job unchanged.

**On the Render and portal side.**

- Keep exactly one free web service in the workspace, and no service previews of it.
- Add no payment method if a hard stop is preferred to a bill for bandwidth; add one if
  the opposite is preferred. Either way watch **Billing → Monthly Included Usage**.
- Raise each listening operator's **Catch-up window** from 30 to 60-120 minutes
  (`docs/user-manual.md:396`), so that a cron-job.org outage of an hour loses nothing. The
  cost is that older posts are forwarded after a long gap.
- Check `/health` → `listeners[].listening` after the first day (`health.py:65-74`).

**What would change in the repo or the guide.**

- `docs/deployment-render.md`: the "Listening needs a plan that never sleeps" paragraph
  (`:25-35`) would say that a keep-awake ping is a supported stopgap with the limits
  above; step 8 (`:204-218`) would gain the second job; the troubleshooting row at `:280`
  would add "check that the ping job is enabled".
- `docs/adr/0002-render-free-tier-hosting.md` (`:10`) and
  `docs/adr/0005-listener-connection-forwards-to-the-bot.md` (`:17`) both record the
  decision to move to a paid plan. Staying on free with a ping reverses that, so it needs
  a dated note in ADR-0002, not only a guide edit.
- `.scratch/sprint-2/issues/01-always-on-hosting.md`: its acceptance check "`/health`
  answers immediately after an hour of no traffic (the service didn't sleep)" (`:12`)
  would pass with a ping, although the ticket's stated goal is a paid plan (`:3`, `:9`).
  The ticket should say which one it accepts.
- `render.yaml`: no change for the ping. For the paid plan: `plan: starter` still works
  ("Legacy plan names remain valid across all Render tooling. This includes API requests
  and Blueprint files."); the current ID is `0.5c-512mb`.
- Optional code: a `GET /ping` with no database work.

## Where this note differs from what the repo says

- **The guide's cron timeout advice does not hold.** Step 8 says "Timeout: The maximum.
  The first call after a sleep waits for the backend to start."
  (`docs/deployment-render.md:214`). cron-job.org's stated timeout is 30 seconds and
  Render's spin-up "takes about one minute", so a `/tick` that finds the service asleep is
  likely recorded as a timeout, and whether that tick's work runs is uncertain.
  **[inferred]** from the two documented numbers; not observed.
- **Start-up time.** The guide and ADR-0002 say "30–60 s" (`docs/deployment-render.md:118`,
  `:227`; `docs/adr/0002-render-free-tier-hosting.md:7`). Render now says "about one
  minute".
- **"Everything in this guide works on the free plan except listening"**
  (`docs/deployment-render.md:27`) is true only while the service may sleep. With an
  inbound request at least every 15 minutes it does not sleep, and listening works on the
  free plan within the limits above. ADR-0002's original design, a cron calling `/tick`
  every minute (`docs/adr/0002-render-free-tier-hosting.md:3`), would have kept the
  service awake as a side effect; the sprint 1 change to every 6 hours (`:9`) is what
  lets it sleep.
- **The `/tick` secret and cron-job.org's terms.** The guide has the secret sent as a
  header from cron-job.org (`docs/deployment-render.md:212`); ToS § 7 says the service "is
  not intended for" confidential data and that secrets in headers are the user's
  responsibility. The user manual already says to "Treat the job like the settings file"
  (`docs/user-manual.md:124`).
- **Ticket 01's plan name.** `plan: starter` (`.scratch/sprint-2/issues/01-always-on-hosting.md:9`)
  is a legacy name since Render's August 2026 renaming; it still works.
- **Earlier research notes.** `docs/research/listener-channels-loading.md:193-195` says "On
  Render the host does not sleep". That is about the host machine's clock, not the free
  plan's spin-down, and does not conflict with this note. Its line 189 says `/health`
  reads only the database; `/health` now also reports whether each listener is connected
  (`backend/app/health.py:46`, `:69-71`). No other note in `docs/research/` covers hosting.

## Open questions

1. **Does Render treat a keep-alive ping as acceptable on the free plan?** Not written
   anywhere that was read. Only Render support can answer.
2. **How long is a free instance's restart, and how often does it happen?** "At any time"
   is all Render says. A week of running with the ping, reading the listener's "connected
   to Telegram" log lines (`runtime.py:204`), would measure it.
3. **Does a request that cron-job.org abandons after 30 seconds still wake the service?**
   Expected, not tested.
4. **Do both instances count against the 750 hours during a deploy, and do Render's own
   health checks count as inbound traffic?** Not stated.
5. **Two listeners on one session during a zero-downtime deploy.** Applies to the paid
   plan as much as to free, on every deploy. Whether Telegram ends the session
   (AuthKeyDuplicated) in that overlap, which would expire the operator's listener
   connection, should be checked before either option is relied on.
6. **Supabase's free-plan pause** and its interaction with a 503 from `/health` and
   Render's 60-second health-check restart were not researched.
7. **cron-job.org's actual uptime** could not be read from its status page.
