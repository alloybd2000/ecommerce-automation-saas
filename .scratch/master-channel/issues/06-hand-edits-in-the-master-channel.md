# 06 — A post edited in the master channel is published as edited

**What to build:** While a draft waits for a decision, an edit to its post in the master channel replaces what will be published, exactly as written.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** done (the deployment guide line is left to ticket 07, see the comment)

- [x] The webhook is registered with `edited_channel_post` as well (`app/telegram/client.py`); the deployment guide says to register it again.
- [x] An edit to a message that is a waiting draft's post replaces that part of the draft's publishable content: text or caption, formatting, and a replaced photo or video; each album item on its own.
- [x] The draft is marked hand-edited: its summary says "edited by hand", failed-link choices are replaced by Publish now and Reject, and Retry is no longer offered. Links are not converted again; footer and strip rules are not re-applied.
- [x] Ignored: edits to drafts already published, rejected or publishing; edits the bot made itself (retry redraws, summary edits); edits to any other message; edits in a chat that isn't the draft's master channel.
- [x] A press on Publish now uses the content as of the press; an edit arriving after it doesn't change what goes out.
- [x] The fake Telegram gains `edited_channel_post` updates.
- [x] Tests: text edit then Publish now → edited text in every destination channel; replaced photo; album item edited; failed-link draft edited → Publish now and Reject only, published as written; edit after publish ignored; the bot's own edit ignored; another operator's channel ignored.

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Subscription:** `set-webhook` now asks for `edited_channel_post` too (`app/telegram/client.py`). An existing webhook keeps its old list until `python -m app.cli set-webhook …` is run again; the local compose stacks do that at start.
- **The edit** (`review.handle_edit`, from the webhook): the draft is found by the chat and message ID of the edited post, and must be waiting (`ready`) in a master channel. Its publishable content takes the post as it is now: text or caption, formatting, and a replaced photo or video. The draft's URL buttons stay (a person can't edit them). Nothing is converted or re-applied.
- **Albums:** each item is its own message. An edit replaces that item's photo or video; the caption is taken only from the first item, where an album carries it. A caption added to another item is ignored.
- **Hand-edited** (`drafts.hand_edited`, migration 0024): the summary is redrawn (job `redraw_summary`, one waiting redraw per draft) with "✏️ Edited by hand: it will be published exactly as it is now." and Publish now / Reject. Link lines and failed-link choices go; an old Retry button answers "Nothing to retry."
- **Ignored:** drafts converting, publishing or gone (so an edit after Publish now changes nothing); the summary message; any other message; another chat; an edit that leaves text, formatting and media the same (which is what the bot's own redraw after a retry would look like, if Telegram reports it: not verified against real Telegram).
- **Who edited** is not known (Telegram doesn't say): anyone allowed to edit posts in the master channel can. Publishing still takes the operator's press.
- **Left to ticket 07:** the deployment guide and user manual text (register the webhook again; wait for "Edited by hand" before pressing Publish now).
- Tests: `tests/test_hand_edits.py` (10); `tests/updates.edited_channel_post` builds the update. Full suite passed; mypy and ruff clean.
