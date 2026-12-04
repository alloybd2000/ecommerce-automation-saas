# PortalSession

**Table:** `portal_sessions`  
**Defined in:** `backend/app/models.py` (`PortalSession`)

## Purpose

A logged-in portal session. The cookie holds a random token; only its SHA-256 hash is stored, so a database leak does not expose live sessions.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `token_hash` | varchar(64) | PK | SHA-256 of the cookie token |
| `user_id` | uuid | FK `users.id`, indexed | The operator |
| `csrf_token` | varchar(64) | | Must come back in `X-CSRF-Token` on every change |
| `created_at` | timestamptz | default now | |
| `expires_at` | timestamptz | | When the session stops working |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | A successful Telegram login starts a session | `backend/app/portal/sessions.py` `start_session` |
| Read | Every authenticated portal request looks the session up by token hash | `backend/app/portal/sessions.py` `find_session` |
| Delete | Logout ends the session | `backend/app/portal/sessions.py` `end_session` |

## Notes

Expired sessions are ignored by the lookup but nothing deletes them, so expired rows accumulate. Open question: whether a cleanup is intended.
