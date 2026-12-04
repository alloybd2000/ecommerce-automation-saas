# AccessRequest

**Table:** `access_requests`  
**Defined in:** `backend/app/models.py` (`AccessRequest`)

## Purpose

Someone asking, from the portal's login page, to be allowlisted. The Telegram ID is typed, not proven, so the system owner decides. The row is removed once the request is answered.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `telegram_user_id` | bigint | PK | The ID that was typed |
| `requested_at` | timestamptz | default now | When it was asked |
| `notified_at` | timestamptz | null | When the owner was alerted; one message per request |

## Relationships

None.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | A visitor submits their Telegram ID (insert, ignored if it already exists) | `backend/app/access_requests.py` `request_access` |
| Read | Count the last hour's requests to enforce the hourly cap | `backend/app/access_requests.py` `request_access` |
| Read | List pending requests for the CLI `access-requests` command | `backend/app/access_requests.py` `pending` |
| Read (row lock), Update | The alert job sends the owner one message and sets `notified_at` | `backend/app/access_requests.py` `access_request_alert_job` |
| Delete | The owner declines the request | `backend/app/access_requests.py` `_decide` |
| Delete | Allowlisting an ID answers and removes its request | `backend/app/identity.py` `allowlist_telegram_user` |

## Notes

None.
