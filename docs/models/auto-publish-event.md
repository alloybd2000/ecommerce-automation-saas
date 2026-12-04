# AutoPublishEvent

**Table:** `auto_publish_events`  
**Defined in:** `backend/app/models.py` (`AutoPublishEvent`)

## Purpose

A record that one of the operator's drafts started auto-publishing. Drafts are deleted once finished, so the auto-publish limit counts these rows instead.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id` | The operator |
| `at` | timestamptz | default now | When the draft started auto-publishing |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Read, Create | Count the events in the window; under the limit, add one for this draft | `backend/app/publishing_settings.py` `take_auto_publish_slot` |
| Delete | Each tick drops events older than the window | `backend/app/publishing_settings.py` `prune_auto_publish_events` |

## Notes

Index `ix_auto_publish_events_user_at` on `(user_id, at)`. Rows live about an hour.
