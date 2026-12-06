---
Status: accepted (2026-12-07). Built: `.scratch/master-channel/issues/09-anyone-in-the-master-channel-decides.md`. Replaces ADR-0006's "Only the operator decides".
---

# A review button works for whoever presses it

ADR-0006 refused every press that did not come from the Telegram account the draft's operator logs in to the portal with. The operator reviews from a different Telegram account than the one they log in with, and every press from it was answered "This isn't your draft." (`docs/research/this-isnt-your-draft-notice.md`). From now on the presser is not checked: anyone who can see a draft's **review summary** can publish or reject it. The draft is still its operator's: it is published to that operator's **destination channels**, with their links.

The **master channel** is private and its members are chosen by the operator, so being in it is now what gives the right to decide.

## Decisions

- **No check on who pressed**, for Publish now, Publish anyway, Retry and Reject, in the master channel and in the operator chat (previews from before master channels).
- **Nothing else changes**: a draft must still be ready, two presses are still decided one after the other, and publishing is as before.
- **Membership of the master channel is the operator's responsibility.** The manual says to add only people who may publish.

## Considered Options

- **Let admins of the master channel who can post decide** (ask Telegram on each press by someone other than the operator): the safer rule, since subscribers stay locked out; chosen first, then dropped for the simpler one. It is the option to return to if a master channel ever gets members who should only read.
- **Reviewer accounts named in the portal**: rejected for now. A new table, a portal screen and a schema change for one account.
- **Keep the check and log in to the portal with the reviewing account**: rejected: the reviewing account is not the one the portal is used from.

## Consequences

- Every member of a master channel can publish and reject its drafts, read-only subscribers included: any member can press a button under a channel post.
- Two operators can still register the same channel as their master channel (`master_channel.register` does not check other operators). Each can now decide the other's drafts there.
- If a listener account is also an operator's login, its forwards become that operator's drafts in that operator's master channel (`docs/research/this-isnt-your-draft-notice.md`, cause 2). Members of that channel can now publish them.
- Taking an operator off the allowlist no longer stops drafts of theirs that are already waiting from being published: a press on them works.
- Who pressed is not recorded. The "publish approved" log line names the operator and the draft, not the presser.
- The notice "This isn't your draft." is gone.
