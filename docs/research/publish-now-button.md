# Research: "Publish now" in the master channel does not publish

Date: 2026-12-06. Status: research note. No code has been changed, the app was not run, and
neither the database nor the live Telegram API was queried. Telegram's documentation was
read on 2026-12-06 (Bot API 10.5).

## Question

The operator reports: "In the master channel I see 'Publish now' and 'Reject'. The Publish
now button is not working. Or how does it work today?" Earlier in the same session a press
showed a Telegram notice titled "Daraz Offer" (the bot's name) reading "This isn't your
draft."

1. How does **Publish now** work today, from the press to the posts in the **Destination
   channels** and the updated **Review summary**?
2. In which ways can a press end without a publish, what does the operator see in each,
   and how are they told apart?

Claims marked **[code]** were read in this repo. **[docs]** are quoted from Telegram's
documentation. **[inferred]** follows from those but was not observed. **[unverified]**
could not be backed by a primary source.

## Short answer

1. **The button most likely works, and it refused the press.** "This isn't your draft." is
   the system's own notice (`backend/app/review.py:400`). It is sent in exactly one case:
   the Telegram account that pressed is not the operator who owns the draft
   (review.py:428-436). So the two reports are the same symptom, and the notice proves the
   press reached the backend, the job worker ran, and Telegram delivered the answer.
   None of the "silent" causes (webhook, worker, allowed updates) can produce that text.
2. **"Owner" means one specific Telegram account:** the account that logged in to the
   portal and is on the allowlist (`backend/app/identity.py:27-33`). A press from any other
   account gets this notice, including the operator's own **listener** account, a second
   personal account, a colleague, or the system owner (`docs/user-manual.md:169-170`, `:455`).
   An operator who was taken off the allowlist gets it for their own drafts too.
3. **Check first:** which Telegram account the Telegram app is using when the button is
   pressed, and whether it is the same account the portal shows under "Logged in as"
   (`portal/src/App.tsx:88`). Press again from that account.
4. If the press comes from the right account and still nothing is published, the notice
   text names the cause (see the [table](#presses-that-do-not-publish)). No notice at all
   points at delivery of the press or at the job worker.
5. One thing no source in this repo settles: that Telegram really reports the presser's
   own user ID for a button under a **channel** post. The tests assume it and the live
   check is still open (`.scratch/master-channel/issues/07-live-check-and-user-manual.md:25`).
   Telegram's docs give no exception, but see [Open questions](#open-questions).

## How Publish now works today

### 1. The button

The review summary is the bot's message under a draft's post in the master channel. For a
draft with no failed links it has one row: **Publish now** and **Reject**
(review.py:57-67). Each button carries `callback_data` of the form `<action>:<draft id>`,
here `publish:<uuid>` (review.py:53-54). That is 44 bytes, inside Telegram's limit
("Data to be sent in a callback query to the bot when the button is pressed, 1-64 bytes",
[api#inlinekeyboardbutton](https://core.telegram.org/bots/api#inlinekeyboardbutton)). **[code, docs]**

### 2. Telegram delivers the press

Telegram sends a `callback_query` update to `POST /telegram/webhook`. The webhook is
registered with `allowed_updates: ["message", "callback_query", "edited_channel_post"]`
(`backend/app/telegram/client.py:187-196`). **[code]**

What Telegram sends ([api#callbackquery](https://core.telegram.org/bots/api#callbackquery)): **[docs]**

> This object represents an incoming callback query from a callback button in an inline
> keyboard or in a rich message.

| Field | Type | Description |
| --- | --- | --- |
| `id` | String | "Unique identifier for this query" |
| `from` | User | "Sender" |
| `message` | MaybeInaccessibleMessage | "Optional. Message sent by the bot with the callback button that originated the query" |
| `data` | String | "Optional. Data associated with the callback button." |

`from` is a `User` and is not optional. The object has no `sender_chat` field or anything
else that could stand in for the person. Telegram's own client protocol agrees: the update
the bot receives is `updateBotCallbackQuery … query_id:long user_id:long peer:Peer msg_id:int …`
([api/bots/buttons](https://core.telegram.org/api/bots/buttons)).

### 3. The webhook reads the press

- The secret header is checked first; a wrong or missing one is a 401
  (`backend/app/telegram/webhook.py:33-35`).
- `button_press` builds a `ButtonPress`. **The presser is `callback_query.from.id`**
  (`backend/app/telegram/updates.py:131-143`, presser at `:139`). The chat and message
  under the button are read too, but nothing in the review path uses them: the chat a
  press comes from does not matter (review.py:420-439).
- A press whose data starts with an access-request action goes to
  `access_requests.handle_press`; every other press goes to `review.handle_press`
  (webhook.py:38-47; `backend/app/access_requests.py:102-103`).
- The webhook answers Telegram `{"ok": true}` whatever was decided (webhook.py:47). **[code]**

### 4. The decision (`review._act`)

In order (review.py:420-449): **[code]**

1. Parse `action:draft_id`. A bad UUID or unknown action returns the notice GONE (`:421-427`).
2. `resolve_operator(db, press.presser_id)` (`:428`). It returns the operator's user ID
   only if the Telegram ID has a Telegram login identity **and** an allowlist entry
   (identity.py:20-33). Otherwise `None`.
3. Load the draft with a row lock, so a double tap is decided one press at a time (`:430`).
4. No such draft: GONE (`:431-433`).
5. `draft.user_id != user_id`: **NOT_YOURS**, "This isn't your draft." (`:434-436`). A
   presser who resolved to `None` always lands here.
6. Status is not `ready`: ALREADY_PUBLISHING if it is `publishing`, else NOT_READY (`:437-439`).
7. For Publish now (and Publish anyway): `publishing.start(db, draft)` (`:443`). It selects
   the operator's destination channels in creation order, adds one `Delivery` row per
   channel with status `queued`, and sets the draft to `publishing`
   (`backend/app/publishing.py:67-91`). With no channels it changes nothing and the notice
   is NO_CHANNELS (review.py:443-445).
8. Commit, then queue the publish job with `announce=True`, log `publish approved`, and
   return the notice "Publishing…" (`:446-449`).

`handle_press` then queues a second job that answers the callback query with the notice
(review.py:416-417; `backend/app/jobs.py:132-135`).

The only preconditions are: the presser owns the draft, the draft is `ready`, and the
operator has at least one destination channel. Publish now does not look at failed links,
duplicates, the approval mode, or the master channel's status.

### 5. The job worker

Jobs are rows in Postgres (Procrastinate). The worker runs **inside the web process**,
started at startup when `JOBS_RUN_WORKER` is true, which is the default
(`backend/app/main.py:90-91`; `backend/app/config.py:20-22`; jobs.py:96-98). It is
restarted with backoff if it crashes, logging `job worker stopped unexpectedly; restarting`
(jobs.py:235-248). With `JOBS_LISTEN_NOTIFY=false` it polls every 5 s instead of being
woken at once (config.py:23-26; `docs/deployment-render.md:66-69`). **[code]**

The worker is started without a `concurrency` argument (jobs.py:250-258), and
Procrastinate 3.12.0's default is one job at a time
(`backend/pyproject.toml:12`; `procrastinate/worker.py:28`, `WORKER_CONCURRENCY = 1`).
Jobs are taken in order of `id` (`procrastinate/sql/schema.sql:277`). The publish job is
queued before the answer job (review.py:447, then `:417`), so **the "Publishing…" notice
is sent only after the publish job's first run ends**. **[code]**

### 6. The publish job

`publish_job` (publishing.py:108-141): **[code]**

1. **Progress.** On the first attempt after a press, the summary is edited to
   "Publishing to N channels…". The edit carries no keyboard, so the buttons go
   (publishing.py:124-125, `:227-241`, `:511-512`; client.py:100-109). This is best effort:
   a refusal is logged as `progress not shown` and publishing continues.
2. **Per channel**, one at a time (`claim_next`, `deliver`):
   - The delivery is committed as `sending` before anything is sent (`:298-301`).
   - The bot's rights are re-checked with `getChatMember`, and the channel's status is
     recorded (`:311-313`; `backend/app/channels.py:203-209`). Not OK means the delivery
     fails with "bot not admin" or "unreachable" (`:322-324`, `:49-52`).
   - The post is sent fresh from the draft's content, by `file_id` for media: a message,
     one media item, or an album (`:328`; `backend/app/drafts.py:184-208`). The content is
     `publishable_content`, so a hand-edited draft goes out as edited (`:269-273`; ADR-0006,
     `docs/adr/0006-review-in-a-master-channel.md:17`). Nothing is forwarded or copied from
     the master channel (ADR-0006 `:15`).
   - Rate limits: a wait up to 3 s is slept out; a longer one re-queues the job for later
     (`:55-57`, `:128-135`).
3. **Failures per channel** (`:329-348`):

   | What happened | Delivery | Line in the summary |
   | --- | --- | --- |
   | Sent | `sent` | `✓ <channel>` |
   | No answer, dropped connection, or a 5xx | `unknown`, never resent | `? <channel>: may have been posted; check the channel` |
   | Bot removed, chat gone, or no post rights | `failed`, channel marked | `✗ <channel>: unreachable` or `bot not admin` |
   | Channel removed after the press | `failed` | `✗ <channel>: channel removed` |
   | Other permanent refusal (for example a caption too long) | `failed` | `✗ <channel>: <Telegram's description>` |
   | Transient and certainly not sent (429, connection never opened) | back to `queued`, job retries | none yet |

   (`_Result.line`, `:165-171`; `MAYBE_POSTED`, `:54`.)
4. **Retries.** The publish job retries after any error, up to 3 times, after 2 s, 4 s and
   8 s, or after Telegram's `retry_after` (jobs.py:22, `:25-48`, `:78-80`; config.py:28).
   On the last attempt a still-failing delivery becomes `failed` (`:430-436`). A job that
   gives up is queued again at startup and on every `/tick` (`resume_interrupted`,
   `:94-105`; main.py:86; `backend/app/tick.py:27`). A delivery left `sending` for 60 s is
   settled as `unknown` (`:243-256`; config.py:56).
5. **Finish** (`:350-386`). When no delivery is queued or sending, the result is queued as
   an edit of the summary, and the draft and its deliveries are deleted. The headline is
   one of "Published to N channels ✓", "Published to X of N channels", "Publishing failed"
   or "Couldn't confirm the post in any channel", followed by one line per channel
   (`:515-523`). The edit is its own retried job; a permanent refusal is logged as
   `message not edited` (`backend/app/telegram/tasks.py:37-43`). The log line is
   `draft finished` with `status`, `sent` and `channels` (`:383-385`).

The post and the summary stay in the master channel as the record
(`docs/user-manual.md:259-262`).

### 7. The notice

The answer job calls `answerCallbackQuery` with the notice as `text` and no `show_alert`
(tasks.py:28-34; client.py:133-140). **[code]**

[api#answercallbackquery](https://core.telegram.org/bots/api#answercallbackquery): **[docs]**

> The answer will be displayed to the user as a notification at the top of the chat
> screen or as an alert.

> `text`: Text of the notification. If not specified, nothing will be shown to the user,
> 0-200 characters.

> `show_alert`: If *True*, an alert will be shown by the client instead of a notification
> at the top of the chat screen. Defaults to *False*.

Until the query is answered, the client waits
([api#callbackquery](https://core.telegram.org/bots/api#callbackquery)): **[docs]**

> NOTE: After the user presses a callback button, Telegram clients will display a progress
> bar until you call answerCallbackQuery.

On the client side the wait can end in an error
([api/bots/buttons](https://core.telegram.org/api/bots/buttons);
`400 BOT_RESPONSE_TIMEOUT` in
[messages.getBotCallbackAnswer](https://core.telegram.org/method/messages.getBotCallbackAnswer)): **[docs]**

> Make sure to properly handle bot timeouts in the form of BOT_RESPONSE_TIMEOUT RPC errors,
> as the bot may be offline and unable to reply.

> Either way, bots must reply to the query as quickly as possible

**How long a query stays answerable is not stated** in the Bot API page or in the client
API pages above. The code expects a late answer to be refused: a permanent error is logged
as `button press not answered: <description>` and dropped (tasks.py:16-25, `:33`). The
number of seconds is **[unverified]**.

## Who owns a draft

A draft's `user_id` is set once, when the forward is recorded: **[code]**

| How the post arrived | Sender of the message to the bot | Draft owner |
| --- | --- | --- |
| The operator forwards it by hand | The operator's login account | `resolve_operator(sender)` (webhook.py:58) |
| The listener picks it up | The listener account, in its own chat with the bot | The operator whose active listener that account is, if they are still allowlisted (webhook.py:62-63; `backend/app/listener/pickups.py:311-321`, `:75-81`; `backend/app/listener/connection.py:337-343`) |
| The operator's own account is also the listener | The operator's login account | `resolve_operator(sender)`; the pickup is matched afterwards (pickups.py:346-347, `:374-376`) |

The owner is stored on the draft (drafts.py:89-96, and `:130-140` for albums) and never
changes.

**The owner is always an operator (a portal user). The presser must be that operator's
login account.** A listener account is not a login account: it is stored in
`ListenerConnection`, not `LoginIdentity`, and it may not be another operator's login
account (connection.py:264-283). So `resolve_operator(listener account)` is `None`.

Paths where the draft's owner differs from the account that would naturally press:

1. **The operator presses while using the listener account** (a spare number, as the
   manual recommends, `docs/user-manual.md:306-310`). Every listened draft exists because
   of that account, yet the account can't decide it. Result: NOT_YOURS.
2. **Someone else set the system up.** If the portal login, master channel and listener
   belong to one person's account (for example the system owner's) and another person
   reviews in the channel, every press by the reviewer is NOT_YOURS. Registering the master
   channel checks that the *login* account is an admin who can post there
   (channels.py:140-161; `backend/app/portal/master_channel.py:32-41`). It says nothing
   about other members.
3. **The operator was removed from the allowlist** after the draft was posted.
   `resolve_operator` joins the allowlist (identity.py:27-33), so they resolve to `None`
   and get NOT_YOURS on their own draft. New forwards from them are ignored
   (webhook.py:64-67).
4. **A listener account that later became an operator itself.** The check that a listener
   is not someone's login account runs only when the listener is connected
   (connection.py:272-283). If that Telegram account is later allowlisted and logs in to
   the portal, the webhook resolves it as an operator first (webhook.py:58-62) and its
   forwards become *that* operator's drafts, with no master channel. **[inferred]**; no
   test covers it.

## Presses that do not publish

Ranked by how well they fit the report (a notice reading "This isn't your draft.").

### Fits the report

| # | Cause | What the operator sees | How to tell |
| --- | --- | --- | --- |
| 1 | **Pressed from an account that is not the operator's portal-login account**: the listener account, a second account, a colleague, the system owner (paths 1 and 2 above) | Notice "This isn't your draft." Summary and buttons unchanged. Nothing published. | The Telegram account in use differs from the one the portal shows under "Logged in as". The same button pressed from the login account publishes. |
| 2 | **The operator is no longer allowlisted** (path 3) | Same notice, on their own drafts. | Their portal session also stops working (identity.py:127-133; `docs/user-manual.md:475-476`), and new forwards make no drafts. |
| 3 | **Telegram reports a `from` that is not the presser's own account** for a press in a channel | Same notice, from the right account. | Only by the live check. Telegram's docs describe no such case; see [Open questions](#open-questions). |

These are pinned as intended behaviour: **[code]**

- `backend/tests/test_master_channel_review.py:204-236`: in the master channel, another
  operator and "a member who isn't an operator" each get "This isn't your draft." on
  Publish now and Reject; nothing is edited or published; the operator can still publish.
- `backend/tests/test_publish_and_reject.py:153-174`: the same for the operator chat.
- Specs: `.scratch/sprint-1/issues/05-publish-now-reject.md:10`;
  `.scratch/master-channel/issues/03-review-in-the-master-channel.md:11`, `:26`;
  ADR-0006 `:16`; `CONTEXT.md:103-104`.

### Other notices (the press arrived, and was refused)

| # | Notice | Cause | Evidence |
| --- | --- | --- | --- |
| 4 | "Register a destination channel in the portal first." | The operator has no destination channel. | review.py:443-445; test_publish_and_reject.py:177-191 |
| 5 | "This draft is already being published." | A second tap while it publishes (harmless), or the publish job was lost or gave up and the draft is stuck in `publishing` until a restart or the next `/tick`. | review.py:439; test_publish_and_reject.py:110-129, `:475-498` |
| 6 | "This draft isn't ready yet." | The draft is `converting` (a Retry is running) or `held`. | review.py:437-439 |
| 7 | "This draft is no longer available." | The draft row is gone: already published or rejected and the summary edit that removes the buttons failed or has not run yet; or the backend that received the press uses another database than the one that posted the draft (a bot has one webhook, `backend/README.md:118-119`; `docs/deployment-render.md` warning after step 6). | review.py:421-433; test_publish_and_reject.py:132-150 |

### Accepted, but nothing (or not everything) is published

| # | What the operator sees | Cause | Evidence |
| --- | --- | --- | --- |
| 8 | "Publishing…" notice, then the summary reads "Publishing failed" with `✗` lines | Every channel refused: bot not admin, unreachable, channel removed, or the post itself was refused. | publishing.py:322-343, `:515-523`; test_publish_and_reject.py:194-216 |
| 9 | Summary reads "Couldn't confirm the post in any channel" with `?` lines | No answer came back from Telegram for the sends. They may have gone out. | publishing.py:330-332, `:496-504`; test_publish_and_reject.py:387-404 |
| 10 | Summary reads "Published to X of N channels" | Some channels failed. | publishing.py:500-501 |
| 11 | Summary stays on "Publishing to N channels…" for up to a minute or so | A channel is at its per-minute rate limit, or the job is between retries, or another process may still be sending. | publishing.py:128-141; config.py:45-56 |

### No notice at all

| # | What the operator sees | Cause | Evidence |
| --- | --- | --- | --- |
| 12 | The button's progress indicator, then nothing. Summary and buttons unchanged. A later press says "already being published" only once the worker is back. | **The press was accepted but the job worker is not running** (`JOBS_RUN_WORKER=false`, or the worker is in its restart loop because the database connection dropped). The draft is `publishing` in the database; the publish and the notice are both waiting in the queue. | main.py:90-91; jobs.py:235-248 |
| 13 | Progress indicator, then nothing. Nothing changes at all. | **The press never reached this backend**: it is stopped or asleep, the public address changed, the webhook points at another stack, or the secret doesn't match (401). Telegram retries failed deliveries, so the press may take effect late. | webhook.py:33-35; `docs/user-manual.md:452`; `docs/deployment-render.md:274`; setWebhook: "In case of an unsuccessful request … we will repeat the request and give up after a reasonable number of attempts" ([api#setwebhook](https://core.telegram.org/bots/api#setwebhook)) |
| 14 | Progress indicator, then nothing; forwards still make drafts. | **The webhook is registered without `callback_query`.** Not possible through this repo's `set-webhook`, which always asks for it, and it was in the list before edits were added (ADR-0006 `:31`). It would need a webhook set by other means. | client.py:187-196 |
| 15 | No notice, but the summary does change and the post is published. | **The notice came too late.** It is sent after the publish job's first run (see step 5). If Telegram no longer accepts the answer, it is logged as `button press not answered` and dropped. This is a publish, listed here because it looks like a dead button for a few seconds. | tasks.py:28-34; review.py:417, `:447` |
| 16 | A 500 on the webhook; a retried press then says "already being published". | The draft was committed as `publishing` but queuing the publish job failed (database trouble between the two calls). Resumed at startup or the next `/tick`. | review.py:446-447; publishing.py:94-105 |

**Does `set-webhook` need to be run again, as for edits?** No. The manual's advice
(`docs/user-manual.md:454`) is about `edited_channel_post`, which was added with the master
channel (`.scratch/master-channel/issues/06-hand-edits-in-the-master-channel.md:21`).
`callback_query` has been requested all along (ADR-0006 `:31`). Telegram keeps the earlier
list when a later `setWebhook` call omits it ("If not specified, the previous setting will
be used", [api#setwebhook](https://core.telegram.org/bots/api#setwebhook)), and this
repo's call never omits it. A stale registration breaks hand edits, not buttons.

## Diagnostic checklist

For the operator:

1. **Read the notice.** "This isn't your draft." means the account, not the system: go to
   step 2. Another text: find it in the tables above. No text: go to step 5.
2. **Check which Telegram account you are pressing with.** If the Telegram app has more
   than one account (for example your own and the listener's), switch to the one you use
   for **Log in with Telegram** in the portal. The portal shows it as "Logged in as
   \<name\>" (`portal/src/App.tsx:88`).
3. **Press Publish now again from that account.** Expect the notice "Publishing…", the
   summary changing to "Publishing to N channels…", and then the result per channel.
4. If the notice is still "This isn't your draft." from the login account, tell the system
   owner; continue at step 6.
5. **No notice at all:** check the portal opens and the **Master channel** card says OK,
   then ask the system owner to check that the system is running (steps 7 to 9).

For the system owner:

6. **Is the operator still allowlisted, and which account owns the draft?** Compare the
   numeric Telegram ID of the account that pressed (the operator can get it from
   @userinfobot, `docs/user-manual.md:89-90`) with the ID that was allowlisted and used at
   the portal login. They must be the same account. A listener account's ID will not match.
7. **Did the press arrive?** In `docker compose logs backend` (`backend/README.md:34`,
   `:56`), every job is logged by Procrastinate with its arguments, so a refused press
   shows up as `Starting job answer_button[…](callback_query_id='…', notice="This isn't
   your draft.")` (`procrastinate/worker.py:286-287`; `procrastinate/jobs.py:170-174`).
   The app itself logs nothing for a refused press (review.py:431-439).
   An accepted press logs `publish approved` with `operator_id` and `draft_id`
   (review.py:448), and later `draft finished` with `status`, `sent`, `channels`
   (publishing.py:383-385).
8. **No log line for the press:** the update is not arriving. Check the webhook as in
   `docs/deployment-render.md:274` (`getWebhookInfo`): `url` must be this backend's
   `/telegram/webhook`, `last_error_message` shows a 401 or a timeout, and
   `allowed_updates` must include `callback_query`
   ([api#webhookinfo](https://core.telegram.org/bots/api#webhookinfo)). Run
   `set-webhook` again if any of these is wrong (`backend/app/cli.py:63-69`).
9. **`publish approved` but no `Starting job publish…`:** the worker is not running. Look
   for `job worker stopped unexpectedly; restarting` (jobs.py:246) and check `/health` for
   the database (`backend/app/health.py:26-39`). A restart, or `POST /tick`, queues stuck
   publishes again (main.py:86; tick.py:27).
10. **`button press not answered: …` in the logs:** the notice was too late for Telegram
    (tasks.py:33). The decision itself still stood.
11. **"Publishing failed" in the summary:** read the `✗` lines, then the **Destination
    channels** card in the portal, where the channel's status was updated by the re-check
    (publishing.py:313, `:335`).

## Things in the code that are worth a ticket

None of these explains the reported notice. They were found while tracing.

1. **The notice waits behind the publish job** (review.py:447 then `:417`; one job at a
   time, jobs.py:250-258). A slow publish, or any long job already running (a draft with
   many links being converted), delays "Publishing…" by seconds. Queuing the answer first,
   or answering in the webhook, would remove the delay. Telegram: "bots must reply to the
   query as quickly as possible" ([api/bots/buttons](https://core.telegram.org/api/bots/buttons)).
2. **A refused press leaves no application log line** (review.py:421-439). Which account
   pressed, and why it was refused, can only be read off Procrastinate's job line, which
   has the notice but not the presser. One `logger.info` with the reason would make this
   report a one-line lookup.
3. **"This isn't your draft." is also what an unknown account, the operator's own listener
   account, and a de-allowlisted operator see** (review.py:428-436). The wording suggests
   another operator's draft. Intended and tested, but it is what made this report hard to
   read. A different notice when `resolve_operator` returns `None` would separate the cases.
4. **Commit, then queue** (review.py:446-447): if queuing the publish job fails after the
   commit, the draft is `publishing` with no job until a restart or the next `/tick`, which
   the manual schedules every 6 hours (`docs/user-manual.md:106-115`). The code knows
   this for auto-publish (review.py:345) and relies on `resume_interrupted`.
5. **A listener account that later logs in as an operator** takes its own forwards
   (webhook.py:58-63; path 4 above). **[inferred]**

## Open questions

1. **Which account pressed?** The repo can't answer this. It decides between causes 1, 2
   and 3.
2. **Does a press under a channel post carry the presser's own user ID?** The docs say
   `from` is a `User`, "Sender", with no exception for channels, and the bot-side update
   carries `user_id`. The docs do not mention channel signature ("sign messages") or
   admin anonymity in connection with callback queries at all, so that these settings
   leave `from` unchanged is **[inferred]** from their silence. The repo lists it as an
   open live check (`.scratch/master-channel/issues/07-live-check-and-user-manual.md:13`,
   `:25`). One press from the operator's login account settles it.
3. **How long can a callback query be answered, and what exactly does the user see when it
   never is?** The docs say only that a progress bar is shown until the answer, and that
   clients must handle `BOT_RESPONSE_TIMEOUT`. No number of seconds is documented.
   **[unverified]**
4. **Why does the notice carry the bot's name as a title?** The code does not set
   `show_alert`, so by the docs it is "a notification at the top of the chat screen".
   How each Telegram app draws that notification (with or without the bot's name) is not
   documented. **[unverified]** It does not change the diagnosis: the text is this system's.
5. **Should the listener account, or other named people, be allowed to decide?** ADR-0006
   (`:16`) says only the operator decides. Allowing more would contradict it and needs a
   decision, not a fix.

## Sources

- This repo: `backend/app/review.py`, `publishing.py`, `identity.py`, `jobs.py`, `drafts.py`,
  `channels.py`, `main.py`, `tick.py`, `config.py`, `telegram/{webhook,updates,client,tasks}.py`,
  `listener/{pickups,connection}.py`; `backend/tests/test_publish_and_reject.py`,
  `test_master_channel_review.py`; `docs/user-manual.md`; `docs/deployment-render.md`;
  `docs/adr/0006-review-in-a-master-channel.md`; `CONTEXT.md`; the specs under `.scratch/`.
- Procrastinate 3.12.0 as installed (`backend/.venv/lib/python3.12/site-packages/procrastinate/`).
- Telegram: <https://core.telegram.org/bots/api> (CallbackQuery, answerCallbackQuery,
  InlineKeyboardButton, setWebhook, WebhookInfo), <https://core.telegram.org/api/bots/buttons>,
  <https://core.telegram.org/method/messages.getBotCallbackAnswer>.
