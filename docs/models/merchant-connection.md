# MerchantConnection

**Table:** `merchant_connections`  
**Defined in:** `backend/app/models.py` (`MerchantConnection`)

## Purpose

An operator's logged-in access to one merchant's affiliate dashboard, used to generate affiliate links as them. No row means not connected; disconnecting deletes the row and with it the secret.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id`, indexed, unique with `merchant` | The operator |
| `merchant` | varchar(32) | unique with `user_id` | The merchant adapter's ID |
| `secret` | bytea | | The credentials as JSON, sealed by the vault |
| `status` | varchar(32) | | `ConnectionState`: `active` or `expired` |
| `connected_at` | timestamptz | | When the current credentials were saved; also identifies them |
| `last_verified_at` | timestamptz | null | When the merchant last made a link with them |
| `last_error` | text | null | The merchant's last refusal or expiry message |
| `last_checked_at` | timestamptz | null | When the session check last found them working |
| `expired_at` | timestamptz | null | When they were found expired; null while active |
| `alerted_at` | timestamptz | null | When the operator was alerted about the expiry |
| `skipped_while_expired` | int | default 0 | Listened posts skipped while expired, reported and reset on recovery |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create or update | The operator pastes cookies: sealed and upserted, expiry fields cleared | `backend/app/connections.py` `save` |
| Read | Show the connection's status in the portal and the health report | `backend/app/connections.py` `view`, `of_every_operator` |
| Read | Open the credentials for a call to the merchant | `backend/app/connections.py` `credentials` |
| Update | A link was made with them: mark verified and active | `backend/app/connections.py` `record_verified` |
| Update | The session check found them working | `backend/app/connections.py` `record_checked` |
| Update | The merchant asked to log in again: mark expired | `backend/app/connections.py` `record_expired` |
| Update | Count a listened post skipped because its merchants are all expired | `backend/app/connections.py` `skip_if_expired` |
| Read (row lock), Update | On recovery, read and reset the skipped count in one statement | `backend/app/connections.py` `_report_skipped` |
| Delete | The operator disconnects | `backend/app/connections.py` `disconnect` |
| Read | Each tick finds active connections due a session check, and expired ones not yet alerted | `backend/app/expiry.py` `queue_due` |
| Read | The session check job loads the connection | `backend/app/expiry.py` `check_connection_job` |
| Read (row lock), Update | The alert job sends one message and sets `alerted_at` | `backend/app/expiry.py` `expiry_alert_job` |

## Notes

Every update that records what a call to the merchant showed is conditional on `connected_at`, so credentials replaced during the call are not marked with the old ones' result (`backend/app/connections.py` `_record`). The secret is never returned by any API.
