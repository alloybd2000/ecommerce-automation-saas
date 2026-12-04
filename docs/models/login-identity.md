# LoginIdentity

**Table:** `login_identities`  
**Defined in:** `backend/app/models.py` (`LoginIdentity`)

## Purpose

Maps an external login (`provider`, `provider_user_id`) to a user (ADR-0004). Telegram is the only provider in the code.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id` | The operator |
| `provider` | varchar(32) | unique with `provider_user_id` | Always `telegram` today |
| `provider_user_id` | varchar(64) | unique with `provider` | The Telegram user ID, as text |
| `created_at` | timestamptz | default now | |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Created with the user on first login | `backend/app/identity.py` `log_in` |
| Read | Find which operator a Telegram user is (webhook, button presses, login) | `backend/app/identity.py` `_telegram_identity`, used by `resolve_operator` and `log_in` |
| Read | Find an operator's Telegram user ID, which is also their chat ID with the bot | `backend/app/identity.py` `telegram_user_id_of` |
| Read | Joined in the session lookup to reach the allowlist | `backend/app/portal/sessions.py` `find_session` |
| Read | Refuse a listener account that is another operator's own login | `backend/app/listener/connection.py` `_connect` |

## Notes

`provider_user_id` is text, so joins to [`allowlist.telegram_user_id`](allowlist-entry.md) cast it to bigint. There is no foreign key between the two.
