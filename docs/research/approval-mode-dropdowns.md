# Research: the two "Manual review / Auto-publish when clean" dropdowns in the portal

Date: 2026-12-05. Status: research note. No code has been changed.

## Question

The portal has two dropdowns with the same two options, *Manual review* and *Auto-publish
when clean*. One sits on each row of the Listener card's channel list
(`portal/src/ListenedChannels.tsx:141-150`). The other is in the **Publishing settings** card
(`portal/src/PublishingSettings.tsx:74-86`). What does each one control, and which posts does
it apply to? When both could apply, which wins? What counts as "clean", and what happens to
a draft that isn't clean, that has no **Destination channels**, or that is over the
**Auto-publish limit**? Is the Publishing settings dropdown a default for new
**Listened channels**?

## Short answer

1. Both set an **Approval mode** (CONTEXT.md:78-80). They apply to different posts and never
   overlap.
   - The **Listened channel** dropdown sets `ListenedChannel.approval_mode`. It covers posts
     the listener picks up from that one channel (`backend/app/models.py:376-377`).
   - The **Publishing settings** dropdown sets
     `PublishingSettings.manual_forward_approval_mode`. It covers only posts the operator
     forwards to the bot by hand (models.py:432-433; its label is "Posts you forward by
     hand", PublishingSettings.tsx:75).
2. **There is no precedence rule. The draft's source decides.** If the forward matches a
   listener pickup, the channel's mode is used. Otherwise the hand-forward mode is used
   (`backend/app/publishing_settings.py:76-89`). The mode is fixed on the draft when the
   draft is recorded (`backend/app/telegram/webhook.py:75-85`; models.py:114-116).
3. **The Publishing settings dropdown is not a default for Listened channels.** A new
   listened-channel row gets the database default `"manual"` (models.py:377). The insert
   sets only title, username and kind (`backend/app/listener/channels.py:100-102, 190-195`).
   A channel with no row shows Manual (channels.py:131). A test pins this
   (`backend/tests/test_listened_channels.py:115-130`).
4. **Clean draft:** no **Failed links** (CONTEXT.md:75-76). The code adds a second condition:
   the text must also fit Telegram's caption or message length limit
   (`backend/app/review.py:229-233`; `backend/app/drafts.py:175-179`).
5. If an auto draft is not clean, has no destination channels, or is over the limit, it
   falls back to the normal preview and **Review summary**. Only the over-the-limit case
   adds a note, and only it changes the draft to Manual (review.py:237-250).

## The two dropdowns compared

| | Listened channel row | Publishing settings card |
|---|---|---|
| UI | `<select>` per row, `aria-label="Approval mode for …"` (ListenedChannels.tsx:141-150) | "Posts you forward by hand" (PublishingSettings.tsx:74-86) |
| Saves | At once on change: `PUT /api/listener/channels/{chat_id}` (ListenedChannels.tsx:73-77, 145; `backend/app/portal/listener.py:157-178`) | On **Save** with the rest of the form: `PUT /api/publishing-settings` (PublishingSettings.tsx:36-49, 121; `backend/app/portal/publishing_settings.py:15-45`) |
| Stored in | `listened_channels.approval_mode`, one per channel (models.py:376-377) | `publishing_settings.manual_forward_approval_mode`, one per operator (models.py:432-433) |
| Default | `manual` (models.py:377; channels.py:131) | `manual` (publishing_settings.py:27; test_auto_publish.py:201-212) |
| Applies to | Posts the listener picked up from that channel and forwarded to the bot | Every other forward: posts the operator forwards by hand |
| Needs | An active **Listener connection**. Saving reads the account's chats live (channels.py:161-175) | Nothing |
| Result line names | The channel's title | "your forward" (review.py:258-259) |

Both use the same enum, `ApprovalMode.MANUAL` / `AUTO_WHEN_CLEAN`
(publishing_settings.py:16-19).

The Publishing settings card points to the other dropdown: "Listened channels each have
their own mode, in the Listener card." (PublishingSettings.tsx:84-85). Setting a channel's
mode does not switch listening on (test_listened_channels.py:127-128). A mode on a channel
that isn't listened to has no effect until listening is switched on.

## How a draft gets its mode

- **Matching.** The webhook asks `pickups.match_forward` whether the forward is one the
  listener sent (webhook.py:75-82). It counts only if all of these hold
  (`backend/app/listener/pickups.py:283-329`):
  - the sender is the operator's active listener account;
  - the forward's origin matches a recent, not-yet-matched pickup: by chat and message ID for
    a channel, or by date for a group;
  - the pickup is within `listener_pickup_match_seconds`, 10 minutes by default
    (`backend/app/config.py:107`).
- **Choosing the mode.** `approval_mode_for` returns the listened channel's mode when there
  is a `listened_channel_id` and its row is found. Otherwise it returns the hand-forward
  mode (publishing_settings.py:76-89). The sprint spec describes the same rule
  (`.scratch/sprint-2/spec.md:94`).
- **Edge cases that fall back to the hand-forward mode.** These follow from the code above:
  - the listener's own forward fails to match a pickup, for example because it arrived after
    the match window;
  - the listened channel row is gone. `listened_channel_id` is `ON DELETE SET NULL`
    (models.py:109-113), and `approval_mode_for` falls back when no mode is found
    (publishing_settings.py:87-89).
- **Albums.** An album takes its mode from its first listened part
  (`backend/app/drafts.py:161-164`; ticket 08 comment,
  `.scratch/sprint-2/issues/08-approval-modes-and-auto-publish.md:22`).
- **The mode is fixed when the draft is recorded.** Changing either dropdown later does not
  change drafts that already exist (ticket 08:11). A test pins this
  (`backend/tests/test_auto_publish.py:182-198`).

## What happens after conversion (`review._auto_publish`)

When conversion finishes, `review.py:169-172` calls `_auto_publish` (review.py:214-268). The
draft goes to review (the normal preview, the Review summary and its buttons) in any of
these cases:

1. **Manual mode.** `draft.approval_mode != AUTO_WHEN_CLEAN` (review.py:230). Pinned by
   test_auto_publish.py:137-155.
2. **Not clean.**
   - It has a failed link (review.py:231). The summary shows Retry / Publish anyway / Reject
     (test_auto_publish.py:96-112).
   - It is too long for Telegram (review.py:232). Pinned by test_auto_publish.py:215-229.
3. **It was already shown.** It has a preview or summary, for example after Retry from
   review (review.py:233-234). A retried draft stays in review (ticket 08:23).
4. **No destination channels** (review.py:237-239; `backend/app/publishing.py:60-64`).
   - The draft keeps its auto mode, and no slot is taken. It goes to review with no note.
   - If the channels disappear after the slot check, the slot is rolled back
     (review.py:251-257).
   - Pressing Publish now then answers "Register a destination channel in the portal first."
     (review.py:316).
   - No test covers this auto path. Only the manual Publish path has one
     (`backend/tests/test_publish_and_reject.py:174`).
5. **Over the Auto-publish limit.** `take_auto_publish_slot` counts the operator's
   `auto_publish_events` in the rolling window, with the operator's `users` row locked
   (publishing_settings.py:97-118). At the limit:
   - `draft.approval_mode` becomes `MANUAL`;
   - `review_note` is set to "Auto-publish limit reached (N/h)" (review.py:244-250), and it
     is shown at the top of the summary (review.py:188-189).
   - Default limit: 200. An empty value means no limit (publishing_settings.py:22, 30;
     PublishingSettings.tsx:103-115).
   - The window is `auto_publish_limit_window_seconds`, one hour (config.py:110).
   - Pinned by `backend/tests/test_auto_publish_limit.py:36-47`, with a race test at 76-96.
   - The limit is shared by both sources: a single per-operator count, whichever dropdown put
     the draft in auto mode.

Otherwise the draft starts publishing with no preview:
- `auto_published_from` is set, the "Converting…" message is deleted, and a publish job is
  queued (review.py:258-269).
- **All deliveries sent:** one **Result line**: "✅ Auto-published ‹first line› from ‹channel
  or "your forward"› → n/n channels" (publishing.py:341-356; CONTEXT.md:90-91). Pinned by
  test_auto_publish.py:72-93 and 162-179.
- **Partial or failed:** the preview, then the result summary with no buttons
  (publishing.py:357-363). Pinned by test_auto_publish.py:115-134.

## Notes

- CONTEXT.md:100-101 calls **Publishing settings** "the single set of defaults that every
  draft starts from" and lists the hand-forward Approval mode among them. That mode is only
  for hand forwards. It is not a default for **Listened channels** (see Short answer 3).
- The **Clean draft** entry in CONTEXT.md:75-76 leaves out the Telegram length condition that
  the code and ticket 08:12 include ("caption within limits"). The code comment
  (publishing_settings.py:18) and the `_auto_publish` docstring (review.py:224-226) include
  it.
- Every mode starts as Manual, so nothing publishes automatically until the operator
  chooses it (`.scratch/sprint-2/spec.md:13`).
