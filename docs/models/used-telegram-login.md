# UsedTelegramLogin

**Table:** `used_telegram_logins`  
**Defined in:** `backend/app/models.py` (`UsedTelegramLogin`)

## Purpose

Login Widget data already used to log in, kept until it would expire anyway, so a captured copy cannot open another session.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `hash` | varchar(64) | PK | Telegram's signature over the login data |
| `expires_at` | timestamptz | indexed | When the data would be refused as stale anyway |

## Relationships

None.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Claim a login's hash; a conflict means it is a replay and the login is refused | `backend/app/identity.py` `claim_login` |
| Delete | The same call first drops hashes that have expired | `backend/app/identity.py` `claim_login` |

## Notes

Cleanup happens only when someone logs in; there is no scheduled prune.
