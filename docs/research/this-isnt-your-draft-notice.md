# Research: "This isn't your draft." on a draft in the operator's own master channel

Date: 2026-12-06. Status: research note. No code has been changed, nothing was committed,
and no service was started. Production was not observed: no production log, database or
Telegram account was read. What is marked **[code]** was read in this repo, **[docs]** is
quoted from Telegram's documentation (read 2026-12-06, Bot API 10.5), **[inferred]**
follows from those, and **[hypothesis]** is about production and needs one of the checks
below.

This note continues two earlier ones and does not repeat them:
`docs/research/publish-now-button.md` traces Publish now from the press to the published
posts and lists every notice; `docs/research/posts-not-reaching-master-channel.md` traces
a listened post to the master channel. Here the question is only the ownership check.

The bot talks to the Bot API directly over `httpx` (`backend/pyproject.toml:13`); there is
no bot library whose behaviour could differ from Telegram's documentation. Telethon
(`backend/pyproject.toml:16`) is used by the listener only and takes no part in a press.

## Question

The master channel now receives the converted draft (since the Daraz merchant connection
was renewed; before that, listened posts were skipped). Pressing **Publish now** shows
"This isn't your draft." What does it mean, which check produces it, and why would it
happen for a draft in the operator's own master channel?

## Short answer

1. **What it means.** The backend received the press, found the draft, and decided that
   the Telegram account that pressed is not the login account of the operator the draft
   is recorded for. Nothing is wrong with the button, the webhook, the job worker, the
   destination channels or the draft's content: none of those can produce this text.
2. **The one check.** `backend/app/review.py:434`: `if draft.user_id != user_id`, where
   `user_id = resolve_operator(db, press.presser_id)` (`:428`). The notice text is
   `NOT_YOURS` (`:400`). It is the only place the string is emitted.
3. **What is compared with what.** On one side `drafts.user_id`: the operator (`users.id`)
   chosen from the Telegram account that *sent the forward to the bot* when the draft was
   recorded. On the other side the operator whose `login_identities` row holds the
   Telegram user ID in `callback_query.from.id`, provided that ID is on the `allowlist`.
   Being in the channel, being its creator or admin, or being the listener account counts
   for nothing: **where a draft is shown and who owns it are stored separately**, and the
   check never looks at the channel.
