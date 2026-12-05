# Research: TempChannel1 set to Manual review, but its posts auto-publish

Date: 2026-12-05. Status: research note. No code has been changed.

## Question

The listened channel **TempChannel1** (Guest in the portal) has its Approval mode set to
*Manual review*. Every post picked up from it was still published to all four destination
channels with no review. Why?

## Short answer

**This is a real bug in how listener forwards are matched. It has nothing to do with the
dropdown, the Guest role or timing.**

1. The dropdown setting was saved. `listened_channels` has exactly one TempChannel1 row,
   with `approval_mode = manual` and `listening = t`.
2. Every TempChannel1 post was itself **a forward from another channel**, "Daraz Unique
   Offer" (`-1004311315158`). When the listener forwards such a post to the bot,
   Telegram keeps the *original* origin. So the bot receives
   `forward_origin = {type: channel, chat.id: -1004311315158, message_id: 756…775}`
   instead of TempChannel1 (`-1005705337321`, messages 7–17).
3. `match_forward` looks for a pickup by `chat_id` and `message_id` taken from
   `forward_origin` (`backend/app/listener/pickups.py:299-303`). It finds none, so the
   webhook treats the post as **a forward the operator made by hand**, with
   `listened_channel_id = NULL` (`backend/app/telegram/webhook.py:75-82`).
4. With no channel, `approval_mode_for` falls back to the operator's hand-forward mode
   (`backend/app/publishing_settings.py:81-89`). For this operator that mode is
   `auto_when_clean`. Every draft was therefore created in auto mode and published at once
   (`backend/app/review.py:229-269`).
5. The DB confirms it: every TempChannel1 pickup has `matched = 0`. The one pickup from an
   original (not re-forwarded) post, from Mystery Box Update, has `matched = 1`.

Confidence: high. The raw webhook bodies (from the ngrok inspector), the pickups table and
the code path all agree.

Side effects of the same bug:
- These drafts are announced as auto-published from "your forward" instead of
  "TempChannel1".
- The listener's copies are never deleted from its chat with the bot, because the delete
  job is only queued on a match.
- If the original source channel were also listened, a re-forward could be matched to
  that channel's pickup and take its approval mode.

## Evidence

### 1. Backend logs (container started 2026-12-04T20:37:06Z)

Pickups, drafts and decisions for TempChannel1 (`chat_id -1005705337321`). Every
TempChannel1 post went through `app.review` "auto-publishing". None was "shown for review"
and no "review summary sent" appears:

| pickup (UTC) | message_id | draft_id | decision | finished |
|---|---|---|---|---|
| 20:38:55 | 10 | ed929340-… | 20:39:04 auto-publishing | 20:39:07 published, sent 4/4 |
| 20:40:33 | 11 | 3692e68d-… | 20:40:35 auto-publishing | 20:40:38 published, 4/4 |
| 20:48:50 | 12 | fa63a631-… | 20:48:53 auto-publishing | 20:48:55 published, 4/4 |
| 20:49:13 | 14 | 1683e5b3-… | 20:49:21 auto-publishing | 20:49:26 published, 4/4 |
| 20:49:17 | 15 | af415407-… | 20:49:24 auto-publishing | 20:49:29 published, 4/4 |
| 20:51:49 | 16 | 7db6aa4a-… | 20:51:51 auto-publishing | 20:51:53 published, 4/4 |
| 20:57:02 | 17 | 69d51772-… | 20:57:04 auto-publishing | 20:57:06 published, 4/4 |

Example sequence:

```
2026-12-04T20:57:02 app.listener.pickups listened post forwarded to the bot {chat_id: -1005705337321, message_id: 17}
2026-12-04T20:57:02 app.telegram.webhook forward recorded {draft_id: 69d51772-…}
2026-12-04T20:57:03 app.links.drafts links processed {links: 2}
2026-12-04T20:57:04 app.review auto-publishing {draft_id: 69d51772-…}
2026-12-04T20:57:06 app.publishing draft finished {status: published, sent: 4, channels: 4}
```

