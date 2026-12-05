# 01 — Remember each post's products and hold Duplicates for review

**What to build:** Every post with product keys is remembered per operator. A post picked up from a listened channel whose set of product keys equals that of a remembered post from the last 24 hours is a Duplicate: it is posted in the master channel but never auto-publishes, and its review summary names the earlier post and its outcome. See `../spec.md` and ADR-0008.

**Blocked by:** nothing.

**Status:** done

- [x] Schema, on the `migration` branch (additive): a table of remembered posts (operator, fingerprint, draft, source as the note names it, arrival time, outcome), indexed for "the operator's latest row with this fingerprint"; and a mark on the draft that it is a Duplicate.
- [x] Fingerprint: the draft's distinct product keys, sorted and hashed. No product keys → not checked, not remembered.
- [x] Once a draft's links are processed: a listened post is checked, then recorded; a hand forward is only recorded. Both in one transaction under the per-operator lock the auto-publish limit uses.
- [x] The check finds the operator's most recent row with the same fingerprint that arrived within 24 hours (a server setting for now, so tests can shorten it; ticket 02 makes it the operator's) and whose outcome is not failed.
- [x] A Duplicate is not a clean draft: from an *Auto-publish when clean* channel it falls back to Manual without taking a slot of the auto-publish limit. From any channel its `review_note` reads "Same products as a post from *X*, published at 10:05" (or "rejected at", "waiting since"), in the operator's timezone, with the date when it is not today.
- [x] The row's outcome follows its draft to its final state. Failed, and a held draft skipped as too old, don't count as an earlier post.
- [x] A hand edit in the master channel changes neither the fingerprint nor the Duplicate mark.
- [x] `/tick` prunes rows older than 168 hours.
- [x] Tests (seam: webhook and fake listener, real Postgres):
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

**2026-12-06 (implemented, branch `feature/hold-duplicates`):**

- **Schema** (migration 0025, written on `migration`): `remembered_posts` (operator, fingerprint, draft, source, arrival, outcome, decision time) and `drafts.duplicate`.
- **Spotting** (`app/duplicates.py` `spot`, from `links.drafts.process_links`): in the transaction that stores the draft's link results, so it runs once per draft and a retry of the job or of failed links never repeats it. The fingerprint is a SHA-256 of the sorted distinct product keys. The operator's `users` row is locked `FOR NO KEY UPDATE` until that commit. A listened post is checked against the latest row inside the window whose outcome is not `failed` or `skipped`; every post with product keys is then remembered, with its draft's `created_at` as its arrival.
- **Window:** server settings `duplicate_window_seconds` (24 h) and `duplicate_memory_keep_seconds` (a week, what `/tick` prunes by). Ticket 02 makes the first the operator's.
- **The Duplicate:** `drafts.duplicate` is one more reason `review._auto_publish` sends a draft to review, checked before a slot of the auto-publish limit is taken. The draft's `approval_mode` is left as it was.
- **Note** (`review_note`): "Same products as a post from Deals BD, published at 10:05", or "as your forward" for a hand forward. By outcome: "waiting since", "published at", "published to some channels at", "possibly published at" (unconfirmed), "rejected at". The time is the decision's (the arrival's while waiting), in `users.timezone`, as "5 Dec, 10:05" when it is not today. The note is written once: it is not updated if the earlier post is decided later.
- **Outcome** (`duplicates.settle`): from `publishing.finish`, the Reject press, and `master_channel.release_held` for a held draft dropped as too old (`skipped`, which doesn't count).
- **Race:** tested on `spot` itself with two sessions, not through the jobs: its transaction makes no Telegram call a test could pause on, as the auto-publish limit's does. Verified to fail without the lock.
- **Not done:** the listened channel's title is read without checking the operator (the draft's own channel ID); a listened channel deleted before its post is processed makes that post look hand-forwarded, so it isn't checked.
- Tests: `tests/test_duplicates.py` (13). Full suite 404 passed; mypy and ruff clean; one Alembic head (0025).
