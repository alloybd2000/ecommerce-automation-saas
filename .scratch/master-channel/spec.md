# Spec: Master channel — review and publish from the operator's own channel

Status: ready-for-agent

## Problem Statement

Today a draft is previewed in the operator chat and published straight to every destination channel. The client wants the bot to publish each post to one channel of their own first, their **master channel**, and from there to all their channels, with the same manual and automatic publishing they have now. They also want to correct a post in that channel before it goes out.

## Solution

Each operator registers one private **master channel** in the portal. The bot posts every draft into it, unreviewed, including drafts with failed links. The **review summary** with its buttons sits under the post there; a press works for anyone in the channel (ADR-0010). The existing **approval modes** (per listened channel, and one for hand forwards) now decide whether a draft leaves the master channel on its own or waits for Publish now. Publishing itself is unchanged: the post is sent fresh from the draft to each destination channel.

A post edited in the master channel while it waits is published as edited. Without a usable master channel, drafts are held and the operator is alerted. The operator chat keeps alerts, catch-up notes and hand forwards. See ADR-0006.

The third-party channels the operator finds deals in, called master channels until now, are renamed **Source channels** everywhere.

## User Stories

### Terminology

1. As an operator, I want the portal and the manual to call the channels I listen to "source channels" and my own staging channel "master channel", so that the words match how I talk about them.

### Master channel

2. As an operator, I want to register one of my private channels as my master channel in the portal by its chat ID, so that the bot knows where to post drafts. A public channel is refused (issue 08).
3. As an operator, I want registration refused with a clear reason when the bot or I can't post there, so that I fix the channel before relying on it.
4. As an operator, I want a channel that is already a destination channel refused as master channel (and the reverse), so that readers never see unreviewed drafts.
5. As an operator, I want my master channel left out of the listened channels list, so that the bot's own posts never come back in.
6. As an operator, I want to see my master channel's status in the portal and replace it with another channel, so that I can recover when it breaks.

### Review in the master channel

7. As an operator, I want every draft posted in my master channel, including ones with failed links, so that I see everything that came in.
8. As an operator, I want Publish now, Reject and the failed-link choices under the post in the master channel, so that I decide where I see the post.
9. As an operator, I want the buttons to work from any Telegram account I put in my master channel, so that I can review from an account other than my portal login. (Was: presses by other members refused; changed by ticket 09, ADR-0010.)
10. As an operator, I want the summary under the post to show progress and then the result per destination channel, so that the master channel is a record of what happened.
11. As an operator, I want rejected and published posts to stay in the master channel with their outcome, so that I can check later why a deal is missing somewhere.
12. As an operator, I want a draft to say which listened channel it came from, as it does today.
13. As an operator, I want a post I forward by hand to appear in the master channel without a reply in the operator chat, so that the chat stays quiet.
14. As an operator, I want previews that were already in the operator chat before the upgrade to keep working, so that no pending decision is lost.

### Auto-publish

15. As an operator, I want a clean draft in auto mode posted in the master channel and published at once, with a result line under it, so that the master channel shows auto-published posts too.
16. As an operator, I want a draft that falls back to manual (failed link, over the auto-publish limit, no destination channels) to get the usual buttons in the master channel.
17. As an operator, I want no per-post messages in the operator chat any more, so that an alert there stands out.

### No usable master channel

18. As an operator, I want drafts held, not lost, while I have no master channel or the bot can't post in it.
19. As an operator, I want one alert in the operator chat telling me to set or fix the master channel, so that I know why nothing appears.
20. As an operator, I want held drafts newer than my catch-up window posted once the master channel works, and older ones skipped with one note saying how many, so that stale deals don't flood it.

### Editing

21. As an operator, I want a post I edit in the master channel while it waits to be published as edited (text, formatting, replaced photo or video; each item of an album), so that I can correct a deal.
22. As an operator, I want the summary to say "edited by hand" once the edit is received, so that I know it will go out.
23. As an operator, I want an edited post with a failed link to offer Publish now and Reject, so that I can fix a link that keeps failing myself.
24. As an operator, I want edits after publishing or rejecting ignored, so that the record doesn't change what went out.

## Implementation Decisions

- **Glossary and ADR:** `CONTEXT.md` and `docs/adr/0006-review-in-a-master-channel.md` are already updated; code, portal and docs follow in ticket 01.
- **Storage:** the master channel is stored per operator (one row or columns of its own, not a row of `channels`), with chat ID, title, username, status and last check, using the channel registry's existing checks (`app/channels.py`).
- **Where a draft is shown:** a draft records the chat its preview and summary are in. Old drafts keep the operator chat; new ones get the master channel. Button handling finds the draft by ID and accepts a press from the user who is that draft's operator, whichever chat it came from.
- **Channel posts:** a bot's messages in a channel have no private-chat semantics: replies, edits and deletes use the channel's chat ID and the stored message IDs, as destination deliveries already do.
- **Auto-publish:** an auto-published draft now always gets a post in the master channel; the result line is a message under it (the summary without buttons). The `auto_result` message to the operator chat goes.
- **Held drafts:** a draft status of its own. Posting to the master channel failing because the bot can't post there marks the master channel unusable and holds the draft; other failures retry as preview sends do today. Release is triggered when the master channel is registered or passes a check, and applies the operator's catch-up window to the draft's age.
- **Edits:** the webhook subscribes to `edited_channel_post`. An edit of a message that is a waiting draft's post replaces that part's publishable content, parsed as forwarded content is; the draft is marked hand-edited, its failed links are dropped, and its summary is redrawn. The bot's own edits (same content) and edits to anything else are ignored.
- **Unchanged:** the listener and ADR-0005's forward-to-bot ingestion, link conversion, approval modes and where they are set, the auto-publish limit, the publisher, deliveries and their idempotency, rate-limit handling, album assembly.

## Testing Decisions

- As in sprints 1 and 2: tests drive the webhook and the portal API against real Postgres, with Telegram faked at the HTTP layer (`tests/fake_telegram.py`) and operators' accounts by `tests/fake_mtproto.py`.
- The fake Telegram gains channel-side behaviour: the bot posting and editing in a channel, a button press in a channel by a given user, `edited_channel_post` updates, and "bot can't post here" errors.
- Every existing publishing, auto-publish, album and rate-limit test keeps passing with a master channel registered in the fixtures; the tests that assert on previews move from the operator chat to the master channel.
- Old-preview behaviour (a draft shown in the operator chat) keeps at least one test.

## Out of Scope

- Editing a published post so that its copies in the destination channels change.
- Converting links in an edited post, or re-applying the footer and strip rules.
- Noticing posts or album items deleted in the master channel.
- More than one master channel per operator, or routing by source channel.
- Letting other members of the master channel publish or reject.
- Deleting rejected posts from the master channel.

## Further Notes

- Rollout: deploy, register the webhook again (the new update type), then the operator sets their master channel. New drafts are held in between.
- With the master channel muted, auto-published posts no longer notify the operator.
