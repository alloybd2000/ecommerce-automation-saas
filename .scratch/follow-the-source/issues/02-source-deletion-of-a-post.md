# 02 — A source deletion removes the post everywhere

**What to build:** The followed-post record, and the first change that uses it: when a source deletes a followed single post, it is deleted from every destination channel and the master channel, a waiting draft is dropped, and the bot's message becomes a deletion record. See `../spec.md` and ADR-0009.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [ ] Schema, on the `migration` branch (additive): the followed-posts table as in the spec.
- [ ] The row is created at pickup and kept up to date as the draft is shown, hand-edited, rejected and finished; `publishing.finish` copies each sent delivery's channel and message IDs before the draft is deleted.
- [ ] `/tick` prunes rows past the follow window (a server setting, 48 hours, so tests can shorten it). Matching must not depend on `listener_pickups`, which is pruned sooner.
- [ ] The listener hears deletions and passes those of followed posts on; others are ignored.
- [ ] Published post: deleted in each destination channel it was sent to and that the operator still has, then in the master channel; the result line or review summary is edited into the deletion record ("Deleted by the source (*Channel*). Removed from 3 destination channels."), naming each channel where it failed.
- [ ] Waiting draft: dropped as if rejected (post deleted, summary becomes the record, no buttons). Rejected draft: nothing happens.
- [ ] Converting or publishing: the deletion waits until that finishes, then applies.
- [ ] Hand-edited posts are deleted like any other.
- [ ] Temporary Telegram errors are retried like deliveries; permanent ones are named in the record.
- [ ] Tests: published to three channels → three deletions, master post gone, record reads right; one channel refuses → named; waiting draft → dropped and Publish now no longer works; rejected → no calls; deletion during publishing → applied after; hand-edited → deleted; post older than the window → ignored; a deletion in a listened channel of a post never picked up → ignored; a hand-forwarded post → never followed.

## Comments
