# User

**Table:** `users`  
**Defined in:** `backend/app/models.py` (`User`)

## Purpose

An operator. Every operator-owned table references this row by `user_id`.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | The operator's ID |
| `display_name` | varchar(200) | | Name from their Telegram profile |
| `timezone` | varchar(64) | default `Asia/Dhaka` | The operator's time zone |
| `master_channel_alerted_at` | timestamptz | null | When the operator was told that drafts are held because they have no usable master channel: one alert per outage. Null while it works (`backend/app/master_channel.py` `alert_once`, `release_held`) |
| `created_at` | timestamptz | default now | When the operator first logged in |

## Relationships

Referenced by 15 tables, all `ON DELETE CASCADE`: [`remembered_posts`](remembered-post.md), [`login_identities`](login-identity.md), [`portal_sessions`](portal-session.md), [`drafts`](draft.md), [`affiliate_link_cache`](affiliate-link-cache.md), [`channels`](channel.md), [`master_channels`](master-channel.md), [`merchant_connections`](merchant-connection.md), [`connection_expiries`](connection-expiry.md), [`listener_connections`](listener-connection.md), [`listener_logins`](listener-login.md), [`listened_channels`](listened-channel.md), [`listener_pickups`](listener-pickup.md), [`publishing_settings`](publishing-settings.md), [`auto_publish_events`](auto-publish-event.md).

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | First login with an allowlisted Telegram account creates the operator | `backend/app/identity.py` `log_in` |
| Update | Each later login refreshes `display_name` from Telegram | `backend/app/identity.py` `log_in` |
| Read | Session start and lookup return the display name | `backend/app/portal/sessions.py` `start_session`, `find_session` |
| Read | List every operator for the health report | `backend/app/connections.py` `of_every_operator`; `backend/app/listener/connection.py` `of_every_operator` |
| Read (row lock) | Lock the operator's row while counting auto-publishes, so two drafts cannot take the last slot | `backend/app/publishing_settings.py` `take_auto_publish_slot` |

## Notes

No code deletes a user, so the cascades are never exercised by the application. `timezone` is never read or written by application code; only its default is ever stored.
