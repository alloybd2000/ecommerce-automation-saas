# Delivery

**Table:** `deliveries`  
**Defined in:** `backend/app/models.py` (`Delivery`)

## Purpose

One attempt to publish one draft to one destination channel. Unique on draft and channel, so a draft is never delivered twice to the same channel.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `draft_id` | uuid | FK `drafts.id`, unique with `channel_id` | The draft |
| `channel_id` | uuid | FK `channels.id`, null, unique with `draft_id` | The channel; null once the operator removes it |
| `channel_name` | varchar(300) | | The channel's name, kept for the result line |
| `position` | int | | Order of sends and of result lines |
| `status` | varchar(32) | | `DeliveryStatus`: `queued`, `sending`, `sent`, `unknown`, `failed` |
| `claimed_at` | timestamptz | null | When the latest send started |
| `message_ids` | jsonb | default `[]` | Message IDs of the published post |
| `attempts` | int | default 0 | How many times a send was started |
| `last_error` | text | null | Why it failed, or why the outcome is unknown |
| `created_at` | timestamptz | default now | |

## Relationships

Many-to-one to [`drafts`](draft.md), `ON DELETE CASCADE`. Many-to-one to [`channels`](channel.md), optional, `ON DELETE SET NULL`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Approving or auto-publishing a draft queues one delivery per channel | `backend/app/publishing.py` `start` |
| Read | Count deliveries for the "Publishing to N channels…" message | `backend/app/publishing.py` `show_progress` |
| Update | A delivery stuck in `sending` past the timeout becomes `unknown` | `backend/app/publishing.py` `settle_interrupted` |
| Read (row lock), Update | Claim the next queued delivery as `sending`, committed before the send | `backend/app/publishing.py` `claim_next` |
| Update | Record the outcome of a send | `backend/app/publishing.py` `_settle` |
| Read | Once all are finished, read the results for the report | `backend/app/publishing.py` `finish` |
| Delete | Only by cascade, when the draft is deleted | `backend/app/publishing.py` `finish` |

## Notes

The unique constraint includes a nullable column, so it stops duplicates only while the channel still exists. `claim_next` uses `FOR UPDATE SKIP LOCKED`.
