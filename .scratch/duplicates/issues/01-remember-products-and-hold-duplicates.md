# 01 — Remember each post's products and hold Duplicates for review

**What to build:** Every post with product keys is remembered per operator. A post picked up from a listened channel whose set of product keys equals that of a remembered post from the last 24 hours is a Duplicate: it is posted in the master channel but never auto-publishes, and its review summary names the earlier post and its outcome. See `../spec.md` and ADR-0008.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [ ] Schema, on the `migration` branch (additive): a table of remembered posts (operator, fingerprint, draft, source as the note names it, arrival time, outcome), indexed for "the operator's latest row with this fingerprint"; and a mark on the draft that it is a Duplicate.
- [ ] Fingerprint: the draft's distinct product keys, sorted and hashed. No product keys → not checked, not remembered.
- [ ] Once a draft's links are processed: a listened post is checked, then recorded; a hand forward is only recorded. Both in one transaction under the per-operator lock the auto-publish limit uses.
- [ ] The check finds the operator's most recent row with the same fingerprint that arrived within 24 hours (a server setting for now, so tests can shorten it; ticket 02 makes it the operator's) and whose outcome is not failed.
- [ ] A Duplicate is not a clean draft: from an *Auto-publish when clean* channel it falls back to Manual without taking a slot of the auto-publish limit. From any channel its `review_note` reads "Same products as a post from *X*, published at 10:05" (or "rejected at", "waiting since"), in the operator's timezone, with the date when it is not today.
- [ ] The row's outcome follows its draft to its final state. Failed, and a held draft skipped as too old, don't count as an earlier post.
- [ ] A hand edit in the master channel changes neither the fingerprint nor the Duplicate mark.
- [ ] `/tick` prunes rows older than 168 hours.
- [ ] Tests (seam: webhook and fake listener, real Postgres):
  - two listened channels, same product, different text and affiliate link → the second waits with the note, the first auto-publishes;
  - same products in another order, and one linked twice → Duplicate; {1} after {1, 2, 3}, and {1, 2, 3, 4} after {1, 2, 3} → not;
  - the same channel repeating its own post → Duplicate;
  - hand forward, then a listened copy → the copy is a Duplicate; listened post, then a hand forward of the same products → a normal draft;
  - earlier post rejected → Duplicate, the note says rejected; earlier post failed everywhere → not a Duplicate; published, then a failed copy, then a third → the third is a Duplicate of the published one;
  - a post with only a campaign-page link, twice → neither is a Duplicate; product plus an unresolved link matches the same product alone;
  - two copies racing → exactly one auto-publishes;
  - past the window → not a Duplicate; a copy inside the window starts it again (A at 0 h, B at 20 h, C at 30 h → C is a Duplicate);
  - a Duplicate takes no auto-publish slot; a Duplicate from a Manual channel has the note.

## Comments
