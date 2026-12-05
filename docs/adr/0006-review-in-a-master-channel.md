---
Status: accepted (2026-12-05). Not built yet: `.scratch/master-channel/`. Renames the "master channel" of ADR-0005 to **Source channel**.
---

# Every draft is posted to the operator's own master channel, and reviewed there

The client wants the bot to publish each post to one channel of theirs first, and from there to all their channels, with the same manual and automatic publishing as today. Until now a draft was previewed in the operator chat and published straight to every destination channel. From now on each operator has one **master channel**: a private channel of their own that the bot posts every draft into, unreviewed, including drafts with failed links. The **review summary** and its buttons sit under the post there, and the operator chat keeps only alerts, catch-up notes and hand forwards. The **approval mode** is unchanged in where it is set (per listened channel, and once for hand forwards); it now decides whether a draft leaves the master channel on its own or waits for Publish now.

The business calls this channel the master channel, so the glossary follows: the third-party channels the operator finds deals in, called master channels until now, are **Source channels**.

## Decisions

- **Required, one per operator.** There is no operator-chat review to fall back to. A draft that can't be posted (no master channel set, or the bot can no longer post there) is a **held draft**: the operator is alerted once in the operator chat, and when the master channel works again, held drafts newer than the catch-up window are posted and older ones skipped with a note.
- **Registered on its own**, with the checks destination channels already have (the bot and the operator are admins who may post). It can't be a destination channel or a listened channel, so auto-publish can't loop and readers never see it.
- **Publishing is unchanged.** The post is sent fresh from the draft to each destination channel, not forwarded or copied from the master channel: deliveries, "at most once per channel", rate limits and albums stay as they are, and no destination post names the private master channel.
- **Only the operator decides.** A button press carries the user who pressed it; presses by anyone else in the master channel are refused.
- **A post edited in the master channel while it waits is published as edited** (a **hand-edited draft**): text, formatting and replaced media, exactly as written. Links are not converted again and the footer is not re-applied; failed-link choices become Publish now and Reject, and the summary says it was edited by hand. Edits after the decision are ignored.
- **Everything stays in the master channel** with its outcome (published to n/n, rejected), as a record.
- **At the upgrade**, previews already in the operator chat keep their working buttons; nothing is re-posted.

## Considered Options

- **Review stays in the operator chat, the master channel gets a copy**: rejected. Every post would show twice and the master channel would add nothing.
- **Optional master channel, today's flow without one**: rejected by the client; it also keeps two review paths alive for good.
- **One approval mode on the master channel**: rejected. Per-channel modes already work and let a trusted source run on auto beside a noisy one.
- **Forward or copy from the master channel to the destinations**: rejected. A forward shows "Forwarded from" a channel readers can't open, and a copy takes content out of the system's hands per destination.
- **Convert new links in an edited post**: rejected for now. The operator's edit is the final word; converting again adds a call and a failure path per edit.

## Consequences

- The bot must subscribe to `edited_channel_post` (today: `message`, `callback_query`), so the webhook is registered again at deploy.
- Telegram doesn't say who edited a channel post: anyone the operator gave "Edit messages of others" in the master channel can change a waiting draft. Publishing still needs the operator.
- Telegram doesn't report deletions: a post or album item deleted in the master channel is still in the draft. Reject is how a draft is dropped.
- An auto-published draft leaves the master channel within seconds, so it can't be edited, and with the channel muted it no longer notifies the operator as the result line in the operator chat did.
- A link pasted into an edited post, or a failed link left in one, is published unconverted.
- Right after the upgrade every new draft is held until the operator sets their master channel; doing that is a rollout step.