The `tick` and `telegram-webhook` containers exited about 2 hours before this. They played
no part.

### 2. DB (read-only queries)

```sql
select id, chat_id, title, kind, listening, approval_mode, last_seen_message_id, updated_at
from listened_channels order by updated_at;
```
There is exactly one TempChannel1 row: `9df5cce7-27fd-4889-8213-173a3fc19273 | -1005705337321 |
TempChannel1 | channel | t | manual | 17 | 2026-12-04 20:57:02`. So the row has no
duplicate and the mode is `manual`.

`updated_at` also changes when `last_seen_message_id` is bumped, so it can't show when the
mode was switched. That doesn't matter here: the channel's mode was never consulted (see
§4). The other listened channels are Mr Tech Bd Official, Gadget Golpo, Daraz Offer & Help,
Daraz Best Deals and Mystery Box Update, all `auto_when_clean`, plus Aff-Mas-pub-1, which
is not listening. "Daraz Unique Offer" is **not** a listened channel.

```sql
select manual_forward_approval_mode, catch_up_minutes, auto_publish_limit, updated_at
from publishing_settings;
```
`auto_when_clean | 30 | 200 | 2026-12-04 18:37:00`. This is the hand-forward mode, and it
is the one the drafts actually got.

```sql
select listened_channel_id, chat_id, message_id, picked_up_at, attempted_at, matched
from listener_pickups order by picked_up_at desc;
```
| listened channel | message_id | picked_up_at | matched |
|---|---|---|---|
| TempChannel1 | 17, 16, 15, 14, 12, 11, 10 | 20:38–20:57 | **0** for all |
| Mystery Box Update | 13752 | 20:20:18 | **1** |
| TempChannel1 | 9, 8, 7, 4 | 19:23–20:20 | **0** for all |

```sql
select at from auto_publish_events order by at;
```
There are 11 events (20:16:51 … 20:57:03). Each matches a TempChannel1 auto-publish, plus
the Mystery Box one at 20:20:21.

`drafts` and `deliveries` are empty, which is expected: finished drafts are deleted, and
deliveries cascade with them (`backend/app/models.py:443-446`, `:230-240`). So each
draft's stored `approval_mode` can't be read back. The logs, the pickups and the events
stand in for them.

### 3. What the bot actually received (ngrok inspector, `GET localhost:4040/api/requests/http`)

Only the sender and `forward_origin` of each webhook body were extracted. The secret header
and the message text are not reproduced here.

```
20:57:02  from 9158861607  origin {type: channel, chat.id: -1004311315158 "Daraz Unique Offer", message_id: 768}
20:51:49  from 9158861607  origin {… -1004311315158, message_id: 759}
20:49:17  from 9158861607  origin {… -1004311315158, message_id: 756}
20:49:13  from 9158861607  origin {… -1004311315158, message_id: 757}
20:48:51  from 9158861607  origin {… -1004311315158, message_id: 759}
20:40:34  from 9158861607  origin {… -1004311315158, message_id: 768}
20:38:55  from 9158861607  origin {… -1004311315158, message_id: 765}
20:20:18  from 9158861607  origin {… -1001881788087 "Mystery Box Update", message_id: 13752}   <- matched
20:20:01 / 20:18:28 / 20:16:37  origin {… -1004311315158, message_id: 770 / 772 / 775}
```

The sender is the same listener account every time. The only difference between the
matched and unmatched forwards is the origin chat. TempChannel1's posts are re-forwards of
Daraz Unique Offer posts, and some (759, 768) were reposted twice.

### 4. Code path

- **Portal save** works as intended. `PUT /api/listener/channels/{chat_id}`
  (`backend/app/portal/listener.py:164-178`) calls `channels.update_channel`
  (`backend/app/listener/channels.py:168`), and the DB row says `manual`.