4. **Why it can happen in "my own" master channel.** Two families, which the code cannot
   tell apart and production must:
   - **The press came from another account than the portal login** (the listener account,
     a second account in the Telegram app, the person who set the system up versus the
     person who reviews). The draft is the operator's; the presser is not the operator.
   - **The draft belongs to another operator although it sits in this channel.** This
     needs (a) the listener account to be an operator login too, so that its forwards are
     recorded for *that* operator (a real gap, [Defect 1](#defects-found)), and/or
     (b) two operators having registered the same channel as their master channel, which
     nothing prevents ([Defect 2](#defects-found)).
5. **It is every button, not Publish now.** Reject, Retry and Publish anyway go through
   the same line before the action is looked at. The approval mode plays no part.
6. **Three checks split the causes**: the first line of the review summary ("From ‹listened
   channel›" or not), which Telegram account is active in the app, and one query joining
   `drafts` to `login_identities`. See [Triage](#triage).

No definitive root cause can be named from the code. The code does make one thing
certain: the draft's owner and the presser resolved to different operators (or the presser
to none) in the database the webhook's backend uses.

## Where the string is

`grep` for the text with a straight and a typographic apostrophe, and for "not your
draft":

| Place | What it is |
|---|---|
| `backend/app/review.py:400` | `NOT_YOURS = "This isn't your draft."`, the only definition |
| `backend/app/review.py:434-436` | the only use: `if draft.user_id != user_id: … return NOT_YOURS` |
| `backend/tests/test_master_channel_review.py:204-236` | pins it for another operator and for a non-operator member, on Publish now and Reject, in the master channel |
| `backend/tests/test_publish_and_reject.py:153-174` | the same in the operator chat |
| `docs/user-manual.md:455`, `:169-170` | "Only the operator can publish or reject." |

There is no typographic-apostrophe variant and no second emitter. **[code]**

## The path of a press, as far as the check

| # | Step | Where |
|---|---|---|
| 1 | Each button carries `callback_data` `<action>:<draft id>`; Publish now is `publish:<uuid>`. Nothing about the owner or the presser is in it. | `backend/app/review.py:53-54`, `:57-67` |
| 2 | The summary with the buttons is sent to the draft's `review_chat_id`, which is the *owner's* master channel as it was when the draft was first shown. | `backend/app/review.py:187-190`, `:272-275`; `backend/app/master_channel.py:72-80` |
| 3 | Telegram posts a `callback_query` update to `/telegram/webhook`. | `backend/app/telegram/webhook.py:27-47` |
| 4 | `presser_id = int(callback_query["from"]["id"])`. The chat and message are read too but the review path never uses them. | `backend/app/telegram/updates.py:131-143` |
| 5 | Data that is not an access-request action goes to `review.handle_press` → `_act`. | `backend/app/telegram/webhook.py:41-46`; `backend/app/access_requests.py:102-103` |
| 6 | Unknown action or bad UUID → "This draft is no longer available." | `backend/app/review.py:421-427` |
| 7 | `user_id = resolve_operator(db, presser_id)`: the `login_identities.user_id` whose `provider = 'telegram'` and `provider_user_id = str(presser_id)`, **inner-joined to `allowlist`** on the same Telegram ID. `None` for anyone else. | `backend/app/review.py:428`; `backend/app/identity.py:20-33` |
| 8 | The draft row is loaded and locked. Not found → "no longer available". | `backend/app/review.py:430-433` |
| 9 | **`draft.user_id != user_id` → "This isn't your draft."** A presser who resolved to `None` always lands here. | `backend/app/review.py:434-436` |
| 10 | Only after that: status, then the action. | `backend/app/review.py:437-468` |

Two things follow from the order. **[code]**

- The notice proves the draft row exists in the database of the backend the bot's webhook
  points at. A press that reached another deployment's backend (a bot has one webhook,
  `docs/deployment-testing.md:33`) would find no draft and answer "no longer available",
  not this.
- The refusal writes no application log line (`backend/app/review.py:431-436`), and the
  presser's ID is stored nowhere. Only Procrastinate's `answer_button` job keeps the
  notice text (`backend/app/jobs.py:132-135`).

There is no format mismatch between the two sides: the login stores
`str(int(fields["id"]))` (`backend/app/identity.py:84`, `:158-160`), the press is
compared as `str(int(from.id))` (`:23`), and `allowlist.telegram_user_id` is the same
integer (`:31`). **[code]**

## Who is recorded as the draft's owner

`drafts.user_id` is written once, when the forward is recorded
(`backend/app/drafts.py:89-96`; albums `:130-140`), and no code changes it afterwards.
It is chosen in the webhook from the **sender of the private message to the bot**:

```
user_id = await resolve_operator(session, incoming.sender_id)          # webhook.py:58
if user_id is None and (owner := await pickups.listener_owner(...)):   # webhook.py:62
    user_id, operator_chat_id = owner                                  # webhook.py:63
```

| Who sent the forward to the bot | Owner | Shown in |
|---|---|---|
| An operator's login account, by hand | that operator (`webhook.py:58`) | that operator's master channel |
| A listener account that is **not** any operator's login | the operator whose active listener it is, if still allowlisted (`backend/app/listener/pickups.py:311-321`, `:75-81`; `backend/app/listener/connection.py:337-343`) | that operator's master channel |
| A listener account that **is also** an operator's login | **the operator who logs in with it**, not the operator it listens for: line 58 answers first and line 62 is skipped | the master channel of the operator who logs in with it, or held if they have none |

The hand-forward path and the listener path therefore record the same owner in the first
two rows: an operator, never the listener account as such. The third row is where they
part. **[code]**

A draft's master channel is looked up by owner, not the other way round:
`review_chat_id = usable_chat_id(session, draft.user_id)` (`backend/app/review.py:187-190`).

## Every way the two identities can differ

Each row was checked against the code. "New drafts?" says whether the case is compatible
with what is reported: fresh listened drafts arrive, converted, with a Publish now button.

| # | Case | Verdict | New drafts? |
|---|---|---|---|
| A | **Pressed from the listener account** (a spare number, as `docs/user-manual.md:306-310` recommends). It is in `listener_connections`, not `login_identities`, so `resolve_operator` is `None`. | Refused. **[code]** | Yes |
| B | **Pressed from any other account that is not the owner's login**: a second account in the same Telegram app, another admin of the channel, the system owner, the person who set up the portal versus the person who reviews, a test account versus the real one. Another allowlisted operator resolves to *their* `users.id`; anyone else to `None`. | Refused. **[code]**, tested (`test_master_channel_review.py:204-236`) | Yes |
| C | **The listener account is also an operator's login** (operator X), while it listens for operator R. Its forwards become X's drafts (third row above). They are converted with X's Daraz merchant connection and cache (`backend/app/links/conversion.py:190-195`, `:246-256`), take X's approval mode for hand forwards, and are posted in X's master channel. R's login account pressing them is refused; **the listener account's own press is accepted**. | Refused for R. **[code]**; no test covers it | Yes, if X has a usable master channel and a working Daraz connection |
| D | **Two operators registered the same channel as their master channel.** `master_channels.user_id` is unique, `chat_id` is not (`backend/app/models.py:251-254`; `backend/migrations/versions/0021_master_channels.py:23-30`), and `register` only checks the caller's own destination and listened channels (`backend/app/master_channel.py:103-135`). Both operators' login accounts must be admins who can post there (`backend/app/channels.py:140-161`). Each operator's drafts then appear side by side, and each is refused on the other's. | Possible. **[code]**; no test covers it | Yes |
| E | **The owner was taken off the allowlist** after the draft was shown. `resolve_operator` joins `allowlist`, so their own press resolves to `None`. | Refused. **[code]** | **No**: a listened post is skipped at pickup and its forward ignored once the operator is off the allowlist (`pickups.py:75-81`, `:213-215`, `:318-320`), and their portal session stops working (`backend/app/portal/sessions.py:49-73`), so they could not have renewed the Daraz connection. Only fits a removal in the minutes between the draft and the press. |
| F | **Telegram puts something other than the presser's own account in `callback_query.from`** (anonymous admin, channel signature). | Not supported by any primary source; see [Telegram](#telegram-who-is-callback_queryfrom). **[inferred]** | Yes |
| G | **Several login identities per operator, or an operator merged or re-created.** `(provider, provider_user_id)` is unique (`models.py:46`), `log_in` makes exactly one identity per new operator and reuses it at every later login (`identity.py:146-163`), and no code merges, moves or deletes operators or identities. Deleting a `users` row cascades to its drafts (`models.py:91-93`), which would give "no longer available". | Cannot arise through the code; only by editing rows by hand. **[code]** | — |
| H | **Stale drafts**: made before a re-login, a listener reconnect, a master-channel Re-verify or Replace. A re-login returns the same `users.id` (`identity.py:146-153`); reconnecting the listener keeps the operator (`connection.py:302-306`); Re-verify and Replace touch `master_channels` only, and drafts in the old channel "can still be decided there" (`docs/user-manual.md:167-168`). Held drafts are released under the same owner (`master_channel.py:209-241`). | Owner and presser stay equal. Not a cause. **[code]** The one exception is a draft recorded for X during case C: it stays X's after the overlap is removed. | — |
| I | **Operator ID, Telegram user ID and login-identity ID mixed up in the comparison.** Both sides of line 434 are `users.id` values (`models.py:91-93`; `identity.py:21`). | No mix-up. **[code]** | — |
| J | **The press reached another backend or database** than the one that made the draft. | Would answer "no longer available" (`review.py:431-433`). Not a cause of this notice. **[code]** | — |
| K | **A hand forward sent from the listener account's own Telegram app.** Owner is the operator it listens for (logged as `listener forward matched no pickup: taken as forwarded by hand`, `pickups.py:379`). Pressing from that same account is case A. | Refused. **[code]** | Yes |

### Case C in full, because it fits "the draft is in my channel but is not mine"

What the code does when Telegram account B is operator R's listener and also operator X's
login: **[code]**

1. The post is picked up under R: R's listened channels, R's allowlist check, and **R's**
   Daraz connection at the expired-connection skip (`pickups.py:240-251`). This is the
   step that skipped posts until the cookies were pasted again.
2. B forwards the post to the bot. `resolve_operator(B)` is X (`webhook.py:58`).
3. `match_forward(session, X, B, …)` returns `None` at once, silently, because B is not
   *X's* listener (`pickups.py:347-348`). So the draft has `listened_channel_id = NULL`,
   takes X's approval mode for hand forwards (`webhook.py:88-91`), R's pickup keeps
   `matched = 0`, and the listener's copy is never deleted from B's chat with the bot
   (`webhook.py:130-134`).
4. The draft is recorded with `user_id = X` and `operator_chat_id` = B's chat
   (`webhook.py:61`, `:108-117`).
5. Links are converted with **X's** cache and Daraz connection. Without one, every Daraz
   link fails with "Paste your cookies first…" (`conversion.py:253-254`;
   `backend/app/connections.py:32`), and the buttons would be Retry, Publish anyway and
   Reject (`review.py:59-64`), not Publish now.
6. The draft is posted in **X's** master channel, or held with an alert in B's chat with
   the bot if X has none (`review.py:187-194`, `:213-230`).

So case C produces the reported symptom only if X has a usable master channel that the
presser is looking at (X's own channel, or the same channel registered by both, case D)
**and** X has a working Daraz connection or cached links. Whether that is so in
production is unknown. **[hypothesis]** What makes it worth checking is that a single
person with a real and a test account, one of them connected as the listener, reaches
exactly this state by logging the listener account in to the portal after connecting it.

How B became X's login: connecting a listener refuses an account that is already another
operator's login (`connection.py:272-283`), but nothing refuses the reverse order.
Allowlisting (`identity.py:116-124`; `backend/app/cli.py:25-32`;
`backend/app/access_requests.py:128-130`) and `log_in` (`identity.py:136-163`) never look
at `listener_connections`.

## Telegram: who is `callback_query.from`

**[docs]** The Bot API's `CallbackQuery`
(<https://core.telegram.org/bots/api#callbackquery>) has `from`, type `User`,
description "Sender", not optional, and no `sender_chat` or other field that could stand
for the presser. Its note calls the presser "the user": "After the user presses a
callback button, Telegram clients will display a progress bar until you call
answerCallbackQuery."

**[docs]** The update the bot is sent underneath is
`updateBotCallbackQuery … query_id:long user_id:long peer:Peer msg_id:int …`, with
`user_id` described as "ID of the user that pressed the button" and `peer` as "Chat where
the inline keyboard was sent" (<https://core.telegram.org/constructor/updateBotCallbackQuery>).
The user and the chat are separate fields; the user is not replaced by the chat.

**[docs]** Where Telegram does substitute a stand-in sender, it says so, and only for
messages: "the field *from* in such messages will contain the user 777000 for messages
automatically forwarded to the discussion group and the user 1087968824
(@GroupAnonymousBot) for messages from anonymous group administrators", "in non-channel
chats" (<https://core.telegram.org/bots/api-changelog>, Bot API 5.0, "Anonymous Admins").
`Message.from` "may be empty for messages sent to channels" and `author_signature` is the
"Signature of the post author for messages in channels"
(<https://core.telegram.org/bots/api#message>). All of that describes who *sent a
message*. None of it is said of callback queries, anywhere on the Bot API page or its
changelog (both searched for "anonym").

**[docs]** Anonymity is a supergroup right: "chatAdminRights.anonymous is a special admin
right available to supergroup admins that when enabled, hides them from the member list
and forbids them from posting messages directly from their user account"
(<https://core.telegram.org/api/rights>). A master channel must be of type `channel`
(`backend/app/channels.py:149-150`), so the right does not apply to it.

What follows: **[inferred]**

- In a channel every post already appears as the channel; that does not make the presser
  anonymous to the bot. `from` is the pressing account's own user.
- "Sign messages" changes `author_signature` on posts. It has no documented bearing on a
  press.
- The docs are silent rather than explicit about anonymous supergroup admins pressing
  buttons, so "`from` is always the real account" is inferred from that silence and from
  the `user_id` field's description. It was never checked live: the open item in
  `.scratch/master-channel/issues/07-live-check-and-user-manual.md:13`, `:25` is still
  unticked. If the summary were ever shown in a linked discussion group rather than the
  channel, the same reasoning applies.

Case F therefore stays at the bottom of the ranking. One press from the account that the
portal shows as logged in settles it.

## Other buttons, and the approval mode

- **Every review button uses the same check.** `_act` resolves the presser and compares
  owners at lines 428-436, before it branches on Publish now, Publish anyway, Retry or
  Reject (`backend/app/review.py:441-468`). If Publish now says "This isn't your draft.",
  Reject says it too. **[code]** A different result on Reject would contradict the code
  and would be worth reporting.
- **The approval mode is not consulted.** `_act` never reads `drafts.approval_mode`. A
  draft in *Auto-publish when clean* that fell back to review gets the same buttons
  through the same `send_summary` (`review.py:267-275`). A draft that did auto-publish has
  a result line without buttons (`backend/app/publishing.py:209-215`), so there is nothing
  to press. **[code]**
- **Access-request buttons** (Approve, Decline) have their own check against
  `OWNER_TELEGRAM_ID` and their own notice (`backend/app/access_requests.py:117-123`).
  They are not involved.
- **Editing the post** in the master channel has no ownership check at all: Telegram does
  not say who edited (`review.py:471-480`). So "I can edit the draft but not publish it"
  is expected for a non-owner with edit rights and proves nothing about ownership.

## Ranked causes

Ranked for the exact report: a fresh, converted draft with a **Publish now** button, in
the channel the presser regards as their master channel, refused with this notice. The
order of 1 and 2 is a judgement; both are fully supported by the code.

| # | Cause | Why it fits | Confirm or rule out |
|---|---|---|---|
| 1 | **The press comes from an account that is not the owner's portal login** (cases A, B, K): the listener account, a second account in the app, the person who set the system up versus the person who reviews | Needs no defect. The draft is in the right channel under the right operator; only the presser differs. A setup with a spare listener account, or with a test and a real account, puts two accounts on one phone. | Telegram app: which account is active when pressing. Portal: "Logged in as ‹name›" (`portal/src/App.tsx:88`). Press once from that account: "Publishing…" confirms. Query 1 below: the draft's owner resolves to a Telegram ID other than the presser's. The summary's first line reads "From ‹listened channel›". |
| 2 | **The listener account is also an operator's login**, so the draft is that operator's (case C), and is visible to the presser because that operator's master channel is the one being looked at, or the same channel (case D) | The only way a draft that the real operator's listener picked up ends up owned by someone else. Fits a real and a test account that are both allowlisted. Needs the other operator to have a working Daraz connection, or the button would not be Publish now. | Query 2 returns a row. Query 1 shows the draft's owner is not the operator who owns the listener, and `listened_channel_id` is null. **The review summary has no "From ‹listened channel›" line** although the post came from a listened channel (`review.py:360-363`). Query 3: the real operator's recent pickups have `forwarded_message_ids` set and `matched = 0`. The listener account's chat with the bot still holds the forwarded copies. A press from the listener account is accepted (careful: it publishes to *that* operator's destination channels, or answers "Register a destination channel in the portal first."). |
| 3 | **Two operators share the master channel** and the draft pressed is the other operator's own (case D without C): their hand forward or their listener's pickup | Possible because `chat_id` is not unique. Some drafts in the channel would then publish and others would not, depending on whose they are. | Query 4 returns a row. Query 1 run for two drafts gives two owners. |
| 4 | **The owner was removed from the allowlist** between the draft and the press (case E) | Same notice on one's own draft. Almost excluded here: the operator used the portal to renew the Daraz connection, and listened drafts keep arriving. | Query 1: `allowlisted` is false for the owner. The portal answers 401 for them. |
| 5 | **Telegram reports another `from`** than the pressing account (case F) | Would explain a refusal from the right account. No primary source supports it. | Only after 1-4 are excluded by the queries: `getChatMember` for the login account in the master channel (`is_anonymous`), and a press from the login account watched in the logs (see [Triage](#triage), step 4). |

Not causes of this notice (see the table of cases): stale drafts, a re-login, a listener
reconnect, a master-channel Re-verify or Replace, the approval mode, the destination
channels' status, the webhook's registration, another deployment's backend, the job
worker, and the Daraz merchant connection itself. The renewed Daraz connection explains
why drafts started to arrive (`pickups.py:240-251`); it does not decide who owns them.

## Triage

1. **Read the top of the review summary** under the draft, in Telegram.
   - It starts with "From ‹listened channel›" → the forward was matched to a pickup of the
     draft's owner, so the owner is the operator whose listener picked it up. Cause 2 is
     out; go to step 2 (cause 1, or 3).
   - No "From …" line on a post that came from a listened channel → the forward was not
     matched to its owner's pickup: cause 2, or a plain match failure (which keeps the
     right owner and logs a WARNING, `pickups.py:379`). Run queries 1 and 2.
2. **Check the account.** In the Telegram app's account list, note which account is
   active; compare with the portal's "Logged in as". Press from the login account.
   "Publishing…" → cause 1, solved by pressing from that account.
3. **Still refused from the login account** → run query 1 for that draft. It names the
   owner's Telegram ID; compare with the pressing account's numeric ID (shown by
   @userinfobot, `docs/user-manual.md:89-90`). Different → causes 2 or 3, queries 2-4.
   Same and `allowlisted` true → cause 5, the only one left.
4. **For cause 5 only**: the app logs nothing for a refusal, so the presser's ID as
   Telegram sent it can only be seen in the raw update. That needs a log line that does
   not exist today ([Defect 3](#defects-found)), or the bot's `getUpdates` on a test bot
   with no webhook. Not possible on production without a change.

## Read-only queries

Table and column names are from `backend/app/models.py`. Nothing here writes. The draft's
ID is the UUID after `publish:` in the button's callback data; it is easier to list the
waiting drafts and pick by time.

```sql
-- 1. Who owns each waiting draft, which Telegram account may press its buttons,
--    is that account still allowlisted, and is the draft shown in its owner's
--    current master channel?
select d.id, d.status, d.created_at, d.listened_channel_id is not null as matched_pickup,
       u.id as owner, u.display_name,
       li.provider_user_id as may_press_telegram_id,
       a.telegram_user_id is not null as allowlisted,
       d.review_chat_id, mc.chat_id as owners_master_channel
from drafts d
join users u on u.id = d.user_id
left join login_identities li on li.user_id = u.id and li.provider = 'telegram'
left join allowlist a on a.telegram_user_id = li.provider_user_id::bigint
left join master_channels mc on mc.user_id = u.id
where d.status in ('ready', 'publishing', 'converting', 'held')
order by d.created_at desc limit 50;

-- 2. Cause 2: is any listener account also an operator's login? Any row is Defect 1.
--    (Without the status filter of the earlier note: an expired listener that is
--    reconnected is the same account.)
select lc.user_id as listens_for, li.user_id as logs_in_as,
       lc.telegram_user_id, lc.status, lc.connected_at, li.created_at as login_created_at
from listener_connections lc
join login_identities li
  on li.provider = 'telegram' and li.provider_user_id = lc.telegram_user_id::text
where li.user_id <> lc.user_id;

-- 3. Cause 2: forwards that reached the bot but were not matched to their pickup.
--    :op is the operator the listener belongs to.
select chat_id, message_id, picked_up_at, attempted_at, forwarded_message_ids, matched
from listener_pickups
where user_id = :op and attempted_at is not null
order by picked_up_at desc limit 50;

-- 4. Causes 2 and 3: is one channel the master channel of more than one operator?
select chat_id, count(*) as operators, array_agg(user_id) as owners
from master_channels group by chat_id having count(*) > 1;

-- 5. Who can press at all: every operator, their login account, and whether allowlisted.
select u.id, u.display_name, u.created_at, li.provider_user_id,
       a.telegram_user_id is not null as allowlisted
from users u
left join login_identities li on li.user_id = u.id and li.provider = 'telegram'
left join allowlist a on a.telegram_user_id = li.provider_user_id::bigint
order by u.created_at;

-- 6. When the refusals happened (Procrastinate 3.12 keeps finished jobs: the worker is
--    started without delete_jobs, backend/app/jobs.py:250-258). The presser is not stored.
select j.id, j.status, j.args->>'notice' as notice, min(e.at) as first_event
from procrastinate_jobs j
left join procrastinate_events e on e.job_id = j.id
where j.task_name = 'answer_button' and j.args->>'notice' = 'This isn''t your draft.'
group by j.id order by j.id desc limit 20;
```

In case C the conversion ran under the other operator. If query 1 shows an owner other
than the expected operator, `select merchant, status from merchant_connections where
user_id = :owner;` shows whose Daraz connection made the affiliate links, which matters:
those links credit that operator's Daraz account.

Log lines that help (JSON, `backend/app/log.py`): `forward recorded` carries
`operator_id` and `draft_id` (`webhook.py:123-126`), so the owner of each new draft can be
read at the moment it is made; an accepted press logs `publish approved` with the same two
fields (`review.py:448`). A refused press logs nothing from the app; Procrastinate's
`Starting job answer_button[…]` line shows the notice
(`docs/research/publish-now-button.md`, checklist step 7).

## Defects found

Stated plainly; none was changed.

1. **A listener account can become an operator login, and then takes over its own
   forwards.** `_connect` refuses an account that is already another operator's login
   (`backend/app/listener/connection.py:272-283`), with the comment "its forwards to the
   bot are that operator's". The opposite order is unguarded: `allowlist_telegram_user`
   and `log_in` (`backend/app/identity.py:116-124`, `:136-163`) do not look at
   `listener_connections`, and the webhook asks `resolve_operator` before
   `listener_owner` (`backend/app/telegram/webhook.py:58-63`). Effects: drafts recorded
   for the wrong operator, converted with the wrong operator's affiliate account, shown in
   the wrong master channel, unmatched pickups, undeleted listener copies, and "This isn't
   your draft." for the operator who expected them. A fix belongs in one or both of:
   `identity.log_in` (refuse, or the access-request approval and CLI allowlisting, an
   account that is another operator's listener, mirroring `_connect`), and the routing at
   `webhook.py:58-63` (decide by a matching pickup before deciding by login). Which one is
   a product decision: ADR-0004 and ADR-0005 do not say what an account that is both
   should be.
2. **One channel can be the master channel of two operators.** `master_channels.chat_id`
   has no uniqueness (`backend/app/models.py:254`;
   `backend/migrations/versions/0021_master_channels.py:30`) and `register` does not look
   at other operators' rows (`backend/app/master_channel.py:103-135`). `CONTEXT.md` says
   the master channel is "the operator's own private" channel. A fix belongs in
   `master_channel.register` (refuse a channel that is another operator's master channel)
   with a unique constraint written on the `migration` branch
   (`docs/branching.md`). The same question exists for destination channels
   (`models.py:229`: unique per operator and chat only).
3. **A refused press leaves no trace of who pressed** (`backend/app/review.py:431-436`).
   Already listed in `docs/research/publish-now-button.md` ("worth a ticket", items 2 and
   3); it is why this report cannot be answered from logs. One INFO line with the
   presser's Telegram ID, whether it resolved to an operator, and the draft's owner would
   turn the whole triage above into one lookup.
4. **The notice says the same thing to a stranger, to the operator's own listener
   account, to another operator and to a de-allowlisted owner** (same lines). The wording
   reads as "another operator's draft" in all four.

## What could not be verified

1. **Which account pressed, and which operator owns the draft.** Everything in
   [Ranked causes](#ranked-causes) is a hypothesis until query 1 is run and the pressing
   account is checked.
2. **Whether the listener account in production is also an operator login**, whether two
   `users` rows exist, and whether two operators share a master channel. Queries 2, 4, 5.
3. **That Telegram reports the pressing account's own ID for a button under a channel
   post in every case.** The documentation describes `from` as the sender and `user_id`
   as "the user that pressed the button", with no exception, and documents stand-in
   senders for messages only. No sentence states it for channels or for anonymous admins,
   and the repo's live check for it is still open.
4. **Whether an inline keyboard is kept on the copy of a channel post in a linked
   discussion group**, and so whether a press could come from there. Not found in a
   primary source; it would not change who `from` is.
5. **That finished Procrastinate jobs are still in the table** for query 6. The worker
   keeps them by default (`procrastinate/jobs.py`, `DeleteJobCondition.NEVER`, read in
   `backend/.venv`); whether anything prunes them in production was not checked.

## Sources

- This repo: `backend/app/review.py`, `backend/app/telegram/{webhook,updates,tasks}.py`,
  `backend/app/{identity,drafts,master_channel,channels,publishing,access_requests,jobs,cli,models,connections}.py`,
  `backend/app/listener/{pickups,connection}.py`, `backend/app/links/conversion.py`,
  `backend/app/portal/{api,sessions,master_channel}.py`,
  `backend/migrations/versions/{0001_walking_skeleton,0021_master_channels}.py`,
  `backend/tests/{test_master_channel_review,test_publish_and_reject,review_helpers}.py`,
  `backend/pyproject.toml`, `portal/src/App.tsx`, `CONTEXT.md`,
  `docs/adr/0003`–`0006`, `docs/user-manual.md`, `docs/deployment-testing.md`,
  `.scratch/master-channel/issues/{03,07}-*.md`, and the earlier notes
  `docs/research/publish-now-button.md` and
  `docs/research/posts-not-reaching-master-channel.md`.
- Procrastinate 3.12.0 as installed in `backend/.venv` (`procrastinate/{worker,jobs}.py`,
  `procrastinate/sql/schema.sql`).
- Telegram, all read on 2026-12-06:
  <https://core.telegram.org/bots/api> (CallbackQuery, answerCallbackQuery, Message,
  Update, ChatMemberAdministrator),
  <https://core.telegram.org/bots/api-changelog> (Bot API 5.0, "Anonymous Admins"),
  <https://core.telegram.org/api/bots/buttons>,
  <https://core.telegram.org/constructor/updateBotCallbackQuery>,
  <https://core.telegram.org/constructor/chatAdminRights>,
  <https://core.telegram.org/api/rights>.
