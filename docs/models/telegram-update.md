# TelegramUpdate

**Table:** `telegram_updates`  
**Defined in:** `backend/app/models.py` (`TelegramUpdate`)

## Purpose

A Telegram update the webhook has acted on, kept to recognise redeliveries. Telegram reuses update IDs after a quiet week, so a row only marks a redelivery while it is younger than the dedup window.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `update_id` | bigint | PK, not generated | Telegram's update ID |
| `received_at` | timestamptz | default now | When it was last claimed |
| `draft_id` | uuid | FK `drafts.id`, null | The draft this update produced |

## Relationships

Many-to-one to [`drafts`](draft.md), optional, `ON DELETE SET NULL`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create or update | Claim an update ID: inserted if new, re-claimed if the existing row is older than the window | `backend/app/drafts.py` `_claim_update` |
| Update | Link the update to the draft it produced | `backend/app/drafts.py` `_link_update` |
| Read | For a redelivery, find the draft made from the same update | `backend/app/drafts.py` `record_forward` |

## Notes

Nothing deletes these rows; old ones are reused in place when Telegram reuses the ID. The table was created by migration `0002`, which backfilled it from drafts with raw SQL.
