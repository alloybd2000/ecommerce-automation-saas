# ConnectionExpiry

**Table:** `connection_expiries`  
**Defined in:** `backend/app/models.py` (`ConnectionExpiry`)

## Purpose

A history row written each time a merchant connection is found expired: how long its credentials lasted, to learn how long the merchant's logins last. Kept when the credentials are replaced or wiped.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id`, indexed | The operator |
| `merchant` | varchar(32) | | The merchant |
| `connected_at` | timestamptz | | When the expired credentials were saved |
| `expired_at` | timestamptz | | When they were found expired |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`. It names a merchant connection by `(user_id, merchant)` but has no foreign key to it, so it survives a disconnect.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Written when a connection is first found expired | `backend/app/connections.py` `record_expired` |

## Notes

Write-only: no application code reads, updates or deletes these rows. Inferred: they are meant to be queried by hand, since the docstring says they exist "to learn how long the merchant's logins last".
