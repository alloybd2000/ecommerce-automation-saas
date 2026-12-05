# Research: changing a channel's Approval mode from the bot

Date: 2026-12-05. Status: research note. No code has been changed.

## Question

An operator sends the bot a channel name, @username or numeric ID plus one word, "Auto" or
"Manual", and the bot switches that channel's **Approval mode** between *Manual* and
*Auto-publish when clean*. Should this go into the existing shared bot
(`TELEGRAM_BOT_USERNAME`, the "EcommerceHelperBot"), or into a separate bot built for it?

## Short answer

**Add it to the existing bot.** A second bot gains nothing that matters here and costs a
lot:

1. ADR-0003 settled on **one bot owned by the system**. Operators already link to it
   through the Login Widget (ADR-0004), and it is their **Operator chat** (CONTEXT.md:21-23).
   A second bot needs its own token, webhook route, secret, set-webhook step and `/start`
   by every operator. It also can't edit the review messages the first bot sent
   ([features: bot-to-bot](https://core.telegram.org/bots/features); bots don't see
   other bots' messages, [FAQ](https://core.telegram.org/bots/faq)).
2. Everything the command needs already runs in the webhook: secret check, operator
   resolution, per-operator scoping, the jobs queue for replies, and the rate limiter.
   Plain text is easy to tell apart from a forward: forwards carry `forward_origin` and
   `forward_date` (`backend/app/telegram/updates.py:163-164`). Today the webhook drops
   plain text (`backend/app/telegram/webhook.py:64-66`), so nothing existing changes
   meaning.
3. The one real cost is a new branch in the webhook for non-forward text and one for a new
   callback prefix. Both are small and testable with `FakeTelegram`.
4. **Recommended UX:** a `/mode` command that lists the operator's listened channels as
   inline buttons, each showing its current mode. Tapping a button toggles the mode. The
   typed form `<channel> Auto|Manual` is still accepted as a shortcut. Buttons avoid typos
   and the `-100…` ID confusion, and `mode:<chat_id>:<a|m>` fits easily in the 64-byte
   `callback_data` limit ([api#inlinekeyboardbutton](https://core.telegram.org/bots/api#inlinekeyboardbutton)).
5. The portal already offers this toggle (`portal/src/ListenedChannels.tsx:133-139`;
   `PUT /api/listener/channels/{chat_id}`, `backend/app/portal/listener.py:164-178`). The
   bot command is a convenience on top of it, not a new capability.

## Current state

**Where Approval mode lives.**
- Each **Listened channel** has its own mode, and **Publishing settings** has one more,
  for posts forwarded by hand (CONTEXT.md:33-34, 78-80, 101).
- The listened channel's mode is `ListenedChannel.approval_mode`, default `"manual"`
  (`backend/app/models.py:356-377`). The table is unique on `(user_id, chat_id)`, and
  `chat_id` is the Bot API chat ID, stored with `title` and `username` (models.py:362, 368-372).
- The hand-forward mode is `PublishingSettings.manual_forward_approval_mode`
  (models.py:433).
- The enum is `ApprovalMode.MANUAL` / `AUTO_WHEN_CLEAN` (`backend/app/publishing_settings.py:16-19`).

**When the mode is read.**
- `publishing_settings.approval_mode_for` returns the listened channel's mode, or the
  hand-forward mode when the draft has no listened channel (publishing_settings.py:76-89).
- The webhook calls it when it records a draft (webhook.py:83-85). A mode change
  therefore doesn't affect drafts already recorded (ticket 08,
  `.scratch/sprint-2/issues/08-approval-modes-and-auto-publish.md`, "Changing a mode later
  doesn't change drafts already recorded").
- The auto-publish limit still applies to auto drafts (ticket 09;
  publishing_settings.py:97-118).

**Existing ways to change it.**
- `app/listener/channels.py:145-199`: `update_channel(db, listener, user_id, chat_id,
  approval_mode=...)`. It first reads the listener account's chats live over MTProto
  (`_account_chats`, channels.py:64-79). It raises `ListenerUnavailable`, `LoginRefused`
  or `TelegramUnreachable` when the **Listener connection** is down, and `IsDestination`
  or `ChannelNotFound` (channels.py:26-40, 154-163).
- `publishing_settings.update(..., manual_forward_approval_mode=...)` changes the
  hand-forward mode (publishing_settings.py:51-73).
- `listener.refresh_channels` reloads only which chats are listened to (runtime.py:105-108).
  The mode is read from the database for each draft, so a mode-only change needs no
  listener refresh.

**What the bot does today.**
- **Button presses:** the webhook checks the secret (webhook.py:32-34). It sends access
  presses to `access_requests.handle_press` and every other press to
  `review.handle_press` (webhook.py:37-46).
  - Access callback data is `approve|decline:<telegram id>` (access_requests.py:84-104).
  - Review callback data is `<action>:<draft uuid>` (review.py:49-50). Review rejects
    unknown actions and checks that the presser owns the draft (review.py:331-345).
- **Private messages:**
  - Only private-chat messages are handled (updates.py:146-160).
  - The sender is resolved through `identity.resolve_operator`, which needs a login
    identity and an allowlist entry (identity.py:27-33). If that fails, the webhook tries
    `pickups.listener_owner`, which maps the operator's listener account to the operator
    (pickups.py:261-271; webhook.py:52-57).
  - Strangers get no reply (webhook.py:58-61). Non-forwards are ignored (webhook.py:64-66).
- **Webhook settings:** `allowed_updates` is `["message", "callback_query"]`
  (`backend/app/telegram/client.py:187-195`), so no change is needed. The client has no
  `setMyCommands` call yet.
- **Rate limits:** one in-memory limiter covers the whole shared bot
  (`backend/app/telegram/rate_limit.py:1-8`).
- **User manual:** says "the bot doesn't reply to `/start`" and that typed messages and
  commands are ignored (`docs/user-manual.md:139-154`). It would need updating.
- **Configuration:** one token, one webhook secret, one username (`backend/app/config.py:13-17`;
  `backend/.env.example:3-5, 28-29`). The one-shot `telegram-webhook` service in
  `backend/compose.prod.yml:126-142` sets that single webhook.

## Options compared

| | A. Same bot, typed `<channel> Auto` | B. Same bot, `/mode` + inline buttons (plus typed shortcut) | C. Separate dedicated bot |
|---|---|---|---|
| Identity and authorization | Reuse `resolve_operator` | Reuse `resolve_operator` | Reuse it by Telegram user ID, but the operator must `/start` bot 2 first. A bot can't start a chat with a user (features: deep linking, `/start`) |
| Webhook and deploy | One new branch in `webhook.py` | One text branch and one callback prefix | New token, secret, route, `set-webhook` for 2 bots, compose and Render env (ADR-0002) |
| Typos and ambiguity | High: title, `@name` or `-100…` ID; private master channels have no username | None for buttons (exact `chat_id`) | Same as A or B |
| Discoverability | Needs help text | `/mode` in the command menu via `setMyCommands` | Operators must find and start a second bot |
| Operator chat context | Same chat as previews and alerts | Same | Split across two chats; can't touch bot 1's messages |
| Rate-limit budget | Shared ~30 msg/s ([FAQ](https://core.telegram.org/bots/faq#my-bot-is-hitting-limits-how-do-i-avoid-this)); a reply is negligible | Same | Separate budget (gain is negligible) |
| Fits ADRs | Yes (ADR-0003) | Yes | Works against ADR-0003's one-bot reasoning |
| Isolation / blast radius | Bug in parsing could affect forwards only if forward detection changes | Same | Fully isolated, the only real advantage |

## Recommended design sketch (option B)

**Messages.**
- `/mode` with no argument: the bot replies "Approval mode per listened channel. Tap to
  switch." It shows one button row per listened channel (`listening = true`, owned by the
  operator), labelled `‹title› · Manual` or `‹title› · Auto`. A final row covers
  "Your forwards · Manual|Auto" (the Publishing settings mode).
- Typed shortcut: `/mode <channel> auto|manual`. A bare `<channel> Auto|Manual` also
  works, case-insensitive, with the last word as the mode. `<channel>` can be `@username`,
  a numeric chat ID (accept `-100123…` and also `123…`, retried with `-100`), or an exact
  title (case-insensitive). Anything else gets the help text.

**Parsing.**
- Do it in a new module, e.g. `app/bot_commands.py`, so `webhook.py` stays a thin
  dispatcher.
- Only after `is_forward(...)` is false (updates.py:163-164).
- Only for senders resolved by `resolve_operator`, never via `listener_owner`. A
  listener account (possibly a spare one, ADR-0005) must not be able to change settings.

**Authorization.**
- Look up `ListenedChannel` rows only `WHERE user_id = <operator>`. This uses the same
  scoping as `approval_mode_for` (publishing_settings.py:82-86), so one operator can't
  name another's channel. Unknown or not-owned channels get the same "not one of your
  listened channels" reply.
- Button presses re-resolve the presser and re-check ownership, as review does
  (review.py:340-348).

**Which function to call (in-process, not HTTP).**
- Recommended: a new narrow service function, e.g.
  `listener.channels.set_approval_mode(db, user_id, chat_id, mode)`. It updates the stored
  row only. It raises `ChannelNotFound` if the operator has no row, and `IsDestination` as
  a guard.
- This avoids `update_channel`'s live MTProto read (channels.py:157), so the command still
  works while the listener connection is expired or reconnecting. The portal can keep
  using `update_channel`.
- If the team prefers a single path, call `update_channel(..., approval_mode=mode)` and
  map its listener errors to a reply such as "Reconnect your listener in the portal
  first."
- For "Your forwards": `publishing_settings.update(..., manual_forward_approval_mode=mode)`.

**Callback data.**
- Format: `mode:<chat_id>:a|m`, or `mode:fwd:a|m` for "Your forwards". At most about 25
  bytes, within 64 ([api#inlinekeyboardbutton](https://core.telegram.org/bots/api#inlinekeyboardbutton)).
- Add a `bot_commands.is_mode_press` branch before the review fallback in webhook.py:40-45.
  Otherwise `review._act` answers "gone" for it.

**Replies.**
- Send them through the jobs queue, like every other bot message (`app/jobs.py` `defer_*`).
  The webhook stays fast (webhook.py:31), and replies are retried and rate-limited.
- After a button press, edit the list message in place (the existing `defer_edit_message`
  pattern; access_requests.py:113-115) and answer the callback.
- Confirmation: "‹title›: Auto-publish when clean. New posts from it publish without
  review when clean (up to N/h). Drafts already waiting keep their mode."

**Error cases.**
- No listened channels: "You aren't listening to any channels. Set them up in the portal."
- Channel left (`listening = false`): either refuse or still allow it, with a note.
  Decide this (see open questions).
- Ambiguous title (two rows match): list both as buttons.
- Destination channel named: "That's a destination channel; approval mode applies to
  listened channels."
- Unknown word (not auto or manual): help text.

**Command menu.**
- `setMyCommands` with `[{command: "mode", description: "Approval mode per listened channel"}]`.
  The command must be lowercase, 1-32 characters ([api#botcommand](https://core.telegram.org/bots/api#botcommand)).
- Scope: `BotCommandScopeAllPrivateChats` (strangers would see it, but the bot still
  ignores them), or `BotCommandScopeChat` per operator on login or allowlisting
  ([api#botcommandscope](https://core.telegram.org/bots/api#botcommandscope)).
- Add a `set-commands` CLI step next to `set-webhook` (`backend/app/cli.py:63`), or run it
  inside `set-webhook`.

**Testing** (repo style: webhook updates in, `FakeTelegram` calls out;
`backend/tests/fake_telegram.py:53-157`, `backend/tests/test_telegram_webhook.py`):
- `/mode` lists only the operator's listened channels with their modes.
- Pressing a button flips the mode, and the next listened draft records it (assert as in
  `tests/test_auto_publish.py`).
- Typed `@name auto`, `-100… manual`, a bare ID and a title all work. A typo gets help.
- A second operator naming the first operator's channel gets "not yours", and nothing
  changes.
- A stranger gets no reply. A listener account's text is ignored.
- Forwards with text "Auto" still become drafts.
- A press with forged `callback_data` for another operator's chat is refused.
- Works while the listener connection is expired (if the narrow function is used).

## Open questions for the user

1. **Which channel?** Approval mode exists only on **Listened channels** (master channels
   being listened to) and on "your forwards". **Destination channels** have no Approval
   mode. Do you mean listened channels? If you meant destination channels, that would be
   a new per-destination setting that the domain doesn't have (CONTEXT.md:93-101).
2. Should the bot be able to switch the **hand-forward** mode too (the "Your forwards"
   row)?
3. Should the bot accept a channel that isn't listened to yet, or has been left? The
   recommendation is to allow listened ones only, because switching listening on needs
   MTProto (channels.py:164-172).
4. Do you want the free-text form without `/mode` (`<channel> Auto`)? It is easy to parse,
   but any plain text becomes potentially meaningful. `/mode …` alone is stricter.
5. ADR or not? This is not hard to reverse and stays within ADR-0003, so a full ADR seems
   unnecessary. The user manual (B2 table, docs/user-manual.md:139-154) and
   a `.scratch/` ticket should note that "the bot now answers `/mode`". If option C
   were chosen, it would need an ADR amending ADR-0003.

## Sources

Repo:
- `CONTEXT.md` (lines 21-23, 25-34, 78-80, 87-101)
- `docs/adr/0001-forward-to-bot-ingestion.md`, `0002-render-free-tier-hosting.md`,
  `0003-one-shared-bot-multi-tenant-ready.md`, `0004-telegram-login-as-identity.md`,
  `0005-listener-connection-forwards-to-the-bot.md`
- `docs/ecommerce-automation-saas-brief.md` (§3.1 Approval mode, lines 107-110)
- `docs/user-manual.md` (lines 133-156)
- `.scratch/sprint-2/issues/08-approval-modes-and-auto-publish.md`, `09-auto-publish-limit.md`
- Backend:
  - `backend/app/telegram/webhook.py:26-121`
  - `backend/app/telegram/updates.py:146-164`
  - `backend/app/telegram/client.py:180-195`
  - `backend/app/telegram/rate_limit.py:1-8`
  - `backend/app/publishing_settings.py:16-89`
  - `backend/app/listener/channels.py:26-199`
  - `backend/app/listener/runtime.py:105-108`
  - `backend/app/listener/pickups.py:261-271`
  - `backend/app/identity.py:27-33`
  - `backend/app/review.py:49-50, 324-345`
  - `backend/app/access_requests.py:84-115`
  - `backend/app/models.py:356-377, 425-440`
  - `backend/app/portal/listener.py:157-190`
  - `backend/app/config.py:13-17`
  - `backend/.env.example:3-5, 28-29`
  - `backend/compose.prod.yml:126-142`
- Portal: `portal/src/ListenedChannels.tsx:133-139`, `portal/src/PublishingSettings.tsx:82`
- Tests: `backend/tests/fake_telegram.py`, `backend/tests/test_telegram_webhook.py`

Telegram:
- https://core.telegram.org/bots/api#setwebhook (secret_token; no getUpdates while a webhook is set)
- https://core.telegram.org/bots/api#inlinekeyboardbutton (`callback_data` 1-64 bytes)
- https://core.telegram.org/bots/api#botcommand, #setmycommands (at most 100 commands), #botcommandscope (7 scopes)
- https://core.telegram.org/bots/api#messageorigin (forward_origin types)
- https://core.telegram.org/bots/features#commands, #inline-keyboards, #privacy-mode (all private-chat messages are delivered), #deep-linking, #telegram-login-widget (one bot + domain via /setdomain), bot-to-bot section
- https://core.telegram.org/bots/faq#my-bot-is-hitting-limits-how-do-i-avoid-this (about 1 msg/s per chat, about 30 msg/s overall); same FAQ: bots don't see other bots' messages
- https://core.telegram.org/bots/webhooks (ports 443/80/88/8443; says nothing about several bots on one server)
