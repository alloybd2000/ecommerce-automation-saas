# Research: every status is green, but posts do not reach the master channel

Date: 2026-12-06. Status: research note. No code has been changed, nothing was committed,
and no service was started, stopped or restarted. Production was not observed: no
production log, database or Telegram account was read. Everything about what is happening
in production is therefore a hypothesis; what is marked **[verified]** was read in this
repo's code or in a primary source, and says what *can* happen, not what *did*.

Telethon's source was read from the copy installed in the local dev container
(`docker exec backend-backend-1 …`, version 1.46.0, the version pinned in
`backend/pyproject.toml:16`). Only library files were read there, no logs and no data.

## Question

In the portal every destination channel shows **OK** with a green dot (just re-verified),
the master channel shows **OK**, and the listener shows **Active**. Yet posts do not arrive
in the master channel. The same flow tried with a test account works. What can cause that,
and why would the test account work when the real one does not?

## Short answer

1. **None of the three green badges is on the path the failing post takes.** They are
   stored values about the *bot's rights in the operator's own channels* and about
   *whether Telegram has ended the listener's login*. None of them says that the listener
   is connected right now, that it hears the source channel, that the post passes the
   listener's filter, that Telegram lets the post be forwarded, that the bot's webhook
   received it, or that a draft was made. See [What each badge proves](#what-each-green-badge-proves).
2. **A post has to pass about twenty checks between the source channel and the master
   channel, and most failures are only logged** (several at INFO or DEBUG), with nothing
   shown in the portal. See [Where a post can be lost](#where-a-post-can-be-lost).
3. **The causes that fit "all green, and a test works" best**, in order
   ([ranked list](#ranked-causes)):
   1. The listener's own filter drops the post before forwarding it: it only forwards a
      post that contains a link whose host is literally `daraz.com.bd`, `www.`, `s.` or
      `c.daraz.com.bd` **and is written with `https://`**. A link without a scheme, behind
      another shortener, or of another merchant is skipped with a DEBUG line. A hand
      forward of the same post would work. **[verified in code]**
   2. The operator's Daraz **merchant connection** is expired: every listened post is then
      skipped before it is forwarded. The question does not say the Daraz card is green.
      **[verified in code]**
   3. The source channel has "Restrict saving content": Telegram refuses the forward and
      the post is dropped with a WARNING. **[verified in code and Telegram's docs]**
   4. The listener is *Active* but not listening (the backend slept, is reconnecting, or
      can't finish connecting for this account). *Active* is a database value.
      **[verified in code]**
   5. The listener account is also an operator's login, so its forwards are routed to
      *that* operator, whose master channel gets the drafts. **[verified in code]**
   6. The bot's webhook does not reach this backend. **[verified in docs; global, so it
      only fits if the test ran in another environment]**
   7. The draft was made but posting it failed for good (a caption over 1,024 characters
      in Manual mode, say): a lone "Converting…" stays in the master channel.
      **[verified in code]**
4. **One look separates these**: the Listener card's **Last post received**, the
   `listener_pickups` table, and one hand forward of a failing post. See
   [Triage](#triage-three-checks-that-split-the-causes).

No single root cause can be named from the code alone.

## What "test account" may mean

The question does not say what differs in the test. The answer depends on it, so each
ranked cause says which reading it fits.

| Reading | What differs | Shared with the real flow |
|---|---|---|
| **A. Another operator** in the same deployment (a second allowlisted login) | Everything stored per operator: listener connection, listened channels, Daraz connection, master channel, destination channels, publishing settings | Bot, webhook, backend process, job worker |
| **B. Another listener account or source channel** under the same operator | The Telegram account, which chats it is in, the source channel's settings and the posts' content | Everything else |
| **C. Another environment** (the test deployment of `docs/deployment-testing.md`) | Also the bot, webhook, database, hosting plan and secrets | Only the code |

Every operator-owned row carries `user_id` (ADR-0003, `docs/adr/0003-one-shared-bot-multi-tenant-ready.md`),
so under reading A nothing configured for the test operator applies to the real one.

## The path of a listened post

Each row is one step; a post that fails a step goes no further. "Says" is the log line
(JSON, `backend/app/log.py:31-44`) or message that shows the step happened.

| # | Step | Where | Says |
|---|---|---|---|
| 1 | The backend process runs the listener for every listener connection with `status = active` | `backend/app/main.py:93-97`, `backend/app/listener/runtime.py:78-86` | `listener started for N connections` |
| 2 | It connects one Telethon client per operator: connect, check the login, read all dialogs, all within 30 s | `backend/app/listener/runtime.py:189-205`, `backend/app/listener/telethon_mtproto.py:87-100` | `listener connected to Telegram` |
| 3 | The operator's listened chat IDs are held in memory | `backend/app/listener/runtime.py:163-172` | — |
| 4 | Telegram pushes a new-message update to that client; Telethon raises `NewMessage` (or `Album`) for chats that are not private | `backend/app/listener/telethon_mtproto.py:140-164` | — |
| 5 | The post's chat must be in the in-memory listened set | `backend/app/listener/runtime.py:272-274` | nothing if not |
| 6 | The chat must have a `listened_channels` row with `listening = true`; then **Last post received** is set | `backend/app/listener/pickups.py:98-114` | — |
| 7 | Not a destination channel, not the master channel | `backend/app/listener/pickups.py:194-209` | WARNING `listened channel is a destination channel; post skipped` |
| 8 | The post has a link of an enabled merchant and is not the bot's own | `backend/app/listener/pickups.py:63-72`, `:210-212` | DEBUG `post without a merchant link, or the bot's own, skipped` |
| 9 | The operator is still allowlisted | `backend/app/listener/pickups.py:75-81`, `:213-215` | INFO `operator may no longer use the bot; post skipped` |
| 10 | Not picked up before (unique per operator, chat, message) | `backend/app/listener/pickups.py:216-238` | INFO `post already picked up` |
| 11 | Not every merchant in the post has an expired merchant connection | `backend/app/listener/pickups.py:240-251`, `backend/app/connections.py:234-255` | INFO `post skipped: its merchants' connections are expired` |
| 12 | The listener account forwards the post to the bot (`messages.forwardMessages`), waiting out FloodWaits of at most 5 min, three times | `backend/app/listener/pickups.py:275-308`, `backend/app/listener/telethon_mtproto.py:196-203` | INFO `listened post forwarded to the bot` |
| 13 | Telegram delivers the forward to the bot's webhook with the right secret | `backend/app/telegram/webhook.py:27-35` | 401 otherwise |
| 14 | It is a private-chat `message` | `backend/app/telegram/updates.py:165-179`, `backend/app/telegram/webhook.py:53-55` | nothing if not |
| 15 | The sender is an allowlisted operator, or an active listener account of one | `backend/app/telegram/webhook.py:58-67`, `backend/app/listener/pickups.py:311-321` | INFO `ignored update from non-operator` |
| 16 | It is a forward, of a supported kind (text, photo, video, animation, document, audio) | `backend/app/telegram/webhook.py:70-76`, `backend/app/telegram/updates.py:182-206`, `backend/app/telegram/media.py:20-26` | INFO `ignored operator message that is not a forward` / `ignored forward of an unsupported kind` |
| 17 | The forward is matched to its pickup (it only chooses the approval mode; an unmatched one still becomes a draft) | `backend/app/telegram/webhook.py:81-91`, `backend/app/listener/pickups.py:333-385` | WARNING `listener forward matched no pickup: taken as forwarded by hand` |
| 18 | A draft is stored and a `send_preview` job queued | `backend/app/telegram/webhook.py:108-126`, `backend/app/drafts.py:62-101` | INFO `forward recorded` |
| 19 | The job worker runs the job: "Converting…" goes to the master channel, links are processed and converted | `backend/app/review.py:94-165`, `backend/app/links/drafts.py:24-58` | INFO `links processed` |
| 20 | The draft's post and review summary are sent to the master channel, or the draft auto-publishes and its post is sent there by the publisher | `backend/app/review.py:168-286`, `:289-348`, `backend/app/publishing.py:183-225` | INFO `preview sent`, `review summary sent`, or `auto-publishing` |

The master channel is used at steps 19 and 20 only. Destination channels are used after
step 20 (`backend/app/publishing.py:67-91`, `:304-348`): **their status cannot affect
whether a post reaches the master channel.**

A post the operator forwards to the bot by hand enters at step 13 and skips steps 1–12.

## What each green badge proves

All three badges are drawn from a stored `status` string
(`portal/src/Channels.tsx:18`, `portal/src/MasterChannel.tsx:18`,
`portal/src/ListenerConnection.tsx:18-22`; the dot is `portal/src/ui.tsx:266-301`).

| Badge | What was checked, and when | What it does not prove |
|---|---|---|
| Destination channel **OK** | At Re-verify: `getChat` answered, and `getChatMember` for the bot says creator, or administrator with `can_post_messages` (`backend/app/channels.py:164-178`, `:203-209`, `:242-247`). At registration also that it is a channel and that the operator has the same right (`:140-161`). | Anything before publishing. It is not on the way to the master channel at all. |
| Master channel **OK** | The same two calls, and that the channel has no @username (`backend/app/master_channel.py:143-168`). `usable_chat_id` then reads the stored status (`:72-80`). | That any draft exists for this operator. That a particular post is accepted (length, media). That the channel registered is the one being looked at (compare its chat ID). The operator's own rights are not re-checked. |
| Listener **Active** | Only that no call has yet found the session ended: `status` is set to `active` at login (`backend/app/listener/connection.py:288-300`) and to `expired` when Telegram answers that the session is gone (`:360-381`, `backend/app/listener/telethon_mtproto.py:274-284`). | That a client is connected now, that it receives updates, that the account is in the source channel, that listening is switched on for it, that the post passes the filter, that it can be forwarded, that the account can message the bot. |

Telegram's own wording for the right that is checked: `can_post_messages` is "True, if the
administrator can post messages in the channel, approve suggested posts, or access channel
statistics; for channels only", and `getChatMember` "is only guaranteed to work for other
users if the bot is an administrator in the chat"
(<https://core.telegram.org/bots/api#chatmemberadministrator>,
<https://core.telegram.org/bots/api#getchatmember>).

**The portal cannot show whether the listener is connected.** The API answer for the
Listener card has no such field (`backend/app/portal/listener.py:198-221`). Only
`GET /health` has it, as `listening` (`backend/app/health.py:45-48`, `:65-74`), from
`Listener.listening()`, which is true only while a client is connected
(`backend/app/listener/runtime.py:115-118`). The deployment guide already says to check it
(`docs/deployment-production.md:53-56`). The nearest thing in the portal is **Last post
received** (`portal/src/ListenerConnection.tsx:137`), which is set for *any* post heard in a
listened channel, forwarded or not (`backend/app/listener/pickups.py:109-114`).

One thing in the portal does exercise the live client: the Listened channels list is read
through it on every load (`backend/app/listener/channels.py:78-96`). If that list loads,
the client is connected and answers requests at that moment. It still says nothing about
updates arriving.

## Where a post can be lost

Grouped by what the operator would see. Line references are in the path table above unless
given here.

### Lost before the bot ever gets it (steps 1–12): nothing appears anywhere

| Cause | Detail | Visible as |
|---|---|---|
| Listener not running in this process | `LISTENER_RUN=false` (`backend/app/config.py:107`, `backend/app/listener/runtime.py:80-81`) | `/health`: `listening: false` |
| Backend asleep | `render.yaml:6` still says `plan: free`; a free service sleeps after 15 minutes without traffic and the listener stops (`docs/deployment-render.md:33-46`). A Blueprint sync can put a paid service back on free (`docs/deployment-production.md:41-49`). Opening the portal wakes it, which is exactly when someone tests. | Posts older than the catch-up window are skipped with one note in the operator chat: "Listener was offline …; skipped N posts" (`backend/app/listener/catch_up.py:67-74`, `:84-92`, `:105-110`) |
| Reconnect loop | Connecting must finish within 30 s, **including reading every dialog of the account** (`backend/app/listener/telethon_mtproto.py:92-97`, `backend/app/config.py:102`). `flood_sleep_threshold=0` (`telethon_mtproto.py:71`) turns any FloodWait there into a failed connect. The supervisor retries with backoff up to 5 minutes (`backend/app/listener/runtime.py:210-232`). The connection stays *Active* throughout. | WARNING `listener failed: …; reconnecting` or `listener lost Telegram: …; reconnecting`; `/health`: `listening: false`; the Listened channels list answers 502 |
| Listening is off for that chat, or the account is not in it | Only chats the listener account is in are offered; a stored chat it has left is switched off whenever the list is loaded (`backend/app/listener/channels.py:151-156`). Registering a chat as a destination channel also switches its listening off (`backend/app/channels.py:127-133`). | The row's switch in the Listener card |
| Listening was switched on after the post | Listening starts from the chat's latest message; there is no backlog (`backend/app/listener/channels.py:194-200`, `:219-220`) | — |
| The update never arrives | See [Telegram: updates for channels](#telegram-updates-for-channels) | **Last post received** does not move |
| **No recognised merchant link** | See [The listener's link filter](#the-listeners-link-filter) | DEBUG only; **Last post received** moves, no pickup row |
| Operator off the allowlist | Step 9 | INFO line; they also can't use the portal |
| **Daraz connection expired** | Step 11. Counted on the connection and told to the operator only once Daraz works again (`backend/app/connections.py:258-286`, `backend/app/expiry.py:166`) | INFO line; the Daraz card; `merchant_connections.skipped_while_expired` |
| **Telegram refuses the forward** | Any `RPCError` that is not a FloodWait or an ended session becomes `Refusal.OTHER` (`backend/app/listener/telethon_mtproto.py:299-300`); the pickup is deleted and the post dropped (`backend/app/listener/pickups.py:298-300`, `:160-162`) | WARNING `listened post not forwarded: Telegram refused: <error>.` |
| FloodWait too long | Over 5 minutes, or three in a row (`backend/app/listener/pickups.py:301-308`, `backend/app/config.py:109`) | ERROR `listened post given up: …` |
| Any other exception while handling the post | Caught so that listening goes on (`backend/app/listener/runtime.py:279-289`). Includes Telethon's `ValueError` when it cannot resolve the bot or the chat (below). | ERROR `listened post not handled` with a traceback |

### Lost at the webhook (steps 13–18): the listener's copy stays in its chat with the bot

The listener deletes its copy only after the webhook matched it
(`backend/app/telegram/webhook.py:130-134`). A copy left in the listener account's chat with
the bot therefore means the forward was sent but not matched or not received.

| Cause | Detail | Visible as |
|---|---|---|
| Webhook points elsewhere, or the secret differs | A bot has one webhook. The guides warn that running the local tunnel with the production token, or pointing the production bot at the test backend, "stops production" (`docs/deployment-production.md:35`, `docs/deployment-testing.md:119`). | `getWebhookInfo` (`docs/deployment-render.md:286`) |
| Sender not recognised | The listener connection is not `active` any more, or its operator is off the allowlist (step 15) | INFO `ignored update from non-operator` |
| **Sender is another operator** | See [Routing by sender](#routing-by-sender) | The draft is in another operator's master channel |
| Unsupported kind | A post whose only content is something other than the six kinds in step 16 (a sticker, voice note or poll with a link button, say) | INFO `ignored forward of an unsupported kind` |
| Redelivered update | An `update_id` seen in the last 24 h whose draft is gone (`backend/app/drafts.py:37-51`, `backend/app/telegram/webhook.py:119-121`). Only plausible if two bots or a restored database share the `telegram_updates` table. | INFO `ignored redelivered update whose draft is gone` |

### Lost after the draft exists (steps 19–20)

| Cause | Detail | Visible as |
|---|---|---|
| Job worker not running | `JOBS_RUN_WORKER=false` (`backend/app/main.py:90-91`), or the worker cannot reach the database (it restarts with backoff, `backend/app/jobs.py:235-248`) | `forward recorded` with nothing after it; `procrastinate_jobs` rows in `todo` |
| Master channel not usable when the job runs | The draft is **held**, the operator is alerted once per outage (`backend/app/review.py:192-194`, `:213-230`, `backend/app/master_channel.py:196-206`) | Operator chat: "⚠ Drafts are waiting"; portal: "N drafts are waiting" |
| Held too long | When the master channel works again (Re-verify does this, `backend/app/master_channel.py:165-167`), held drafts older than the catch-up window are **deleted**, with one note (`:209-241`) | Operator chat: "Your master channel is working again; skipped N drafts held longer than 30 min." |
| **Telegram refuses the post for a reason that is not about the channel** | `record_refusal` only recognises 403, "chat not found", "not enough rights" and "administrator rights" (`backend/app/telegram/client.py:41-56`, `backend/app/channels.py:187-194`). Anything else is re-raised (`backend/app/review.py:199-204`), and a non-transient Telegram error is never retried (`backend/app/jobs.py:35-38`). The draft stays in `converting` for good: nothing resumes it (`resume_interrupted` looks at `publishing` drafts only, `backend/app/publishing.py:94-105`). The test `test_preview_rejected_permanently_by_telegram_is_not_retried` shows the same for the first message (`backend/tests/test_preview_retries.py:66-82`). | A lone "Converting…" in the master channel; a `send_preview` job with status `failed` |
| Unexpected exception in link processing | Same outcome: `send_preview` retries Telegram errors only (`backend/app/jobs.py:35-40`, `:73-80`) | Same |

The clearest case of the first of these is length. A caption may be "0-1024 characters
after entities parsing" and a text message "1-4096 characters after entities parsing"
(<https://core.telegram.org/bots/api#sendphoto>, <https://core.telegram.org/bots/api#sendmessage>).
The code checks this only on the auto-publish path (`backend/app/review.py:305-313`,
`backend/app/drafts.py:177-181`); a too-long draft falls through to review, where
`send_post` sends it anyway (`backend/app/review.py:253-254`) and Telegram refuses.

### Not lost, but easy to mistake for it

- A **Duplicate** still arrives, and waits for review (ADR-0008).
- An auto-published draft's post is sent to the master channel best-effort; if the channel
  refuses, the post and result are sent after publishing (`backend/app/publishing.py:183-225`,
  `:388-421`).
- `OWNER_TELEGRAM_ID` is used only for access requests (`backend/app/access_requests.py:121`,
  `:165-174`). It gates nothing on this path.
- There is no plan, quota or feature flag on this path. The auto-publish limit only turns
  auto into Manual (`backend/app/review.py:318-328`); the draft still arrives.

## The listener's link filter

**[verified in code]** The listener decides whether to forward *before* the bot sees the
post, using a narrower test than the pipeline applies afterwards.

- Listener: `worth_forwarding` → `_merchants_of` → `adapter.matches(url)` on each raw URL of
  the post (`backend/app/listener/pickups.py:63-72`). The URLs are the text of each URL
  entity, the target of each text link, and each URL button
  (`backend/app/listener/telethon_mtproto.py:210-221`).
- `matches` is true only when `urlsplit(url).hostname` is one of `daraz.com.bd`,
  `www.daraz.com.bd`, `s.daraz.com.bd`, `c.daraz.com.bd`
  (`backend/app/links/daraz.py:19-20`, `:55-59`, `:78-79`). Daraz is the only enabled
  merchant (`backend/app/links/merchants.py:105-112`); Cartup, named in `CONTEXT.md`, is not.
- `urlsplit` gives no hostname for a URL without a scheme. Checked with the interpreter:
  `urlsplit("www.daraz.com.bd/products/x-i1-s2.html").hostname` is `None`.
- The pipeline that runs after the forward does handle these: it adds `https://` to a
  scheme-less URL ("Telegram marks "daraz.com.bd/…" as a URL too",
  `backend/app/links/pipeline.py:116-118`) and expands any link it does not understand,
  shorteners included (`:159-177`).

So a listened post is skipped, with a DEBUG line that `LOG_LEVEL=INFO` hides
(`render.yaml`, `backend/app/listener/pickups.py:210-212`), when its Daraz link is:

| Form | Example | Listener | Same post forwarded by hand |
|---|---|---|---|
| Written without a scheme | `s.daraz.com.bd/s.abc`, `www.daraz.com.bd/products/…` | **skipped** | converted |
| Behind another shortener | bit.ly, cutt.ly, tinyurl… | **skipped** | expanded, then converted |
| On another Daraz host | `click.daraz.com.bd`, any host not in the four above | **skipped** | not converted either (an **Other link**) |
| Another merchant only | Cartup | **skipped** | an **Other link** |

No test in `backend/tests/test_listened_posts.py` covers a scheme-less or shortened link.

Why a test would pass: a test post is usually typed with a full `https://www.daraz.com.bd/…`
or `https://s.daraz.com.bd/…` link. Real deal channels often use their own shortener or drop
the scheme. This fits readings A, B and C alike. Which form the real source channels use
was not checked: **[hypothesis]**.

## Routing by sender

**[verified in code]** The webhook decides whose draft a forward is from the sender's
Telegram user ID, and it tries "is this sender an operator?" first:

```
user_id = await resolve_operator(session, incoming.sender_id)          # webhook.py:58
if user_id is None and (owner := await pickups.listener_owner(...)):   # webhook.py:62
```

`listener_owner` is only consulted when the sender is not an operator themselves. If a
Telegram account is both operator X's login **and** operator R's listener account, every
forward R's listener sends is recorded for X, and posted in X's master channel (or held, if
X has none).

Connecting a listener refuses an account that is already another operator's login
(`backend/app/listener/connection.py:272-283`). The reverse order is not refused:
`identity.log_in` creates the operator without looking at `listener_connections`
(`backend/app/identity.py:136-163`). So this happens when an account is connected as R's
listener first and is later allowlisted and logs in to the portal.

This fits reading A closely: drafts "work with the test account" because they are landing
in the test operator's master channel. Whether the two accounts overlap in production is
unknown: **[hypothesis]**.

## Telegram: why the listener's forward can be refused

**[verified in docs]** `messages.forwardMessages` lists, among others
(<https://core.telegram.org/method/messages.forwardMessages>):

| Error | Telegram's description | When it would differ between accounts |
|---|---|---|
| `406 CHAT_FORWARDS_RESTRICTED` | "You can't forward messages from a protected chat." | The real source channel has "Restrict saving content"; a test channel does not |
| `400 YOU_BLOCKED_USER` | "You blocked this user." | The real listener account stopped or blocked the bot |
| `406 CHANNEL_PRIVATE` | "You haven't joined this channel/supergroup." | The listener account left or was removed |
| `406 PRIVACY_PREMIUM_REQUIRED`, `403 ALLOW_PAYMENT_REQUIRED_%d` | Paid or Premium-only messaging to the peer | Not expected for a bot; listed for completeness |

The channel flag behind the first is `noforwards`: "Whether this channel or group is
protected, thus does not allow forwarding messages from it"
(<https://core.telegram.org/constructor/channel>). Telethon 1.46.0 raises
`ChatForwardsRestrictedError` for it (`telethon/errors/rpcerrorlist.py:752-755`), which
this system turns into `Refusal.OTHER` and a WARNING. ADR-0005 and the user manual already
say such channels cannot be listened to (`docs/adr/0005-listener-connection-forwards-to-the-bot.md`,
"Consequences"; `docs/user-manual.md:462`), but the portal lets listening be switched on
for one and shows nothing afterwards.

**[verified in code and Telethon's docs]** The forward's target is the bot's @username, or
its numeric user ID when `TELEGRAM_BOT_USERNAME` is empty
(`backend/app/listener/runtime.py:63-69`). Telethon can only use a numeric ID it has seen:
"You can't use entities from IDs the library hasn't seen"
(<https://docs.telethon.dev/en/stable/concepts/entities.html>); otherwise it raises
`ValueError("Could not find the input entity …")` (`telethon/client/users.py:475-476`).
`_translated` does not catch `ValueError` (`backend/app/listener/telethon_mtproto.py:32-42`),
so the post ends in `listened post not handled`. The dialogs read at connect
(`telethon_mtproto.py:96-97`) put the bot in the cache only if the listener account already
has a chat with it. An operator's own account does (they forward to it); a spare account,
which the portal recommends, may not. This only applies if the username is unset, and the
portal's login needs it set (`backend/.env.example`), so it is unlikely in production.

## Telegram: updates for channels

**[verified in docs]** Telegram does not promise to push every channel post to a user
session: "The API will usually send passive updates … for channels/supergroups the user/bot
is a member of. However, in some cases the API may stop sending updates (or send fewer
updates) for some channels/supergroups", and a client should treat "no updates for 15
minutes or longer" as a reason to fetch the difference itself
(<https://core.telegram.org/api/updates>, "Subscribing to updates of channels/supergroups"
and "Recovering gaps").

**[verified in Telethon 1.46.0 source]** How the pinned library covers this:

- Reading the dialogs seeds an update state for every channel dialog
  (`telethon/client/dialogs.py:85-88`, `telethon/_updates/messagebox.py:351-356`). This
  system reads all dialogs at connect (`backend/app/listener/telethon_mtproto.py:96-97`).
- A channel with no update for 15 minutes is polled with `updates.getChannelDifference`
  (`messagebox.py:46`, `:256-292`), at most 100 updates per call for a user account
  (`messagebox.py:34`).
- If Telegram answers `ChannelDifferenceTooLong`, **nothing is returned for that gap**
  (`messagebox.py:774-782`: "Instead, nothing is returned.").
- A channel whose access hash is unknown is silently dropped from tracking
  (`messagebox.py:731-739`).
- A `StringSession` stores only the data centre and the auth key
  (`telethon/sessions/string.py:52-63`), so the update state starts empty on every connect.
  This system's own catch-up fills that hole from `last_seen_message_id`, but only for
  posts younger than the catch-up window (`backend/app/listener/catch_up.py:53-74`).

What follows: when Telegram stops pushing for a channel, a post can arrive up to about 15
minutes late, and a post inside a too-long gap is not heard at all until the next
reconnect's catch-up. A channel the account joined after the listener connected has no
seeded state until its first pushed update. This makes posts late or occasionally missing;
it does not explain "never". How often Telegram withholds passive updates for a given
account or channel is not documented: **[unverified]**.

**[verified in docs]** Two more session-level facts:

- Updates go "into the last active connection"
  (<https://core.telegram.org/api/updates>, "Subscribing to Updates"). Using one session
  from two processes at once also risks `AUTH_KEY_DUPLICATED`, "emitted if any of the
  non-media DC detects that an authorized session is sending requests in parallel from two
  separate TCP connections" (<https://core.telegram.org/api/errors>). That one ends the
  session, so it would show as **Expired**, not green
  (`backend/app/listener/telethon_mtproto.py:277-284`). The deploy overlap in
  `docs/deployment-production.md:72-76` and a local stack run with a copy of the production
  database and master key are the two ways to get there.
- Telethon drops messages whose ID is more than 30 s in the future or far in the past
  ("Server sent a very new message … ignoring", `telethon/network/mtprotostate.py:20`,
  `:217-222`; <https://docs.telethon.dev/en/stable/quick-references/faq.html>). The earlier
  note `listener-channels-loading.md` found this on a host whose clock had jumped. The
  listener now checks every 60 s that Telegram still answers and reconnects if not
  (`backend/app/listener/runtime.py:234-258`), which covers a client that hears nothing at
  all, but not one that answers requests and receives no channel updates.

## Telegram: the webhook

**[verified in docs]** (<https://core.telegram.org/bots/api#setwebhook>,
<https://core.telegram.org/bots/api#getwebhookinfo>)

- A bot has one webhook URL. "In case of an unsuccessful request (a request with response
  HTTP status code different from 2XY), we will repeat the request and give up after a
  reasonable number of attempts." A wrong secret makes this backend answer 401
  (`backend/app/telegram/webhook.py:33-35`), so those updates are eventually given up.
- `getWebhookInfo` returns `url`, `pending_update_count` ("Number of updates awaiting
  delivery"), `last_error_date` and `last_error_message`.
- "All bots, regardless of settings, will receive: All messages from private chats with
  users" (<https://core.telegram.org/bots/faq>). The listener's forward is such a message,
  so nothing on the bot's side filters it.

The webhook is shared by every operator of a deployment. A broken webhook stops hand
forwards and button presses too, and fits only reading C.

## Ranked causes

Ranked for the exact symptom: three green badges, nothing in the master channel, a test
that works. "Fits" names the readings of "test account" above.

| # | Cause | Why it fits | Fits | Confirm or rule out |
|---|---|---|---|---|
| 1 | **Listener's link filter** skips the post | Silent at INFO; hand forwards and a typed test link work | A, B, C | Look at a failing post's link as written. Forward that post to the bot by hand: a draft appears. **Last post received** moves at the time of the post, but there is no `listener_pickups` row for it. With `LOG_LEVEL=DEBUG`: `post without a merchant link, or the bot's own, skipped`. |
| 2 | **Daraz merchant connection expired** for this operator | Per operator; the question lists three green cards, not Daraz; one alert, easily missed | A, C | The Daraz card in the portal. `/health` → `connections[].status`. Log: `post skipped: its merchants' connections are expired`. SQL below (`skipped_while_expired > 0`). |
| 3 | **Source channel restricts saving content** | Telegram-side, invisible in the portal; a test channel is unrestricted | B, A, C | In Telegram, try to forward a post from that channel by hand: the option is missing. Log: `listened post not forwarded: Telegram refused: …` (the text names the error). |
| 4 | **Listener is Active but not listening** (asleep, reconnecting, connect too slow for an account with many chats, `LISTENER_RUN=false`) | *Active* is stored; a test is done while the service is awake and the post is fresh | A, B, C | `curl <backend>/health` → `listeners[].listening` and `last_post_at`. Logs: `listener connected to Telegram` without a later `listener disconnected; reconnecting` / `listener failed` / `listener lost Telegram`. The Render dashboard's instance type. Operator chat: "Listener was offline …; skipped N posts". |
| 5 | **Listener account is also an operator** | Drafts appear, in the other operator's master channel: "works with the test account" | A | SQL below (the join returns a row). Or: the drafts are in the test operator's master channel, and the WARNING/INFO `forward … matched no pickup` appears under the *other* `operator_id`. |
| 6 | **Listening is off, or the account isn't in the source channel** | No badge covers it; the list silently switches off chats the account left | A, B | The row's switch and "Not joined" badge in the Listener card. SQL below (`listening`, `last_seen_message_id`). |
| 7 | **Draft stuck in `converting`** after a permanent refusal (caption over 1,024, unexpected content) | Real posts are longer and richer than test posts | A, B, C | A lone "Converting…" in the master channel. `procrastinate_jobs` with `status = 'failed'` and `task_name = 'send_preview'`. `drafts` rows in `converting` older than a minute. |
| 8 | **Webhook not reaching this backend** | Global: every badge stays green because none depends on it | C only | `curl https://api.telegram.org/bot<token>/getWebhookInfo`: `url`, `pending_update_count`, `last_error_message`. The listener's copies pile up in its chat with the bot. |
| 9 | **Forward refused for the account** (`YOU_BLOCKED_USER`, unresolvable bot ID, long FloodWait) | Per Telegram account | B, A | Logs: `listened post not forwarded: …`, `listened post given up: …`, `listened post not handled`. Open the bot from the listener account and press Start. |
| 10 | **Drafts were held, then dropped at Re-verify** | The master channel was *not* OK earlier; Re-verify made it green and deleted held drafts older than the catch-up window | A, C | Operator chat: "⚠ Drafts are waiting" earlier, then "Your master channel is working again; skipped N drafts …". Log: `held drafts released`. New posts would arrive, so this explains past posts only. |
| 11 | **Wrong channel is being watched** | The registered master channel is another channel with a similar title | A | Compare `master_channels.chat_id` with the channel's ID in Telegram. |
| 12 | **Telegram withholds updates** for the channel | Documented, but Telethon polls after 15 minutes | B | **Last post received** lags the channel by minutes; posts arrive late rather than never. |
| 13 | Job worker not running, redelivered update, operator off the allowlist | Each would break more than this | — | `forward recorded` with nothing after; `ignored redelivered update …`; `operator may no longer use the bot`. |

The order of 1–4 is a judgement, not a measurement. Causes 1 and 3 are properties of the
real source channels, which a test channel does not share; 2 and 5 are properties of the
real operator's rows; 4 is a property of the deployment that a test hides by being awake.

## Triage: three checks that split the causes

1. **Forward one failing post to the bot by hand, from the operator's own account.**
   - A draft appears in the master channel → steps 13–20 work for this operator. The loss
     is in steps 1–12: causes 1, 2, 3, 4, 6, 9, 12.
   - "Converting…" appears and stays → cause 7.
   - Nothing appears → causes 8, 10, 11, 13 (and 5 does not apply to a hand forward).
2. **Read `Last post received` and `/health`.**
   - `listening: false`, or **Last post received** older than the source channel's last
     post → the listener is not hearing it: causes 4, 6, 12.
   - **Last post received** is current → it hears the channel and drops or fails the post:
     causes 1, 2, 3, 9, 5.
3. **Read the backend log around the time of one failing post**, filtered by the
   operator's `operator_id`. Each of causes 2, 3, 9 has its own line; cause 1 has none at
   INFO, which is itself the sign.

## Read-only queries

Table and column names are from `backend/app/models.py`. `:op` is the real operator's
`users.id`.

```sql
-- Is the listener connection active, and when did it last hear anything?
select status, connected_at, last_post_at, expired_at, last_error
from listener_connections where user_id = :op;

-- Which chats are listened to, and how far did the listener get in each?
select chat_id, title, kind, listening, approval_mode, last_seen_message_id, updated_at
from listened_channels where user_id = :op order by listening desc, title;

-- Did the listener pick the post up, try to forward it, and did the bot match it?
-- A forwarded pickup has forwarded_message_ids; a matched one has matched > 0.
-- A pickup whose forward was refused is deleted, so "no row" also covers causes 3 and 9.
select chat_id, message_id, picked_up_at, attempted_at, forwarded_message_ids, matched
from listener_pickups where user_id = :op order by picked_up_at desc limit 50;

-- Cause 2: is Daraz expired, and how many listened posts were skipped for it?
select merchant, status, expired_at, skipped_while_expired, last_error
from merchant_connections where user_id = :op;

-- Cause 5: is any active listener account also an operator's login?
select lc.user_id as listener_of, li.user_id as logs_in_as, lc.telegram_user_id
from listener_connections lc
join login_identities li
  on li.provider = 'telegram' and li.provider_user_id = lc.telegram_user_id::text
where lc.status = 'active' and li.user_id <> lc.user_id;

-- Causes 7, 10: drafts that exist but are not shown.
select id, status, created_at, review_chat_id, ack_message_id, preview_message_ids,
       summary_message_id, listened_channel_id
from drafts where user_id = :op order by created_at desc limit 50;

-- Cause 11: which channel is the master channel?
select chat_id, title, username, status, last_checked_at
from master_channels where user_id = :op;

-- Causes 7, 13: jobs that failed or never ran (Procrastinate 3.12).
select id, task_name, status, attempts, scheduled_at, args
from procrastinate_jobs
where status in ('failed', 'todo', 'doing') order by id desc limit 50;
```

Finished drafts are deleted (`backend/app/publishing.py:380-382`), so an empty `drafts`
table is normal.

## What could not be verified

1. **Anything about production**: its logs, rows, hosting plan, webhook, which Telegram
   accounts are involved and what "test account" means. Every "this is what happened" needs
   one of the checks above.
2. **Which link forms the real source channels use.** Cause 1 is certain as code behaviour
   and unknown as an occurrence.
3. **How often, and for which channels, Telegram stops pushing passive updates.** The docs
   say only "in some cases".
4. **Whether Telegram ends a session used from two processes during a Render deploy.**
   Already open in `docs/deployment-production.md:72-76`.
5. **Whether a spam-limited listener account is refused when forwarding to a bot.**
   `PEER_FLOOD` is not in the error list of `messages.forwardMessages`, and no primary
   source read here says either way. If it happens it shows as cause 9.
6. **Exact Telegram wording of a too-long caption refusal.** The limit is documented; the
   error text is not. The code path does not depend on the text, only on it not being one
   of the four phrases in `backend/app/telegram/client.py:41-56`.
7. **Telethon's line numbers** are from the 1.46.0 wheel in the local dev container, not
   from a tagged source checkout.

## Gaps this exposes (not fixed here)

Listed so they can become tickets; none was changed.

- The listener's filter and the pipeline disagree about what a Daraz link is
  (`pickups.py:63-72` against `pipeline.py:116-118`, `:159-177`).
- The skip at step 8 is logged at DEBUG, and steps 9–11 at INFO, with no counter the
  operator can see.
- The portal shows *Active* without `listening`; only `/health` has it.
- A forward Telegram refuses for a protected chat is dropped with a WARNING and nothing in
  the portal, and listening can be switched on for such a chat.
- `resolve_operator` wins over `listener_owner`, and `log_in` does not refuse an account
  that is already someone's listener.
- A draft whose post Telegram refuses for a reason other than the bot's rights stays in
  `converting` for ever, with "Converting…" left in the master channel.

## Sources

- This repo: `backend/app/listener/{runtime,pickups,telethon_mtproto,mtproto,catch_up,channels,connection}.py`,
  `backend/app/telegram/{webhook,updates,client,media,tasks}.py`,
  `backend/app/{review,drafts,master_channel,channels,publishing,publishing_settings,identity,connections,jobs,health,main,config,tick,log,access_requests,models}.py`,
  `backend/app/links/{daraz,merchants,pipeline,drafts,conversion}.py`,
  `backend/app/portal/{listener,master_channel,channels}.py`,
  `portal/src/{Channels,MasterChannel,ListenerConnection,ListenedChannels,ui}.tsx`,
  `backend/tests/{test_preview_retries,test_listened_posts,test_master_channel_auto_publish}.py`,
  `render.yaml`, `backend/.env.example`, `backend/pyproject.toml`, `CONTEXT.md`,
  `docs/adr/0001`–`0009`, `docs/deployment-{render,production,testing}.md`,
  `docs/user-manual.md`, and the earlier notes `docs/research/listener-channels-loading.md`
  and `docs/research/tempchannel1-manual-review-bypass.md`.
- Telethon 1.46.0 as installed in the local dev container:
  `telethon/_updates/messagebox.py`, `telethon/client/{dialogs,updates,users}.py`,
  `telethon/sessions/string.py`, `telethon/network/mtprotostate.py`,
  `telethon/errors/rpcerrorlist.py`, `telethon/events/newmessage.py`.
- Telethon's documentation: <https://docs.telethon.dev/en/stable/concepts/entities.html>,
  <https://docs.telethon.dev/en/stable/quick-references/faq.html>.
- Telegram, all read on 2026-12-06: <https://core.telegram.org/api/updates>,
  <https://core.telegram.org/method/messages.forwardMessages>,
  <https://core.telegram.org/constructor/channel>, <https://core.telegram.org/api/errors>,
  <https://core.telegram.org/bots/api> (setWebhook, getWebhookInfo, WebhookInfo,
  getChatMember, ChatMemberAdministrator, sendMessage, sendPhoto),
  <https://core.telegram.org/bots/faq>.
