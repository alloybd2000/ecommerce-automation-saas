# Research: listening, converting and publishing were all slow during a campaign burst

Date: 2026-12-08. Status: research note. No application code has been changed, nothing was
committed, and no service was started, stopped or restarted. **Production was not
observed**: no production log, metric, database or dashboard was read, and no credential
was used. What happened at 12 PM is therefore inferred from the code; the section
[What was not verified](#what-was-not-verified-and-how-to-verify-it) lists the checks that
would confirm or refute each inference.

Labels used below:

- **[code]**: read in this repository, cited as `path:line`.
- **[library]**: read in the source of a pinned dependency (the copy in `backend/.venv`,
  or the project's official repository).
- **[docs]**: read on the provider's own page on 2026-12-08; the URL is given.
- **[inferred]**: follows from the above but was not observed.
- **[estimate]**: a number computed from stated assumptions, not measured.
- **[unverified]**: could not be confirmed from a primary source.
- **[reported]**: supplied by the team from the production dashboards after the research.

## Update: production facts supplied after the research

Added 2026-12-08, after the rest of this note was written. Where this section disagrees
with a later section, this section is the newer one.

**Deployment facts [reported].**

- The Render backend runs in **Oregon** on an instance with **0.1 CPU and 512 MB RAM**.
- The Supabase project is in **ap-northeast-1 (Tokyo)**, not Singapore as the deployment
  guide suggests. Pool size is 15 and max client connections is 200.
- One operator may have as many as **500 source channels** running at once.

**What this changes.**

- The region gap is real, not hypothetical. Every database round trip crosses the Pacific
  between Oregon and Tokyo. The round-trip time is still unmeasured; it is likely nearer
  100 ms than the 180 ms assumed below for Singapore **[estimate]**. At about 130
  sequential round trips per post, that is roughly 13 seconds of network waiting per post,
  so the single worker clears about 3 to 4 posts per minute at best **[estimate]**.
- Render has no Tokyo region (its regions are listed in the limits table), so co-locating
  means moving one side: a new Render service in Singapore plus a Supabase project in
  ap-southeast-1 (Singapore). Neither provider lets a region be changed in place.
- 0.1 CPU is a second ceiling on the backend. The web server, the job worker and the
  listener share it. The team reports that Render shows no metrics graph on their plan,
  which means the service is on Render's free instance, not the $7 plan the deployment
  guide calls for. Whether the CPU saturated during the burst therefore cannot be checked
  after the fact.
- Each operator publishes to 20 to 50 destination channels **[reported]**. If a post goes
  to every destination, one post becomes 20 to 50 sends through the single worker, which
  makes publishing the largest share of the backlog **[inferred]**.
- 500 source channels turns a burst into thousands of posts. At 3 to 4 posts per minute,
  1,000 posts is a backlog of four to five hours **[estimate]**. Two ceilings remain even
  with unlimited workers: the Daraz pacing (about 40 uncached links per minute per
  operator) and the publishing cap (20 messages per minute per destination channel). At
  that scale the pipeline also needs to decide what to skip or publish first, not only to
  run faster.

**Supabase evidence [reported].** A Postgres log export covering 16:03 to 19:02 UTC on
2026-12-07 and a database dashboard screenshot covering 22:24 to 01:24 local time were
supplied. If local time is Bangladesh time (UTC+6), they cover the same three hours.

- Database CPU was 95 to 100 percent idle for the whole window.
- The log holds only routine timed checkpoints: no errors, no connection refusals, no
  cancelled queries. The busiest checkpoint wrote 184 buffers (about 1.4 MB) in five
  minutes.
- Checkpoint writes and network traffic rise from about 18:03 to 18:34 UTC, which is
  00:03 to 00:34 Bangladesh time. The team confirmed the campaign started at midnight
  (12 AM), not noon as first reported, so this window covers the burst and shows the
  database almost idle during it.
- One warning sign unrelated to speed: about 300 MB of swap is in use and "Memory
  commitment" shows a warning at 1.12 GB. The free plan's 0.5 GB of RAM is tight. IO wait
  is near zero, so this was not slowing queries in this window.

**Effect on the verdict.** The Supabase free plan is still not the bottleneck, now with
dashboard evidence for this window rather than inference alone. The $25 is better spent
on the backend (a co-located, larger Render instance) than on Supabase Pro.

## Question

At 12 PM a Daraz campaign made every source channel post at once. Operators reported that
(1) listening to the source channels, (2) converting posts and (3) publishing to the
destination channels were all very slow. What is the cause of each, is the bottleneck the
Supabase free plan or the cron job or something else, and what should be done, including
whether a $25/month plan helps?

## Summary

**A. Root cause.** The three slowdowns are one slowdown seen from three places. Every
step after a post reaches the bot (the "Converting…" message, link conversion, the draft
in the master channel, publishing to each destination channel, even the answer to a
button press) is a job in one queue, and that queue is worked by **one worker that runs
one job at a time** (`backend/app/jobs.py:250-258`; Procrastinate's default concurrency is
1). Each job is slow for reasons that add up: a deliberate 1 to 2 second pause before
every Daraz link-generator call, several Telegram calls, and about 50 to 70 database
round trips made one after another. A burst arrives faster than one job at a time can
drain it, so a backlog forms and everything waits in it. "Listening is slow" is the same
backlog: the first sign an operator sees of a picked-up post is the "Converting…"
message, and that message is sent by the queued job, not when the post is heard. This
much is proven by the code. How long each job really took was not measured.

Three things probably made it worse, in this order of likelihood. All three are
**[inferred]**:

1. **The backend and the database are probably on different continents.** `render.yaml`
   names no region, and Render's default is Oregon (US); the deployment guide tells you to
   create the Supabase project in Singapore. If production was set up as documented, each
   of the roughly 150 database round trips per post crosses the Pacific.
2. **Telegram's per-chat limit on the master channel.** Each draft causes three sends to
   the one master channel, and those sends bypass the code's rate limiter. Past roughly
   one message per second Telegram answers 429 and makes the bot wait.
3. **The database connection budget.** The process can open up to 20 connections, and the
   Supabase session pooler allows 15 by default.

**B. Supabase free plan or cron?**

- **Cron: no.** The cron job (cron-job.org calling `POST /tick` every 6 hours) does only
  housekeeping. No post is received, converted or published by it
  (`backend/app/tick.py:27-41`). Proven by the code.
- **Supabase free plan: no, not the plan.** The workload is a few dozen single-row
  queries per second at most, which is far below what the free database computer can do,
  and the limits that could bite here (15 pooled connections, 60 direct connections) are
  **identical on the $25 Pro plan's included computer**. Two Supabase *settings* may
  matter (region and pool size), and both are free to change.
- **Something else: yes.** Sequential processing in the application (one worker), made
  worse by self-imposed pacing, by where the services are hosted, and by Telegram's rate
  limits.

**C. What to do.** The three fixes with the most effect cost nothing per month:

1. Let the worker run several jobs at once, with conversion and publishing in separate
   queues.
2. Measure the backend-to-database latency and, if the two are in different regions, put
   them in the same one.
3. Put master-channel sends behind the rate limiter, stop a 429 from using up a job's
   retries, and make the connection pools fit the pooler's limit.

**The $25 plan.** Supabase Pro would not fix any of the three slowdowns. It buys no
pausing after a week idle, daily backups, 8 GB of disk instead of 500 MB, and 7 days of
logs. Those are reasons to buy it for a production system, but they are not this problem.
If $25 is to be spent on speed, the same $25 buys Render's 1 CPU / 2 GB instance, which
helps only if Render's CPU graph shows the backend at its limit during the burst. Do the
free fixes and look at the metrics first.

## The pipeline as it actually works

Terms: an **operator** is a person using the system. A **source channel** is somebody
else's Telegram channel with deals in it. The **listener** is the operator's own Telegram
account, driven by the backend, that reads source channels. A **draft** is a post after
link conversion. The **master channel** is the operator's private channel where drafts
are shown. A **destination channel** is where the bot publishes for readers. (See
`CONTEXT.md`.)

Everything runs in **one process** on one Render web service: the web server, the
listener and the job worker share one Python event loop (`render.yaml:11`,
`backend/app/main.py:74-94`). **[code]**

```
source channel
   │  Telegram pushes the post to the listener account (MTProto, Telethon)
   ▼
1. Listener: filter, record a "pickup", forward the post to the bot      (in-process, concurrent)
   │  Telegram delivers the forward to the bot's webhook
   ▼
2. Webhook: record a draft, enqueue a `send_preview` job                 (HTTP handler, concurrent)
   ▼
3. Job `send_preview`: "Converting…", expand and convert links,          ┐
   post the draft in the master channel (or start auto-publishing)       │ ONE worker,
   ▼                                                                     │ ONE job at a time,
4. Job `publish`: for each destination channel, check the bot's rights   │ first in, first out
   and send; then report the result                                      ┘
```

Nothing in this path is triggered by cron. The webhook enqueues the job directly
(`backend/app/telegram/webhook.py:124-125`), and the worker is woken by Postgres
`LISTEN/NOTIFY`, with a 5-second poll as a fallback (`backend/app/jobs.py:254-256`,
`backend/app/config.py:25-26`, `render.yaml:34-35`). **[code]**

### Stage by stage

| | 1. Listener | 2. Webhook | 3. Convert (`send_preview`) | 4. Publish (`publish`) |
|---|---|---|---|---|
| Trigger | Telegram pushes each new message to the Telethon client (`listener/telethon_mtproto.py:140-164`) | Telegram calls `POST /telegram/webhook` once per message (`telegram/webhook.py:27`) | A queued job per draft (`webhook.py:125`, `albums.py:91`) | A queued job per draft (`review.py:345`, `review.py:441`) |
| Concurrency | One task per post, unbounded (Telethon's default `sequential_updates=False` **[library]**) | Up to 40 simultaneous calls: `set_webhook` does not set `max_connections` (`telegram/client.py:187-196`) and Telegram's default is 40 **[docs]** | **1** | **1**, shared with stage 3 |
| Network calls per post | 1 MTProto forward, 15 s timeout (`telethon_mtproto.py:196-203`, `config.py:102`) | none | 1 Bot API send ("Converting…", `review.py:153`); 1 or more HTTP GETs per short link, 10 s limit (`links/expander.py:81-94`); 1 Daraz POST per uncached product, 10 s timeout (`links/daraz.py:99-108`); then 2 sends and 1 delete in the master channel (`review.py:253`, `:272`, `:280`) | Auto mode: 2 sends in the master channel (`publishing.py:204`, `:212`). Per destination channel: 1 `getChatMember` and 1 send (`publishing.py:312`, `:328`). Then 1 edit as a further job (`publishing.py:377`, `:408`) |
| Database transactions per post (approximate, counted from the code) | 4 (`listener/pickups.py:97-121`, `:286-292`, `:163-170`, `:132-142`) | 1, with about 10 statements, plus 1 or 2 job inserts | about 10 (`review.py:138`, `links/drafts.py:35`, `:43`, `links/conversion.py:98`, `:143`, `:167`, `:236`, `:248`, `review.py:182`) | about 4, plus 3 per destination channel (`publishing.py:190`, `:246`, `:263`, `:424`, `:449`, `:354`) |
| Explicit waits | Sleeps for Telegram's FLOOD_WAIT, up to 300 s, 3 attempts (`pickups.py:285-308`, `config.py:109`) | none | **1 to 2 s (random) between Daraz generator calls per operator** (`links/conversion.py:54-75`, `config.py:70-71`) | 1 s between messages per channel and 20 per 60 s per channel, an album counting once per item (`telegram/rate_limit.py:51-73`, `config.py:48-50`); waits up to 3 s are slept **inside the job** (`publishing.py:129-135`) |
| Retries | A forward that Telegram keeps delaying is dropped and marked seen (`pickups.py:160-162`, `:121`) | Telegram redelivers; duplicates are recognised (`drafts.py:37-51`) | 3 retries, backoff 2 s doubling, or Telegram's `retry_after` (`jobs.py:22`, `:35-48`). Then the job fails for good | The same, and `/tick` or a restart re-queues a draft left publishing (`publishing.py:94-105`) |

Two library defaults matter and are not overridden anywhere in `backend/app`:

- Procrastinate worker concurrency: `WORKER_CONCURRENCY = 1`
  (`procrastinate/worker.py:28`, version 3.12.0); its documentation says "By default,
  each worker only takes one job at a time." `Jobs._run_worker` passes no `concurrency`
  (`backend/app/jobs.py:250-258`). Jobs are taken `ORDER BY jobs.priority DESC, jobs.id
  ASC` (`procrastinate/sql/schema.sql:277`), and no job sets a priority, so the queue is
  first in, first out. **[code] [library] [docs]**
- SQLAlchemy's pool: 5 connections plus 10 overflow, 30 s wait
  (`sqlalchemy/pool/impl.py:75-77`), with `pool_pre_ping=True`, which adds one round trip
  each time a connection is taken (`backend/app/db.py:14-18`). **[code] [library]**

### Throughput ceilings

Hard ceilings, which follow from the code and need no measurement:

| Stage | Ceiling | Why |
|---|---|---|
| Convert | **At most about 40 uncached Daraz links per minute per operator**, whatever else is changed | The pacer waits 1 to 2 s (1.5 s on average) between generator calls (`links/conversion.py:67-71`). A product converted in the last 7 days is served from the cache and skips it (`config.py:74`, `conversion.py:192-194`) |
| Convert + publish together | **One job at a time** | Worker concurrency 1. While a `publish` job sleeps up to 3 s for a channel's turn, no conversion runs, and the reverse |
| Publish | **20 messages per minute per destination channel**; an album of 4 photos uses 4 of the 20, so 5 such albums per minute | `config.py:48-50`, `rate_limit.py:68-73` |
| Auto-publish | **200 drafts per rolling hour per operator** by default; above it drafts wait for a manual press | `publishing_settings.py:22`, `review.py:317-327` |
| Listener, webhook | No ceiling in the code | The limits are Telegram's (below) and the database pool |

Estimated time for the single worker to take one post from the queue to published, for a
post with one uncached Daraz short link, auto-publish, and 3 destination channels.
**[estimate]** The database round trips were counted by reading the code (about 55 to 60
in `send_preview`, about 70 in `publish`, including the pre-ping, `BEGIN` and `COMMIT` of
each transaction); the latencies are assumptions, not measurements.

| Component | Same region (about 2 ms per round trip) | Oregon to Singapore (assumed 180 ms per round trip) |
|---|---|---|
| Daraz pacing gap | 1.5 s | 1.5 s |
| Short-link expansion + Daraz call (assumed 0.5 s each) | 1 s | 1 s |
| Telegram calls: 1 + 2 + (2 × 3) + 1, assumed 0.3 s each | 3 s | 3 s |
| Inline waits for a channel's turn | 0 to 3 s | 0 to 3 s |
| Database round trips, about 130 | 0.3 s | 23 s |
| **Total per post** | **about 6 to 9 s** | **about 29 to 32 s** |
| **Posts per minute** | **about 7 to 10** | **about 2** |

Against a burst: 150 posts arriving within 10 minutes is 15 a minute. At 7 to 10 a
minute the last post is published about 15 to 20 minutes after it was posted. At 2 a
minute it is published more than an hour later, and the auto-publish limit of 200 an
hour is never reached because the worker cannot get near it. **[estimate]**

## Findings per slowdown

### 1. Listening was slow

**Cause A: what looks like slow listening is the conversion backlog. Confidence: high
for the mechanism [code], not measured for 12 PM.**

- The listener itself only forwards the post to the bot (`listener/pickups.py:120`). It
  does not write a draft or post anything the operator can see.
- The first visible sign is "Converting…" in the master channel. It is sent inside the
  `send_preview` job (`review.py:110`, `:153`), which waits its turn behind every job
  queued before it. With a backlog of N jobs, a post that was heard at once shows up N
  jobs later.

**Cause B: Telegram throttles the listener account, and the code then waits or drops the
post. Confidence: medium [code] + [inferred]; needs logs.**

- Every matching post is forwarded from one user account into one chat (the account's
  chat with the bot), with no pacing in the code, and all posts heard at once are
  forwarded at once (Telethon runs handlers concurrently **[library]**).
- Telegram answers a user account that calls a method too often with `420 FLOOD_WAIT_X`,
  "A wait of X seconds is required" **[docs]**. Telegram publishes no numbers for it
  **[docs]**, so whether a campaign burst triggers it is **[unverified]**.
- On FLOOD_WAIT the listener sleeps for the time asked and tries again, at most 3 times;
  a wait over 300 s, or a third refusal, drops the post (`pickups.py:285-308`,
  `config.py:109`). A dropped post is still marked as seen (`pickups.py:160-162`,
  `:121`), so catch-up will not find it later. **Under a burst this path loses posts, not
  only delays them. [code]**

**Cause C: the listener competes for the event loop and for database connections.
Confidence: low to medium [inferred].**

- Each heard post takes 4 database transactions (`pickups.py:97-142`, `:163-170`,
  `:286-292`). With N posts at once, N handlers each want a connection from a pool of at
  most 15 shared with the webhook and the worker (`db.py:14-18`). A handler that waits
  30 s for a connection fails; the failure is logged as "listened post not handled"
  (`listener/runtime.py:286-289`) and the post is not forwarded.
- The listener is checked every 60 s with a request that must be answered in 15 s
  (`runtime.py:246-252`, `config.py:102-105`). If the single event loop or Telegram is
  slow enough for that to time out, the client is torn down and reconnected, which
  re-reads all chats (`telethon_mtproto.py:97`) and runs catch-up one post at a time
  (`listener/catch_up.py:53-83`). That would add minutes exactly when the system is
  busiest. Look for "listener lost Telegram" in the logs.

### 2. Converting was slow

**Cause A: one job at a time. Confidence: high [code] [library].** See
`backend/app/jobs.py:250-258` and `procrastinate/worker.py:28`. Conversions for different
drafts never overlap, and they also wait for every `publish`, `flush_album`,
`edit_message`, `answer_button` and `delete_listener_forward` job ahead of them, because
all jobs share the one default queue (`jobs.py:104-233`).

**Cause B: the Daraz pacing gap. Confidence: high [code].** Each call to the Daraz link
generator waits 1 to 2 s after the previous one for the same operator
(`links/conversion.py:54-75`, used at `:205`). It was a requirement: "conversions spaced
by a random 1–2 seconds, so that Daraz traffic looks like a person and not a flood"
(`.scratch/sprint-1/spec.md:68`). A post with 4 new products therefore spends about 6 s
on pacing alone, and holds the only worker while it sleeps. Links inside one draft are
also converted one after another (`conversion.py:190-195`). The link generator is the
affiliate dashboard's own web endpoint (`links/daraz.py:28-31`), not a public API, so
Daraz publishes no rate limit or latency for it. **[unverified]**

**Cause C: many sequential database round trips, probably across regions. Confidence:
medium [code] + [docs] + [inferred]; the regions were not checked.**

- A `send_preview` job makes about 55 to 60 round trips to the database, one after
  another: about 10 short transactions, each with a pre-ping, a `BEGIN` and a `COMMIT`
  around its statements (`db.py:16`; the sessions are listed in the stage table).
- `render.yaml` has no `region` key (`render.yaml:2-37`). Render's Blueprint reference
  says of `region`: "If omitted for other service types, the default value is `oregon`"
  and "You can't modify this value after creation." **[docs]**
- The deployment guide says to create the Supabase project in "the region closest to
  your operators (for Bangladesh, Singapore)" (`docs/deployment-render.md:61-62`).
- If both were followed, every round trip goes from the US west coast to Singapore and
  back. The round-trip time between them was not measured; with an assumed 180 ms, the
  database part of one conversion is about 10 s. **[estimate]**

**Cause D: Telegram refuses master-channel sends with 429. Confidence: medium [code] +
[docs]; needs logs.**

- In Manual mode each draft sends three messages to the master channel ("Converting…",
  the post, the review summary) and deletes one. In auto mode it is also three
  ("Converting…", the post, "Publishing…"). None goes through the rate limiter, which is
  used only for destination channels (`publishing.py:292`, `:327`; compare `review.py:153`,
  `:253`, `:272` and `publishing.py:204`, `:212`).
- Telegram: "In a single chat, avoid sending more than one message per second. We may
  allow short bursts that go over this limit, but eventually you'll begin receiving 429
  errors." **[docs]** Ten drafts a minute is already 30 sends a minute to one chat.
- On a 429 the job stops and is retried after Telegram's `retry_after` (`jobs.py:43-45`),
  at most 3 times (`jobs.py:22`, `:41`). While Telegram is refusing that chat, the next
  jobs in the queue hit the same refusal and use up their attempts too. A `send_preview`
  job that fails a fourth time is never run again: only drafts in the publishing state
  are resumed (`publishing.py:94-105`). The draft stays as a lone "Converting…".
  **[code]** So this path can also lose drafts.

### 3. Publishing was slow

**Cause A: publishing waits in the same queue as conversion. Confidence: high [code].**
A draft's `publish` job is queued when its conversion ends (`review.py:345`) or when the
operator presses Publish now (`review.py:441`), and it goes to the back of the queue,
behind every `send_preview` job that arrived meanwhile. During a burst that is the whole
backlog. In Manual mode the answer to the button press is itself a job
(`review.py:415`), so the button appears to do nothing until the queue reaches it.

**Cause B: the per-channel limit of 20 messages a minute. Confidence: high that the code
enforces it [code]; this is a ceiling by design, not a fault.** A destination channel
gets at most one message a second and 20 a minute, an album counting once per item
(`config.py:48-50`). A hundred single-photo posts need at least 5 minutes per channel; a
hundred 4-photo albums need 20. Telegram's page states the 20-a-minute figure for a
*group*; whether it applies to a channel in the same form is **[unverified]**, and the
1-per-second guidance applies to any single chat **[docs]**.

**Cause C: each delivery makes two Bot API calls and three database transactions, in
sequence. Confidence: high [code].** Before every send the job asks Telegram whether the
bot is still an admin (`publishing.py:312`), then sends (`:328`), with a transaction to
claim the delivery, one to record the channel's status and one to record the result
(`:263-302`, `:423-428`, `:438-451`). The destination channels of one draft are served
one after another (`publishing.py:128-136`). With the regions apart this is about 14
round trips, or about 2.5 s, per channel per post. **[estimate]**

**Cause D: drafts that did not auto-publish at all. Confidence: medium [code] +
[inferred].** During a campaign, different source channels post the same products. A
listened post with the same products as one from the last 24 hours is a Duplicate and
waits for a manual decision (`links/drafts.py:55`, `review.py:308`; ADR-0008). Above 200
auto-published drafts in an hour the rest also fall back to Manual
(`publishing_settings.py:22`). To an operator both look like "it is not publishing".

## Is it Supabase, is it cron, or something else?

### Cron: not the bottleneck **[code] [docs]**

- The cron provider is cron-job.org, calling `POST /tick` every 6 hours
  (`docs/deployment-render.md:215-224`, `backend/.env.example:12`,
  `docs/adr/0002-render-free-tier-hosting.md:9`).
- A tick resumes interrupted publishing, queues due merchant session checks, sends
  pending expiry alerts, rechecks held drafts and prunes four tables
  (`backend/app/tick.py:27-41`). It moves no post through the pipeline.
- One side effect is real but small: a `publish` job that gave up after its retries is
  only re-queued by the next tick or a restart (`publishing.py:94-105`), so up to 6 hours
  later.
- cron-job.org's limits (every minute at most, 30 s timeout, free) are not in play.
  **[docs]**

### Supabase free plan: not the bottleneck as a plan **[docs] + [inferred]**

- The free plan's database computer ("Nano") has a shared CPU and up to 0.5 GB of
  memory, 60 direct connections, 200 pooler clients and a default pool size of 15. The
  Pro plan's included computer ("Micro") has a shared CPU and 1 GB, and **the same 60,
  200 and 15**. **[docs]**
- The pipeline makes roughly 150 to 170 database round trips per post across all four
  stages, about half of them statements and the rest pings, `BEGIN`s and `COMMIT`s. The
  statements are nearly all single-row lookups or updates by primary key or a unique
  index (`backend/app/models.py`). At 10 posts a minute that is under 30 a second. Nothing in the code is a heavy
  query. That this is far within Nano's capacity is **[inferred]**, not measured; the
  database CPU graph for 12 PM settles it.
- Supabase is not used for anything else: no Edge Functions, no `pg_cron`, no `pg_net`,
  no Realtime, no Storage, no Auth (`README.md`, `backend/pyproject.toml:6-17`). Their
  limits do not apply.
- Free projects are "paused after one week idle" **[docs]**. A project that was taking
  traffic at noon was not paused.

Two Supabase **settings** may contribute, and neither changes with the plan:

1. **Region.** See Converting, cause C.
2. **Session pooler pool size.** The backend connects through the session pooler
   (`render.yaml:17`, `docs/deployment-render.md:63`). Supabase: "When working in session
   mode (port 5432): The max amount of clients is restricted to the 'Pool Size' value",
   and the error is "Max client connections reached". **[docs]** The process can hold up
   to 15 SQLAlchemy connections (`db.py:14-18`), 4 in Procrastinate's pool
   (`jobs.py:63-68`; `psycopg_pool` default `min_size=4`) and 1 more for `LISTEN`
   (`procrastinate/psycopg_connector.py:354`): 20 against a default of 15. Five are held
   all the time, so the eleventh simultaneous application connection is one too many.
   A burst (unbounded listener handlers plus up to 40 webhook calls) is when that
   happens. Whether the pooler makes the extra client wait or refuses it at once is not
   clear from Supabase's pages **[unverified]**; either way the request is delayed or
   fails. Whether production still has the default 15 was not checked.

### Something else: yes

In order of confidence: one-at-a-time job processing **[code]**; the 1 to 2 s Daraz
pacing **[code]**; sequential database round trips, probably across regions
**[inferred]**; Telegram's per-chat limit hit in the master channel **[inferred]**; the
20-a-minute cap per destination channel **[code]**; Telegram throttling the listener
account **[unverified]**; CPU on a 0.5 CPU instance shared by the web server, the
listener's encryption and the worker **[unverified]**.

Hosting notes:

- `render.yaml:6` still says `plan: free` (0.1 CPU, 512 MB). The production guide says
  the instance type is changed by hand to `0.5c-512mb` (0.5 CPU, 512 MB, $7)
  (`docs/deployment-production.md:18`). Which one production runs was not checked. On
  0.1 CPU everything above would be several times worse.
- A paid Render web service does not sleep, so there are no cold starts
  (`docs/research/keep-awake-with-cron-job-org.md`, "Comparison").

## External limits

| Limit | Value | Source |
|---|---|---|
| Telegram bot, one chat | "avoid sending more than one message per second. We may allow short bursts that go over this limit, but eventually you'll begin receiving 429 errors." | <https://core.telegram.org/bots/faq#my-bot-is-hitting-limits-how-do-i-avoid-this> |
| Telegram bot, a group | "bots are not be able to send more than 20 messages per minute" (their wording; channels are not named) | same |
| Telegram bot, overall | "not able to broadcast more than about 30 messages per second, unless they enable paid broadcasts" | same |
| Telegram paid broadcasts | Up to 1000 messages per second at 0.1 Stars per message over the free 30; needs "at least 100,000 Stars on its balance and at least 100,000 monthly active users" | <https://core.telegram.org/bots/faq#how-can-i-message-all-of-my-bot-39s-subscribers-at-once> |
| Telegram 429 | `retry_after`: "In case of exceeding flood control, the number of seconds left to wait before the request can be repeated" | <https://core.telegram.org/bots/api#responseparameters> |
| Telegram webhook connections | `max_connections`: "1-100. Defaults to 40. Use lower values to limit the load on your bot's server, and higher values to increase your bot's throughput." | <https://core.telegram.org/bots/api#setwebhook> |
| Telegram webhook retries | "we will repeat the request and give up after a reasonable number of attempts" (no number, and no timeout, is published) | same |
| Telegram webhook versus polling | `getUpdates` "will not work if an outgoing webhook is set up" | <https://core.telegram.org/bots/api#getupdates> |
| Telegram album | `sendMediaGroup` sends "a group of photos, live photos, videos, documents or audios as an album"; each item is a message | <https://core.telegram.org/bots/api#sendmediagroup> |
| Telegram user account (MTProto) | `420 FLOOD`: "The maximum allowed number of attempts to invoke the given method with the given input parameters has been exceeded." `FLOOD_WAIT_X`: "A wait of X seconds is required". No numeric limits are published | <https://core.telegram.org/api/errors> |
| Supabase Nano (Free) | $0, shared CPU, up to 0.5 GB, 60 direct connections, 200 pooler clients, default pool size 15 | <https://supabase.com/docs/guides/platform/compute-and-disk> |
| Supabase Micro (included with Pro) | about $10/month, shared CPU, 1 GB, 60 direct connections, 200 pooler clients, default pool size 15 | same |
| Supabase Small | about $15/month, shared CPU, 2 GB, 90 / 400 / 15 | same |
| Supabase paid sizes | "You cannot launch Nano instances on paid plans, only Micro and above." | same |
| Supabase session mode | "The max amount of clients is restricted to the 'Pool Size' value"; error "Max client connections reached" | <https://supabase.com/docs/guides/database/prisma/prisma-troubleshooting> |
| Supabase pool size setting | Set in the dashboard under Database Settings, "Connection pooling"; it "applies per database user (role)"; "you can commit 80% to the pool" when the REST API is not used heavily | <https://supabase.com/docs/guides/database/connection-management> |
| Supabase Free plan | $0; 500 MB database; 5 GB egress; paused after one week idle; 2 active projects; no backups; 1 day of logs | <https://supabase.com/pricing> |
| Supabase Pro plan | "from $25/month"; includes $10/month of compute credits, which cover one Micro; 8 GB disk per project; 250 GB egress; not paused; daily backups kept 7 days; 7 days of logs; email support | same |
| Render `free` | 0.1 CPU, 512 MB, $0 | <https://render.com/docs/compute-plans>, <https://render.com/pricing> |
| Render `0.5c-512mb` (was `starter`) | 0.5 CPU, 512 MB, $7/month | same |
| Render `1c-2g` (was `standard`) | 1 CPU, 2 GB, $25/month | same |
| Render region | Default `oregon` when omitted; "You can't modify this value after creation."; choices are oregon, ohio, virginia, frankfurt, singapore | <https://render.com/docs/blueprint-spec> |
| Render instances | `numInstances` defaults to 1 | same |
| cron-job.org | Every minute at most; 30 s timeout; "we cannot give a promise or a guarantee on punctuality"; free | <https://cron-job.org/en/faq/> |
| Procrastinate | "By default, each worker only takes one job at a time."; set with `concurrency=` | <https://procrastinate.readthedocs.io/en/stable/howto/production/concurrency.html> |
| Telethon | `sequential_updates=False` by default: each update's handlers run as their own task. `flood_sleep_threshold` default 60; the code sets 0 (`telethon_mtproto.py:71`) | <https://github.com/LonamiWebs/Telethon/blob/v1/telethon/client/telegrambaseclient.py>, <https://github.com/LonamiWebs/Telethon/blob/v1/telethon/client/updates.py> |
| Daraz link generator | No public limit or latency: it is the affiliate dashboard's internal endpoint | none found **[unverified]** |

## Recommended fixes, ranked by effect against effort

None of these was tried. The expected effects are **[inferred]**.

| # | Fix | Expected effect | Effort | Monthly cost |
|---|---|---|---|---|
| 1 | **Run several jobs at once.** Pass `concurrency` to `run_worker_async` (`jobs.py:251`), and put `send_preview` and `publish` in separate queues, or give `publish` and `answer_button` a higher priority, so that publishing never waits behind conversion. Before raising it: make claiming a channel's turn and taking it one step (`publishing.py:258-262` relies on "The job's sends run one at a time"), and size the database pools (fix 4) | Removes the main bottleneck. Conversion then runs up to the Daraz pacing ceiling (about 40 new links a minute per operator), publishing up to 20 messages a minute per channel, and a button press is answered at once | Small to medium: a few lines, plus tests for concurrent publishing | $0 |
| 2 | **Measure backend-to-database latency; put both in one region if it is high.** Either a new Supabase project in the backend's region, or a new Render service in the database's region (Render's region cannot be changed, so it means a new service, a new URL and `set-webhook` again). Add `region:` to `render.yaml`. Cheaper first steps: replace `pool_pre_ping` with `pool_recycle`, and merge the short transactions in `conversion.py` and `publishing.py` | If the regions are apart, about 20 s less per post **[estimate]**; nothing if they are already together | Measuring: minutes. Moving: half a day, with a short outage | $0 |
| 3 | **Send to the master channel through the rate limiter, and send less.** Use `SendRateLimiter` for `review.py:153`, `:253`, `:272` and `publishing.py:204`, `:212`; consider dropping "Converting…" when the queue is short. **Do not count a 429 as one of the 3 retries**, and have `/tick` re-queue drafts stuck in converting, as it does for publishing | Stops 429s on the master channel, and stops drafts being lost as a lone "Converting…" | Small to medium | $0 |
| 4 | **Make the connection pools fit.** Raise the Supabase pool size (Database Settings, "Connection pooling") from 15 to about 40, or set `pool_size` and `max_overflow` in `db.py:14` so that SQLAlchemy plus 5 stays under it | Removes "Max client connections reached" and 30 s pool waits under a burst | Very small | $0 |
| 5 | **Pace the listener's forwards and never drop silently.** A small queue that forwards about one post a second per account, a cap on concurrent handlers, and no `mark_seen` for a post whose forward was given up (`pickups.py:160-162`, `:121`) | Fewer FLOOD_WAITs on the operator's account, and no lost posts | Small | $0 |
| 6 | **Decide the Daraz pacing with the product owner.** Options: a shorter gap, or no gap for the first few calls of a burst. The risk is Daraz treating the operator's session as abuse; its limits are unknown | Raises the ceiling of about 40 new links a minute | Very small to change; the decision is the work | $0 |
| 7 | **Do not ask `getChatMember` before every delivery.** Reuse a channel status checked in the last few minutes (`publishing.py:312`) | Halves the Bot API calls and removes a third of the database work of publishing | Small | $0 |
| 8 | **Call `/tick` every 1 to 5 minutes** in cron-job.org, as ADR-0002 already plans | A publish job that gave up resumes in minutes, not up to 6 hours | Very small | $0 |
| 9 | **Render `1c-2g`**, only if the CPU graph shows the instance at its limit during the burst, and after fix 1 (more concurrency uses more CPU) | Headroom for the single event loop | A dashboard click | $25 (+$18 over today's $7) |
| 10 | **Supabase Pro**, for reasons other than speed: backups, no pausing, 8 GB of disk, 7 days of logs. Note that finished jobs are never deleted (`jobs.py:251-258` passes no `delete_jobs`), so the queue tables grow toward the free plan's 500 MB | No effect on the three slowdowns | A dashboard click | $25 |

What cannot be bought: Telegram's 1 message per second per chat and about 20 a minute
per channel. Paid broadcasts need 100,000 Stars and 100,000 monthly users and are meant
for messaging many users, not for posting faster in one channel. **[docs]** For a
campaign, the per-channel ceiling is the real limit once fixes 1 to 4 are in: a
destination channel takes at most 20 single posts a minute.

### The $25 question, precisely

Supabase Pro at $25 a month **would change**: the project is never paused; daily backups
kept 7 days; 8 GB of disk instead of 500 MB; 250 GB of egress instead of 5 GB; 7 days of
logs instead of 1 (useful for the next investigation); email support; and the database
computer moves from Nano (up to 0.5 GB) to Micro (1 GB).

It **would not change**: the single worker; the Daraz pacing; the distance between the
backend and the database; Telegram's limits; the pooler's default pool size (15 on
both); the direct connection limit (60 on both); the CPU class (shared on both).

Recommendation: do not buy it to fix this problem. Do fixes 1 to 4, which are free, and
read the metrics in the next section. Buy Supabase Pro when the system holds data that
must not be lost (backups) or the database nears 500 MB, as a reliability decision. If
money is to go to speed, Render's `1c-2g` is the candidate, and only with evidence of CPU
saturation.

## What was not verified, and how to verify it

Nothing in production was read. Supabase's free plan keeps logs for 1 day, so the
Supabase checks for the 12 PM burst must be made within a day of it.

| Not verified | How to verify |
|---|---|
| How long jobs waited and ran at 12 PM | Finished jobs are still in the database. In the Supabase SQL editor run the first query below. A large `p50_wait_s` with a small `p50_run_s` confirms the backlog; a large `p50_run_s` points to latency, pacing or 429s inside each job |
| Whether the listener itself was late | The second query below compares when the source posted with when the listener picked the post up. Pickups are kept 24 hours |
| Render region and instance type | Render dashboard → the backend service → **Settings** (Region, Instance Type) |
| Supabase region and pool size | Supabase dashboard → **Project Settings → General** (Region); **Database → Settings → Connection pooling** (Pool Size) |
| Backend-to-database round-trip time | From a Render shell on the paid instance: time 20 runs of `SELECT 1` on one connection. Under 5 ms means the same region; 150 ms or more means another continent |
| CPU or memory saturation on Render | Render dashboard → the service → **Metrics**: CPU and memory from 11:45 to 13:30. CPU flat at the instance's limit confirms it |
| Database load on Supabase | Supabase dashboard → **Reports → Database**: CPU, memory, connections for the same window. For live connections: `select count(*), state from pg_stat_activity group by 2;` (the "Database client connections" chart is on Teams and Enterprise plans only **[docs]**) |
| Pooler refusals | Supabase dashboard → **Logs → Pooler** (and Postgres): search "max clients", "Max client connections". Render logs: search `QueuePool limit`, `OperationalError`, `job worker stopped unexpectedly` (`jobs.py:246`) |
| Telegram 429s on the bot | Render logs: search `429`, `Too Many Requests`, `retry after`. Many on `sendMessage` to the master channel's chat ID confirms Converting cause D. Then count stuck drafts: `select count(*) from drafts where status = 'converting' and created_at < now() - interval '30 minutes';` |
| Telegram throttling the listener | Render logs: search `Telegram asks to wait`, `listened post given up`, `Telegram kept asking to wait` (`pickups.py:302-307`), `listened post not handled` (`runtime.py:285-289`), `listener lost Telegram`, `listener disconnected` (`runtime.py:206`, `:223`) |
| Whether drafts fell back to Manual | Render logs: search `duplicate: same products`, `auto-publish limit reached` (`review.py:326`) |
| Daraz response times and refusals | Render logs: search `Daraz didn't answer`, `Daraz answered with an error`. Latency is not logged today; a timing log line around `adapter.generate` (`conversion.py:207`) would show it |
| Whether Telegram's 20-a-minute limit applies to channels as to groups | Not stated by Telegram. Observable only as 429s in the logs |
| Whether the session pooler queues or refuses a client over the pool size | Supabase's pages read here name the limit and the error but not the waiting behaviour |

Queue wait and run time per kind of job (set the window; 12:00 in Dhaka is 06:00 UTC):

```sql
select j.task_name,
       count(*)                                                                as jobs,
       percentile_cont(0.5) within group (order by extract(epoch from s.at - d.at)) as p50_wait_s,
       max(extract(epoch from s.at - d.at))                                    as max_wait_s,
       percentile_cont(0.5) within group (order by extract(epoch from f.at - s.at)) as p50_run_s,
       max(extract(epoch from f.at - s.at))                                    as max_run_s,
       count(*) filter (where j.status = 'failed')                             as failed,
       sum(j.attempts)                                                         as attempts
from procrastinate_jobs j
join lateral (select min(at) as at from procrastinate_events
              where job_id = j.id and type = 'deferred') d on true
join lateral (select min(at) as at from procrastinate_events
              where job_id = j.id and type = 'started') s on true
left join lateral (select max(at) as at from procrastinate_events
              where job_id = j.id and type in ('succeeded', 'failed')) f on true
where d.at >= '2026-12-08 05:45+00' and d.at < '2026-12-08 08:00+00'
group by 1
order by jobs desc;
```

Listener lag, for posts of a channel itself (not reposts), per 5 minutes:

```sql
select date_trunc('hour', picked_up_at)
         + floor(extract(minute from picked_up_at) / 5) * interval '5 minutes' as bucket,
       count(*)                                                          as pickups,
       round(avg(extract(epoch from picked_up_at) - origin_date))        as avg_heard_after_s,
       round(max(extract(epoch from picked_up_at) - origin_date))        as max_heard_after_s,
       round(avg(extract(epoch from attempted_at - picked_up_at)))       as avg_forward_delay_s,
       count(*) filter (where forwarded_message_ids = '[]'::jsonb)       as not_forwarded
from listener_pickups
where picked_up_at >= '2026-12-08 05:45+00' and picked_up_at < '2026-12-08 08:00+00'
  and origin_chat_id = chat_id
group by 1
order by 1;
```

A small `avg_heard_after_s` with long job waits in the first query means the listener was
on time and the queue was the delay. A pickup whose forward was given up is deleted
(`pickups.py:177-181`), so dropped posts do not appear here; the log lines above are the
evidence for those.

## Sources

Code and configuration in this repository (read 2026-12-08, at commit `8547d37`):
`render.yaml`, `backend/pyproject.toml`, `backend/.env.example`, `backend/app/jobs.py`,
`backend/app/tick.py`, `backend/app/main.py`, `backend/app/config.py`, `backend/app/db.py`,
`backend/app/review.py`, `backend/app/publishing.py`, `backend/app/publishing_settings.py`,
`backend/app/drafts.py`, `backend/app/albums.py`, `backend/app/channels.py`,
`backend/app/telegram/client.py`, `backend/app/telegram/webhook.py`,
`backend/app/telegram/rate_limit.py`, `backend/app/links/conversion.py`,
`backend/app/links/pipeline.py`, `backend/app/links/expander.py`,
`backend/app/links/daraz.py`, `backend/app/links/drafts.py`,
`backend/app/listener/runtime.py`, `backend/app/listener/pickups.py`,
`backend/app/listener/catch_up.py`, `backend/app/listener/telethon_mtproto.py`,
`backend/app/models.py`, `docs/adr/0002-render-free-tier-hosting.md`,
`docs/adr/0005-listener-connection-forwards-to-the-bot.md`, `docs/deployment-render.md`,
`docs/deployment-production.md`, `docs/research/keep-awake-with-cron-job-org.md`,
`.scratch/sprint-1/spec.md`, `.scratch/sprint-2/spec.md`.

Pinned libraries, read in `backend/.venv/lib/python3.12/site-packages`:
`procrastinate/worker.py`, `procrastinate/sql/schema.sql`,
`procrastinate/psycopg_connector.py` (3.12.0); `sqlalchemy/pool/impl.py` (2.1.9);
`psycopg_pool/pool_async.py` (3.3.3). Telethon is not installed in that environment; its
`v1` branch was read on GitHub.

Primary sources on the web, read 2026-12-08:

- Telegram Bot FAQ: <https://core.telegram.org/bots/faq>
- Telegram Bot API reference (Bot API 10.5): <https://core.telegram.org/bots/api>
- Telegram API error handling: <https://core.telegram.org/api/errors>
- Supabase compute and disk: <https://supabase.com/docs/guides/platform/compute-and-disk>
- Supabase pricing: <https://supabase.com/pricing>
- Supabase connection management: <https://supabase.com/docs/guides/database/connection-management>
- Supabase, session-mode client limit: <https://supabase.com/docs/guides/database/prisma/prisma-troubleshooting>
- Supabase Supavisor FAQ: <https://supabase.com/docs/guides/troubleshooting/supavisor-faq-YyP5tI>
- Render compute plans: <https://render.com/docs/compute-plans>
- Render pricing: <https://render.com/pricing>
- Render Blueprint reference: <https://render.com/docs/blueprint-spec>
- cron-job.org FAQ: <https://cron-job.org/en/faq/>
- Procrastinate, concurrency: <https://procrastinate.readthedocs.io/en/stable/howto/production/concurrency.html>
- Telethon `v1` source: <https://github.com/LonamiWebs/Telethon/tree/v1/telethon/client>
