# AllowlistEntry

**Table:** `allowlist`  
**Defined in:** `backend/app/models.py` (`AllowlistEntry`)

## Purpose

Telegram user IDs allowed to use the product before sign-up opens. Being on it is checked on every login, every portal request and every bot message.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `telegram_user_id` | bigint | PK | The allowed Telegram account |
| `created_at` | timestamptz | default now | When it was allowed |

## Relationships

None declared. Matched by value to [`login_identities.provider_user_id`](login-identity.md).

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | The owner approves an access request, or runs the CLI `allowlist` command | `backend/app/identity.py` `allowlist_telegram_user` |
| Delete | The CLI `allowlist --remove` command takes an account off | `backend/app/identity.py` `remove_from_allowlist` |
| Read | Recognise an operator's messages and button presses | `backend/app/identity.py` `resolve_operator` |
| Read | Refuse login to an account that is not allowlisted | `backend/app/identity.py` `log_in` |
| Read | A portal session only counts while its operator is allowlisted | `backend/app/portal/sessions.py` `find_session` |
| Read | An access request for an already allowlisted ID does nothing | `backend/app/access_requests.py` `request_access` |

## Notes

Removing an entry keeps the operator's data but ends their sessions and makes the bot ignore them, because both checks join this table.
