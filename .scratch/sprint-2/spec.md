# Spec: Sprint 2 — Listened channels and auto-publish

Status: ready-for-agent

## Problem Statement

Sprint 1 removed the manual link work: the operator forwards a deal post, and the bot hands back a draft with their affiliate links. But someone still has to watch every master channel, spot each Daraz deal, forward it, and then press Publish on every draft. Deals are time-sensitive and the master channels post around the clock, so deals the operator doesn't see in time are lost, and the ones they catch still wait for a tap. Most drafts from a well-run master channel need no human judgement at all.

## Solution

The operator connects their own Telegram account in the portal as a **listener connection** and switches listening on for the master channels it has already joined. From then on, every post in a listened channel that carries a link of an enabled merchant is forwarded by that account to the bot automatically, and the existing pipeline turns it into a draft (ADR-0005).

Every listened channel has an **approval mode**: *Manual* (as today) or *Auto-publish when clean*. A clean draft from an auto channel publishes at once and leaves only a short **result line** in the operator chat. A draft with failed links, or one over the operator's **auto-publish limit** (200 per hour by default), falls back to manual review with the usual buttons. Posts the operator forwards by hand have their own approval mode in publishing settings. Every mode defaults to Manual, so nothing is published automatically until the operator chooses it.

The web service moves to a paid, always-on Render plan, and the listener runs inside it (ADR-0002 note, ADR-0005).

## User Stories

### Listener connection

1. As an operator, I want to connect my Telegram account in the portal with my phone number, the login code Telegram sends me, and my 2FA password if I have one, so that the system can read the master channels I'm in.
2. As an operator, I want the portal to recommend a spare Telegram account and explain the ban risk before I connect, so that I can choose knowingly.
3. As an operator, I want my listener session stored encrypted and never shown back to me, so that a leak of the portal or database does not hand over my Telegram account.
4. As an operator, I want to see my listener connection's status (Active / Expired / Not connected), the account it is, and when it last received a post, so that I know listening works.
5. As an operator, I want to disconnect, which logs the session out of Telegram and wipes it, so that the system can no longer use my account.
6. As an operator, I want one alert in the operator chat when my listener session stops working (logged out, revoked, account limited), and "Reconnect" in the portal, so that I can fix it quickly.
7. As an operator, I want short network drops to reconnect on their own without alerting me, so that alerts mean something.

### Listened channels

8. As an operator, I want the portal to list the channels and groups my connected account has joined, so that I can choose which to listen to.
9. As an operator, I want every channel to start with listening off, so that connecting my personal account never forwards my private chats.
10. As an operator, I want to switch listening on or off per channel, so that I control which master channels feed the system.
11. As an operator, I want to refresh the list after joining a new channel in Telegram, so that I can listen to it.
12. As an operator, I want my own destination channels excluded from the list, so that auto-publish can never feed on its own output.
13. As an operator, I want each listened channel to keep working after its title or @username changes, so that renames don't silently stop listening.

### Picking up posts

14. As an operator, I want only posts with a link of a merchant I've enabled (in text, behind text, or in a button) forwarded to the bot, so that chatter, polls and other shops' deals don't create drafts.
15. As an operator, I want an album forwarded whole when any of its parts has a merchant link, so that it becomes one draft as it does when I forward it.
16. As an operator, I want the listener's forwards removed from the operator chat once the bot has them, so that the chat only shows what needs me.
17. As an operator, I want posts from listened channels to follow that channel's approval mode, and posts I forward by hand to follow the manual-forward mode, even when the listener is my own account, so that the right rule applies.
18. As an operator, I want posts that appeared while the listener was down for a short time (a redeploy) still picked up, so that a deploy doesn't lose deals.
19. As an operator, I want posts older than the catch-up window (30 minutes by default, adjustable) skipped after a longer outage, with one line telling me how many were skipped, so that stale deals don't flood my channels or my review.
20. As an operator, I want listened posts that only have links of a merchant whose connection has expired skipped and counted rather than turned into failed drafts, and to be told the count once I reconnect, so that an expired Daraz session doesn't bury me in drafts.
21. As an operator, I want my manual forwards to work as before while a merchant connection has expired, so that I can still choose to publish with clean URLs.

