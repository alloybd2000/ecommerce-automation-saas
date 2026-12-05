# 06 — A post edited in the master channel is published as edited

**What to build:** While a draft waits for a decision, an edit to its post in the master channel replaces what will be published, exactly as written.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** ready-for-agent

- [ ] The webhook is registered with `edited_channel_post` as well (`app/telegram/client.py`); the deployment guide says to register it again.
- [ ] An edit to a message that is a waiting draft's post replaces that part of the draft's publishable content: text or caption, formatting, and a replaced photo or video; each album item on its own.
- [ ] The draft is marked hand-edited: its summary says "edited by hand", failed-link choices are replaced by Publish now and Reject, and Retry is no longer offered. Links are not converted again; footer and strip rules are not re-applied.
- [ ] Ignored: edits to drafts already published, rejected or publishing; edits the bot made itself (retry redraws, summary edits); edits to any other message; edits in a chat that isn't the draft's master channel.
- [ ] A press on Publish now uses the content as of the press; an edit arriving after it doesn't change what goes out.
- [ ] The fake Telegram gains `edited_channel_post` updates.
- [ ] Tests: text edit then Publish now → edited text in every destination channel; replaced photo; album item edited; failed-link draft edited → Publish now and Reject only, published as written; edit after publish ignored; the bot's own edit ignored; another operator's channel ignored.

## Comments
