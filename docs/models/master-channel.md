# MasterChannel

**Table:** `master_channels`  
**Defined in:** `backend/app/models.py` (`MasterChannel`)

## Purpose

An operator's master channel: their own private channel that the bot posts every draft into, where it is reviewed before it goes to the destination channels (ADR-0006). At most one per operator.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id`, unique | The operator; unique, so one master channel each |
| `chat_id` | bigint | | Telegram's chat ID |
| `title` | varchar(255) | | The channel's title when last checked |
| `username` | varchar(64) | null | Its @username, set only when the channel was made public after it was registered (status `public`) |
| `status` | varchar(32) | | `ChannelStatus`: `ok`, `bot_not_admin`, `unreachable`, `public` (it has an @username, so it is not used) |
| `last_checked_at` | timestamptz | | When the bot's rights were last checked |
| `created_at` | timestamptz | default now | |

## Relationships

One-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create, Update | Set or replace the master channel after checking that both the bot and the operator can post there, that it is not a destination channel or listened to, and that it is private | `backend/app/master_channel.py` `register` |
| Read | Show the master channel in the portal | `backend/app/master_channel.py` `of` |
| Update | Re-verify: record the bot's status, whether the channel has been made public, and the current title and username | `backend/app/master_channel.py` `reverify` |
| Delete | The operator removes their master channel | `backend/app/master_channel.py` `remove` |
| Read | Decide where a draft is posted and reviewed, or that it is held | `backend/app/master_channel.py` `usable_chat_id`; `backend/app/review.py` `_acknowledge`, `_show_for_review` |
| Update | Record that the bot can't post there when it refuses a draft | `backend/app/master_channel.py` `record_refusal` |
| Read, Update | On /tick, look again at a master channel that has drafts held for it: check one that didn't work, release the drafts of one that does | `backend/app/master_channel.py` `recheck_held` |
| Read | Refuse the master channel as a destination channel | `backend/app/channels.py` `register` |
| Read | Keep the master channel out of the list of chats that can be listened to | `backend/app/listener/channels.py` `_account_chats` |
| Read | Never pick up posts from the operator's own master channel | `backend/app/listener/pickups.py` `_pick_up` |
| Read | List each operator's master channel status | `backend/app/health.py` `health` |

## Notes

A draft keeps the chat it was recorded with (`drafts.review_chat_id`), so replacing or removing the master channel does not move drafts already posted.