### Approval modes and auto-publish

22. As an operator, I want to set each listened channel to Manual or Auto-publish when clean, so that I trust only the channels that earned it.
23. As an operator, I want a separate approval mode for posts I forward by hand, so that a deliberate forward can go out without a second tap.
24. As an operator, I want a clean draft in auto mode published to all my destination channels without waiting, so that deals go out while they're fresh.
25. As an operator, I want a draft with failed links in auto mode to fall back to the normal review (Retry / Publish anyway / Reject), so that auto-publish never publishes links that earn nothing.
26. As an operator, I want an auto-published draft to leave only a result line ("✅ Auto-published ‹first line› from ‹channel› → 3/3 channels"), so that my chat isn't flooded with previews.
27. As an operator, I want an auto-published draft that failed or only partly reached my channels to show the full preview and result, so that problems are as visible as with manual drafts.
28. As an operator, I want a draft waiting for review to say which listened channel it came from, so that I can judge the source.

### Auto-publish limit

29. As an operator, I want at most 200 drafts per rolling hour auto-published (adjustable, or switched off), so that a runaway or hacked master channel can't flood my channels.
30. As an operator, I want drafts over the limit to fall back to manual review with the note "Auto-publish limit reached (200/h)", so that nothing is lost and I decide.

### Multi-operator safety

31. As an operator, I want my listener connection, listened channels and modes visible and usable only by me, so that other operators can't see what I listen to.
32. As an operator, I want a forward from another operator's listener account never to become my draft, so that listeners can't cross operators.
33. As an operator, I want two operators listening to the same master channel to each get their own drafts, so that listening is independent per operator.

### Operations

34. As the system owner, I want the web service always on (paid plan) with the listener running inside it under a supervisor that restarts it if it crashes, so that listening doesn't stop silently.
35. As the system owner, I want `/health` to include each operator's listener connection status, so that I can see whether listening works.
36. As the system owner, I want structured logs for every picked-up, skipped and forwarded post with the operator ID, the listened channel and the message ID, so that I can trace a post from the master channel to the destination channel.

## Implementation Decisions

### Architecture (ADR-0002 note, ADR-0005)

