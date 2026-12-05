# Channel

**Table:** `channels`  
**Defined in:** `backend/app/models.py` (`Channel`)

## Purpose

A destination channel: a Telegram channel the operator owns, where the bot publishes.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id`, indexed, unique with `chat_id` | The operator |
| `chat_id` | bigint | unique with `user_id` | Telegram's chat ID |
| `title` | varchar(255) | | The channel's title when last checked |
| `username` | varchar(64) | null | Its @username, if public |
| `status` | varchar(32) | | `ChannelStatus`: `ok`, `bot_not_admin`, `unreachable` |
| `last_checked_at` | timestamptz | | When the bot's rights were last checked |
| `created_at` | timestamptz | default now | Also the order channels are published in |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`. Referenced by [`deliveries.channel_id`](delivery.md), `ON DELETE SET NULL`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Register a channel after checking that both the bot and the operator can post there, and that it is not the operator's master channel | `backend/app/channels.py` `register` |
| Read | List the operator's channels in the portal | `backend/app/channels.py` `list_channels` |
| Update | Re-verify: record the bot's status and the current title and username | `backend/app/channels.py` `reverify`, `record_status` |
| Delete | The operator removes a channel | `backend/app/channels.py` `remove` |
| Read | Decide whether a draft can publish, and create one delivery per channel | `backend/app/publishing.py` `has_channels`, `start` |
| Read, Update | Before each send, check the bot's rights and record the result | `backend/app/publishing.py` `claim_next`, `_record_channel_status` |
| Read | Refuse a destination channel as the master channel | `backend/app/master_channel.py` `register` |
| Read | Keep destination channels out of the list of chats that can be listened to | `backend/app/listener/channels.py` `_account_chats` |
| Read | Never pick up posts from the operator's own destination channel | `backend/app/listener/pickups.py` `_pick_up` |

## Notes

None.
