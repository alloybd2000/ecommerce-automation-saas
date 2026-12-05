# RememberedPost

**Table:** `remembered_posts`  
**Defined in:** `backend/app/models.py` (`RememberedPost`)

## Purpose

The products of a post that became a draft, kept after the draft is deleted, so that a later post from a listened channel with the same products is spotted as a Duplicate (ADR-0008). One row per post that has product keys, hand forwards included.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id` | The operator |
| `fingerprint` | varchar(64) | | A hash of the post's set of product keys (`backend/app/duplicates.py` `fingerprint`) |
| `draft_id` | uuid | FK `drafts.id`, null, indexed | The post's draft while it exists: how the draft's outcome finds this row |
| `source` | varchar(255) | null | The listened channel's title when the post was picked up; null for a hand forward |
| `arrived_at` | timestamptz | | When the post's draft was recorded: the duplicate window runs from here |
| `outcome` | varchar(32) | default `waiting` | `duplicates.Outcome`: `waiting`, then the draft's final status, or `skipped` for a held draft dropped as too old |
| `decided_at` | timestamptz | null | When the draft finished |

## Relationships

| Target | Type | Delete behaviour |
| --- | --- | --- |
| [`users`](user.md) | many-to-one | `ON DELETE CASCADE` |
| [`drafts`](draft.md) | many-to-one, optional | `ON DELETE SET NULL` |

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Read, Create | Once a draft's links are processed: find the latest post with the same products inside the window (listened posts only), then remember this one | `backend/app/duplicates.py` `spot`, from `backend/app/links/drafts.py` `process_links` |
| Update | The draft is published, rejected, failed or skipped: the row takes the outcome | `backend/app/duplicates.py` `settle`, from `publishing.py` `finish`, `review.py` `_act`, `master_channel.py` `release_held` |
| Delete | Each tick drops rows older than a week | `backend/app/duplicates.py` `prune` |

## Notes

- Index `ix_remembered_posts_user_fingerprint` on `(user_id, fingerprint, arrived_at)`.
- `failed` and `skipped` rows don't count as an earlier post: readers never saw them.
- `spot` locks the operator's `users` row (`FOR NO KEY UPDATE`) until the draft's links commit, so of two posts with the same products exactly one is the first.