- **Pickup** (`backend/app/listener/pickups.py:194-204`) stores the *listened* channel's
  `chat_id`, `message_ids`, and `origin_date = post.date`. `ChannelPost`
  (`backend/app/listener/mtproto.py:51-62`, built at
  `backend/app/listener/telethon_mtproto.py:192-212`) records nothing about the post's own
  forward header (`fwd_from`). Its comment, "what the bot sees as the forward's origin
  date", is wrong for re-forwarded posts.
- **Match** (`backend/app/listener/pickups.py:297-309`): for a `channel` origin it requires
  `ListenerPickup.chat_id == origin.chat.id` and `message_ids ∋ origin.message_id`. A
  re-forward carries the source channel's chat and message, so nothing matches and it
  returns `None`. The date fallback (lines 304-307) only runs for non-channel origins and
  only for GROUP listened channels.
- **Mode** (`backend/app/telegram/webhook.py:82-85`, then
  `backend/app/publishing_settings.py:76-89`): with `listened_channel_id = None` the draft
  gets `manual_forward_approval_mode`, which is `auto_when_clean`. The draft stores that
  mode at creation (`backend/app/drafts.py:93,137`).
- **Decision** (`backend/app/review.py:229-269`): the mode is auto, the links are clean and
  destinations exist, so it takes a slot, calls `publishing.start` and logs
  "auto-publishing". `auto_published_from` becomes "your forward" (line 259) because there
  is no listened channel.

### 5. Hypotheses ruled out

- *Dropdown not saved, or a duplicate row*: there is one row, it is `manual`, and
  `UNIQUE(user_id, chat_id)` (`backend/app/models.py:362`) prevents duplicates.
- *Drafts created before the switch to Manual*: the channel's mode was never read for any
  of these drafts, because they all had `listened_channel_id = NULL`.
- *Guest role*: the role is only a display label (`backend/app/listener/channels.py:114`)
  and plays no part in matching or mode selection.
- *10-minute window*: forwards reached the bot about 1 s after `attempted_at`, well inside
  `listener_pickup_match_seconds = 600` (`backend/app/config.py:107`).

## Proposed fix (not applied)

1. **Record the origin the bot will see.** In `_post`
   (`backend/app/listener/telethon_mtproto.py:192-212`), read `first.fwd_from`. If the
   post is a forward of a channel post (`fwd_from.from_id` is a `PeerChannel` and
   `fwd_from.channel_post` is set), add `origin_chat_id` (Bot-API form, `-100…`) and
   `origin_message_id` to `ChannelPost`. In every case, set `date` from `fwd_from.date`
   when present, since that is what `forward_origin.date` carries.
2. **Store it on the pickup.** Add nullable `origin_chat_id` / `origin_message_ids` columns
   to `listener_pickups` (new migration). They default to the listened chat and its
   message IDs.
3. **Match on it.** In `match_forward` (`backend/app/listener/pickups.py:299-303`), match a
   `channel` origin against the stored origin columns. For any other origin
   (`user`/`hidden_user`/`chat` from a re-forwarded post), fall back to `origin_date`
   regardless of the listened channel's kind. The `attempted_at` window and the `matched`
   counter keep that fallback narrow.
4. **Fail safe.** Consider logging at WARNING when the listener account itself sends a
   forward that matches no pickup. Today it is silently treated as a hand forward. Also add
   `listened_channel_id` and `approval_mode` to the "forward recorded" log line
   (`backend/app/telegram/webhook.py:120`), so this is visible in logs next time.
5. **Test.** Add a `match_forward` test where the listened post is itself a forward from
   another channel, and a webhook test asserting that such a draft takes the listened
   channel's `manual` mode.

**Workaround until fixed:** set the operator's hand-forward Approval mode to *Manual*.
Unmatched listener forwards then wait for review. Alternatively, post to TempChannel1 as
original messages (copy, not forward).