- **Always on.** The web service moves to a paid Render plan (`render.yaml` `plan: starter`). The listener runs in the same process as FastAPI and the job runner, as a supervised asyncio task. It is a separate module with a narrow interface (start, stop, reload an operator's connection, list an account's dialogs), so that moving it to a background worker later is a deploy change.
- **Telethon**, one `TelegramClient` per active listener connection, using `StringSession`. A system-wide application ID and hash (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH`) are server configuration.
- **The listener only watches, filters and forwards.** It forwards matching posts from the operator's account into its private chat with the bot (Telethon `forward_messages`, an album as one grouped forward). Drafts, conversion, review and publishing are the existing pipeline.

### Modules

- **Listener connection** (new, like merchant connections): the portal login flow is *send code → verify code → (2FA password)*. The pending login state (phone code hash) is kept server-side between steps and expires. Credentials go into the credential vault. The status is active / expired / disconnected, with last error, last post received at, the account's Telegram user ID and display name. Expiry is detected from Telethon's auth errors (`AuthKeyUnregistered`, `SessionRevoked`, `UserDeactivated`, `AuthKeyDuplicated`…) and handled through the same "one atomic Active → Expired step, one alert" pattern as merchant connections (sprint 1 ticket 10). Disconnecting calls `log_out()` and then wipes the session.
- **Listened channels**: lists the account's dialogs that are channels or groups, without the operator's destination channels (by chat ID). It stores chat ID, cached title and username, listening on/off (default off), approval mode (default manual), and the last seen message ID for catch-up.
- **Listener (runtime)**: on startup and whenever an operator's connection or listened channels change, it (re)starts that operator's client with handlers for new messages and albums in listened channels only. For each post:
  1. Ignore it if it was posted by the bot itself.
  2. Use the merchant adapters' `matches()` over text URLs, text-link entities and URL buttons (all parts of an album) for the operator's enabled merchants. No match → skip silently.
  3. If every matched link belongs to merchants whose connection is expired → skip, and count it on that merchant connection.
  4. Record a **listener pickup** `(user_id, master chat ID, message ID(s), listened channel)`, then forward, then advance the channel's last seen message ID.
- **Catch-up**: when a client starts, for each listened channel it fetches messages after the last seen message ID, skips those older than the catch-up window (default 30 min) and counts them, and processes the rest as above, in order. If anything was skipped, one operator chat line: "Listener was offline ‹duration›; skipped N posts older than 30 min."
- **Webhook routing**: a forward's sender is resolved to an operator either as their login identity (today) or as the Telegram user ID of an active listener connection. A forward whose `forward_origin` chat and message ID match a listener pickup of that operator is a *listened* forward: the draft records its listened channel and takes its approval mode. Any other forward is a *manual* forward and takes the manual-forward mode from publishing settings. A pickup is matched at most once. After the webhook has stored a listened forward, a job deletes the forwarded message from the listener account's chat with the bot (Telethon `delete_messages`, for the listener's side only). A failed delete is logged, not retried.
- **Approval**: a draft carries its approval mode (fixed when it is recorded). When conversion finishes, a draft that is clean, in auto mode and under the auto-publish limit goes straight to publishing, with no preview. Otherwise it gets today's preview and review summary; a draft that fell back for being over the limit has the note in its summary. A preview of a listened draft names its listened channel.
- **Result line**: an auto-published draft that reaches every destination channel sends one line: "✅ Auto-published ‹first line of text, ≤60 chars› from ‹listened channel› → n/n channels". A partial or failed result sends the preview plus today's result summary instead (no review buttons, since the draft is finished).
- **Auto-publish limit**: counted from the moment a draft starts auto-publishing, per operator, over a rolling hour, against the setting (default 200, empty means no limit). Concurrency: the check-and-count is done under a per-operator row lock, so two drafts can't both take the last slot.
- **Skipped while expired**: each merchant connection counts listened posts skipped while it was expired. When it next becomes Active, the count is sent as one line ("Skipped 37 Daraz posts from listened channels while disconnected.") and reset.

### Data model (additions; every operator-owned table carries `user_id`)

- **listener_connections**: user (unique), encrypted session, Telegram account ID (unique among active connections) and display name, status, last error, expired at, alerted at, last post at, created/updated at.
- **listened_channels**: user, chat ID (unique per user), title, username, listening (bool, default false), approval mode (`manual` / `auto_when_clean`, default `manual`), last seen message ID, updated at.
- **listener_pickups**: user, master chat ID, message ID, listened channel, picked up at, matched draft (nullable). Unique on (user, master chat ID, message ID). Pruned after 24 h.
- **publishing_settings** (sprint 1 ticket 11), plus: manual-forward approval mode (default `manual`), catch-up window in minutes (default 30), auto-publish limit per hour (default 200, nullable = no limit). If ticket 11 has not landed, ticket 07 creates the table with these fields only.
- **drafts**, plus: approval mode, listened channel (nullable).
- **auto_publish_events**: user, at. One row per draft that started auto-publishing; drafts are deleted when finished, so the rolling-hour count lives here. Pruned after one hour.
- **merchant_connections**, plus: listened posts skipped while expired (int).

### Draft status

Unchanged, except that a draft in auto mode goes `converting → publishing` directly when it is clean and under the limit. Fallbacks go `converting → ready` as today.

### Portal

- New **Listener** page: connect (phone → code → 2FA), status, disconnect; the list of channels with a listening switch and an approval mode selector each; refresh.
- **Publishing settings** gain: approval mode for manual forwards, catch-up window, auto-publish limit.

## Testing Decisions

- **Same seams as sprint 1.** Seam 1 (the backend's HTTP edges against a real Postgres, fake Telegram Bot API and fake Daraz) covers everything from the webhook onwards: listened vs manual forwards, routing a listener account's forward to its operator, approval modes, result lines, fallbacks, the limit, skipped-while-expired lines, and multi-operator isolation.
- **New seam: the MTProto client.** The listener talks to Telegram through one narrow interface (log in, list dialogs, subscribe to new messages, fetch history after an ID, forward, delete, log out). Tests use a **fake MTProto client** behind that interface: it emits posts, records forwards, and raises auth errors on demand. A forward recorded by the fake is turned into the webhook update the Bot API would send, so a test runs master channel post → forward → webhook → draft → publish end to end. Scenarios include at least:
  - post with a Daraz link in a listened channel → forwarded → draft → (manual) preview with the listened channel named;
  - post without a merchant link, or in a channel with listening off, or by the bot itself → nothing forwarded;
  - album with a Daraz link in one part → one grouped forward → one draft;
  - auto channel, clean → published, result line only, no preview; auto, failed link → preview with Retry/Publish anyway/Reject; auto, partial delivery → preview with result;
  - manual forward from the same account as the listener → manual-forward mode applies;
  - 201st auto draft within an hour → falls back with the note; with no limit → publishes;
  - restart after 10 min down → missed posts picked up; after 2 h down → only posts newer than 30 min picked up, one skipped-count line;
  - Daraz connection expired → listened Daraz posts skipped, no drafts; reconnect → one count line; manual forward while expired → failed-link draft as today;
  - listener session revoked → one alert, status Expired, client stopped; reconnect → listening resumes;
  - operator 2's listener forward never becomes operator 1's draft; two operators listening to the same channel each get a draft;
  - the forward is deleted from the listener's chat after the webhook stored it.
- **Not tested automatically**: real Telethon against Telegram, and the portal UI. The manual live check is in ticket 09.

## Out of Scope

- **Duplicate check across listened channels** (deferred, see Further Notes).
- Routing a listened channel to chosen destination channels (all drafts go to all destination channels).
- Keyword, price or discount filters.
- Mirroring master channel edits and deletes (into drafts or published posts).
- Expanding generic shorteners (bit.ly…) to recognize merchant links, in the listener or the pipeline.
- Joining channels from the portal (the operator joins in Telegram).
- Channels with "Restrict saving content" (cannot be forwarded).
- A cancel window before auto-publish, scheduling, History, editing published posts.
- A separate background worker for the listener.
- Cartup, WhatsApp, billing, open sign-up.

## Further Notes

- **Deferred: duplicate check (decided 2026-12-03 to skip for now).** If duplicates become a problem: for listened posts only, drop a post when *every* merchant product key in it was published, or is in a draft waiting for review, for this operator within a window (default 24 h, a setting). Manual forwards are never checked (re-forwards stay deliberate). Product keys are known only after short links are expanded, so the check belongs in the pipeline after link detection and before conversion, not in the listener.
- **Prerequisites from sprint 1**: ticket 11 (publishing settings, enabled merchants) and ticket 12 (deploy). Sprint 2 tickets say where they depend on them.
- **Telegram limits**: forwarding from a user account is subject to `FloodWait`. The listener waits for it and retries; a FloodWait over 5 minutes is logged as an error. Bursts are rare at deal-channel volumes, but a long catch-up is throttled by the same rule.
- **Telegram login codes**: Telegram refuses a login code that was sent to another chat, but a code typed into our portal is fine. Accounts with 2FA need the password step.
- **Grilling record**: decisions were made in the grilling session of 2026-12-03 (questions 1–15). See ADR-0005 and `CONTEXT.md`.
- **Done when**: the operator connects a Telegram account, switches on two master channels (one Manual, one Auto), and a real Daraz deal posted in each produces a review draft from the first and a result line plus the posts in their destination channels from the second, with nothing forwarded from a third channel with listening off.
