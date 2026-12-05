# 02 — Duplicate window in Publishing settings

**What to build:** The operator sets how long a post's products are remembered for spotting a Duplicate, or switches the check off. See `../spec.md` and ADR-0008.

**Blocked by:** 01 — Remember each post's products and hold Duplicates for review.

**Status:** ready-for-agent

- [ ] Schema, on the `migration` branch (additive): Publishing settings gain the Duplicate window in hours, default 24, nullable (null = off).
- [ ] The portal API takes 1–168 or null; a left-out field is unchanged, as with the auto-publish limit.
- [ ] The check from ticket 01 uses the operator's window in place of the server setting. Off → nothing is checked; posts are still recorded.
- [ ] Portal: a field beside the catch-up window and the auto-publish limit, in hours, empty = off, with a line saying what it does ("A post from a listened channel with the same products as one from the last N hours waits for your decision").
- [ ] A change applies to posts arriving from then on; drafts already in the master channel keep their note and their buttons.
- [ ] User manual: what a Duplicate is, what the note means, and that a product a channel reposts more often than the window is held every time after the first (shorten the window, or publish by hand).
- [ ] Tests: window of 1 hour → a copy after 2 hours is not a Duplicate; off → two copies both auto-publish; off, then on → a copy of a post that arrived while it was off is a Duplicate; the API refuses 0 and 169; the portal builds.

## Comments
