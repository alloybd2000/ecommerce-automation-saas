# Spec: Duplicates — hold a listened post whose products were just seen

Status: ready-for-agent

## Problem Statement

Source channels copy each other, and some repeat their own posts. With several listened channels, the same deal becomes several drafts, and from channels on *Auto-publish when clean* it reaches the operator's readers more than once. Nothing compares one draft with another today (ADR-0001), and a finished draft leaves no trace of its products.

## Solution

A post picked up from a **listened channel** is a **Duplicate** when its set of **product keys** equals that of another post of the same operator that arrived within the **Duplicate window** (24 hours by default, set in **Publishing settings**, or off). A Duplicate is posted in the master channel like any draft, but it is not a **clean draft**: it waits for the operator, and its review summary starts with a note naming the earlier post and its outcome. Posts forwarded by hand are never Duplicates. See ADR-0008 and the two glossary terms in `CONTEXT.md`.

## User Stories

### Spotting a Duplicate

1. As an operator, I want a post from a listened channel with the same products as one that arrived in the last 24 hours to wait for my decision, so that my readers don't get the same deal twice without my say.
2. As an operator, I want the same deal recognised however each channel worded it or whichever affiliate link it carried, so that copies aren't missed because of a changed emoji.
3. As an operator, I want products compared as a set, ignoring their order and a product linked twice, so that a rearranged copy is still caught.
4. As an operator, I want a single-deal post not treated as a Duplicate of a roundup that included it (and the reverse), so that different posts aren't held.
5. As an operator, I want a channel repeating its own post treated like a copy from another channel.
6. As an operator, I want a post I forward by hand never held as a Duplicate, so that a Re-forward stays a deliberate repost.
7. As an operator, I want a listened post held when I already forwarded the same products by hand, so that auto-publish doesn't repeat what I just posted.
8. As an operator, I want a post with no product links (a campaign or store page only) never held as a Duplicate, so that announcements aren't matched with each other.
9. As an operator, I want two copies arriving at the same moment to give one normal draft and one Duplicate, never two auto-published posts.
10. As an operator, I want posts caught up after downtime, and drafts held for a missing master channel, checked and remembered like any other.

### What a Duplicate looks like

11. As an operator, I want a Duplicate posted in my master channel with Publish now and Reject, so that I can still send a deal that came back at a better price.
12. As an operator, I want its review summary to start with which earlier post it matches, where that came from, when it arrived and what happened to it (waiting, published, rejected), so that I can decide at a glance.
13. As an operator, I want a Duplicate from an *Auto-publish when clean* channel to fall back to Manual, as a draft with a failed link does.
14. As an operator, I want a Duplicate from a *Manual* channel to carry the same note.
15. As an operator, I want a Duplicate not to use up my auto-publish limit.

### What counts as the earlier post

16. As an operator, I want an earlier post that is waiting, published, partially published, unconfirmed or rejected to count, so that a deal I turned down isn't auto-published from another channel.
17. As an operator, I want an earlier post whose publishing failed everywhere not to count, so that the next copy gets the deal out.
18. As an operator, I want the note to name the most recent earlier post, so that I see my latest decision on that deal.
19. As an operator, I want every copy to start the window again, so that a deal still doing the rounds keeps waiting for me.

### The Duplicate window

20. As an operator, I want to set the Duplicate window in Publishing settings in hours, so that I can match it to how my channels repeat deals.
21. As an operator, I want to switch the check off by leaving the field empty, so that I can go back to today's behaviour.
22. As an operator, I want a change to the window to apply to posts arriving from then on, not to drafts already in my master channel.

## Implementation Decisions

- **Glossary and ADR:** `CONTEXT.md` (**Duplicate**, **Duplicate window**, **Clean draft**, **Re-forward**, **Publishing settings**) and `docs/adr/0008-duplicates-are-held-for-review.md` are already updated; ADR-0001 points to ADR-0008.
- **Fingerprint:** the draft's product keys from its link results (every status that has one: pending, converted, cached, failed), de-duplicated and sorted, hashed to one value. Unresolved, other and removed links add nothing. No product keys → no fingerprint: the post is not checked and not remembered.
- **Memory:** drafts and `link_results` are deleted when a draft finishes, so recent posts need a record of their own: a new table with, per post, the operator, the fingerprint, the draft it belongs to, where it came from as the note names it (the listened channel's title as it was, or "your forward"), when it arrived, and its outcome. One row per post, not one per fingerprint: after a copy fails, the copy before it must still be found. Additive, written on the `migration` branch (`docs/branching.md`).
- **When:** once the draft's links are processed (product keys are known before conversion), for hand forwards and listened posts alike. Listened posts are checked and then recorded; hand forwards are only recorded. Check and record happen in one transaction under a per-operator lock, as the auto-publish limit does (`publishing_settings.take_auto_publish_slot` locks the operator's `users` row `FOR NO KEY UPDATE`), so of two posts racing exactly one is the original.
- **The check:** the operator's most recent row with the same fingerprint, arrived within the window, whose outcome is not failed. Found → the draft is a Duplicate. A Duplicate is recorded too, which is what starts the window again.
- **The Duplicate:** stored on the draft (it must survive retries and redraws). It makes the draft not clean, at the same point failed links and the length limit are judged, so the existing fallback to Manual applies and no slot of the auto-publish limit is taken. The note goes in `review_note`, which the review summary already shows at the top: "Same products as a post from *Channel X*, published at 10:05" (also "rejected at", "waiting since"; the earlier post's arrival time when it is still waiting, its decision time otherwise). Times in the operator's timezone (`users.timezone`), with the date when it is not today.
- **Outcome:** a row starts as waiting and is updated where the draft reaches a final state (published, partially published, unconfirmed, rejected, failed). A draft dropped for another reason (a held draft skipped as too old) is marked so that it doesn't count, like failed.
- **Hand-edited drafts:** the fingerprint is taken once, from the links as forwarded. Editing the post in the master channel changes neither the fingerprint nor whether the draft is a Duplicate.
- **Setting:** Publishing settings gain the Duplicate window in hours: default 24, 1–168, or none for off. The portal field sits with the catch-up window and the auto-publish limit (empty = off). Off → nothing is checked; posts are still recorded, so switching it on works at once.
- **Pruning:** `/tick` deletes rows older than the longest window allowed (168 hours), as it prunes auto-publish events.
- **Unchanged:** the listener and what it forwards, pickups, album assembly, link conversion, approval modes and where they are set, the publisher and deliveries, and everything about posts forwarded by hand except that they are recorded.

## Testing Decisions

- As before: tests drive the webhook and the portal API against real Postgres, with Telegram faked at the HTTP layer (`tests/fake_telegram.py`) and listened channels by `tests/fake_mtproto.py`. The window is shortened through settings where a test needs it to pass.
- The behaviours to cover are the user stories; the ones most likely to break are the race (story 9, tested as the auto-publish limit's race is, by pausing the first draft inside its transaction), failed not counting while an older copy still does (17), and the window restarting (19).
- Every existing auto-publish test keeps passing: their posts have distinct products, or the test says why not.

## Out of Scope

- Dropping or skipping a Duplicate without a draft.
- Subset or overlap matching, and matching on text, media or the forward's origin.
- Checking posts forwarded by hand.
- A Duplicate setting per listened channel.
- A list or count of Duplicates in the portal.
- Telling a new price on the same product from a copy.

## Further Notes

- Rollout: after the deploy the memory is empty, so the first copy of each deal passes as an original. Nothing to migrate.
- A product a channel reposts more often than the window auto-publishes once and is held from then on. Worth telling the operator in the user manual, with the advice to shorten the window.
