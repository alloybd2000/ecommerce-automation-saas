# Sequence: listening and auto-publish

The listener runs inside the web process as the operator's own Telegram account. When a listened channel posts something with a merchant link, the listener forwards it to the bot, the webhook recognises the forward as a pickup, and the draft then follows the normal pipeline. A clean draft in auto mode publishes without review.

## Listened post to draft

```mermaid
sequenceDiagram
    autonumber
    participant Src as Listened channel
    participant MT as Telegram (MTProto)
    participant L as Listener runtime
    participant DB as PostgreSQL
    participant TG as Telegram Bot API
    participant API as Backend webhook
    participant Jobs as Job queue

    Src->>MT: New post
    MT->>L: on_post (ChannelPost)
    alt Chat is not in the operator's in-memory listened set
        Note over L: Ignored
    else Listened chat
        L->>DB: SELECT listened_channels (listening), UPDATE listener_connections SET last_post_at
        alt A destination channel, no merchant link, the bot's own post, or the operator is off the allowlist
            Note over L: Skipped, no pickup
        else Worth forwarding
            L->>DB: INSERT listener_pickups ON CONFLICT DO NOTHING (origin chat, message IDs, date)
            alt Already picked up (heard twice)
                Note over L: Skipped
            else Every merchant in the post has an expired connection
                L->>DB: UPDATE merchant_connections SET skipped_while_expired + 1
                Note over L: Skipped. The pickup row stays so it is counted once.
            else Forward it
                L->>DB: UPDATE listener_pickups SET attempted_at
                L->>MT: forward(post) to the bot
                alt FloodWait, short
                    Note over L: Sleeps and tries again, at most 3 attempts
                else Refused, or the wait is too long
                    L->>DB: DELETE listener_pickups
                else Forwarded
                    MT-->>L: IDs of the forwarded copies
                    L->>DB: UPDATE listener_pickups SET forwarded_message_ids
                end
            end
        end
        L->>DB: UPDATE listened_channels SET last_seen_message_id
    end

    Note over TG,API: The bot receives the forward as an ordinary update
    TG->>API: POST /telegram/webhook (message from the listener account)
    API->>DB: resolve_operator, else listener_owner: whose active listener is the sender?
    API->>DB: match_forward: SELECT listener_pickups FOR UPDATE by origin, matched + 1
    API->>DB: approval_mode_for: the listened channel's approval_mode
    API->>DB: INSERT drafts (listened_channel_id, approval_mode, operator_chat_id = the operator's own chat)
    API->>Jobs: defer send_preview
    opt The listener has recorded the copy's IDs
        API->>Jobs: defer delete_listener_forward
    end
    API-->>TG: 200 ok
    Jobs->>L: delete_forward
    L->>MT: delete_own (the copy in the listener's chat with the bot)
```

## Auto-publish when clean

This replaces the review branch at the end of `send_preview`, after the links are converted (see [sequence-forward-to-review.md](sequence-forward-to-review.md)).

```mermaid
sequenceDiagram
    autonumber
    participant Jobs as Job worker
    participant DB as PostgreSQL
    participant TG as Telegram Bot API
    actor Op as Operator

    Jobs->>DB: SELECT draft FOR UPDATE, SELECT link_results
    alt Manual mode, a failed link, text over Telegram's limit, or already shown
        Note over Jobs: Shown for review as usual
    else Auto mode and clean
        Jobs->>DB: SELECT channels (any destination?)
        alt No destination channels
            Note over Jobs: Shown for review
        else Has destinations
            Jobs->>DB: SELECT users FOR NO KEY UPDATE, COUNT auto_publish_events in the window
            alt Limit reached
                Jobs->>DB: UPDATE drafts SET approval_mode manual, review_note "Auto-publish limit reached"
                Note over Jobs: Shown for review with the note
            else Under the limit
                Jobs->>DB: INSERT auto_publish_events
                Jobs->>DB: INSERT deliveries, UPDATE drafts SET status publishing, auto_published_from
                Jobs->>TG: deleteMessage (the "Converting…" acknowledgement)
                Jobs->>Jobs: defer publish
            end
        end
    end

    Note over Jobs,TG: publish job runs as in sequence-review-and-publish.md
    Note over Jobs,TG: Before its first delivery, the publish job posts the draft in the master channel with "Publishing…" under it
    alt Delivered to every channel
        Jobs->>TG: editMessageText "✅ Auto-published … from the channel → N/N channels"
    else Anything else
        Jobs->>TG: editMessageText with the per-channel result
    end
    TG-->>Op: Result under the post in the master channel
```

## Catch-up after downtime

```mermaid
sequenceDiagram
    autonumber
    participant L as Listener runtime
    participant DB as PostgreSQL
    participant MT as Telegram (MTProto)
    participant Jobs as Job queue
    participant TG as Telegram Bot API
    actor Op as Operator

    Note over L: On every connect and reconnect
    L->>DB: SELECT listener_connections, open the session with the vault
    L->>MT: connect(session), listen
    MT-->>L: on_ready
    L->>DB: SELECT publishing_settings.catch_up_minutes
    L->>DB: SELECT listened_channels (listening, last_seen_message_id set)
    loop Each listened channel
        L->>MT: history(chat, after last_seen_message_id)
        MT-->>L: Missed posts, oldest first
        loop Each missed post
            alt Older than the catch-up window
                L->>DB: UPDATE listened_channels SET last_seen_message_id
                Note over L: Counted as skipped if it would have been forwarded
            else Within the window
                Note over L: Handled as if heard live (handle_post above)
            end
        end
    end
    opt Some posts were skipped
        L->>Jobs: defer catch_up_note
        Jobs->>TG: sendMessage "Listener was offline about … skipped N posts older than M min."
        TG-->>Op: Note in the operator chat
    end

    alt Telegram ended the session (at any point)
        L->>DB: UPDATE listener_connections SET status expired, expired_at, last_error
        L->>Jobs: defer listener_expiry_alert
        Note over L: This operator's listener stops until they log in again
    else Connection dropped
        Note over L: Reconnects with exponential backoff, up to 300 s
    end
```

## Notes

- Source: `backend/app/listener/runtime.py`, `backend/app/listener/pickups.py`, `backend/app/listener/catch_up.py`, `backend/app/telegram/webhook.py`, `backend/app/review.py`, `backend/app/publishing_settings.py`.
- The pickup is how the webhook tells the listener's forward from one the operator made by hand, even when the listener is the operator's own account. Each pickup message is matched once.
- A channel origin is matched by chat and message ID; a group's post, or a repost of a person, carries only a date and is matched by that.
- The forward and the webhook race: whichever finishes second queues the deletion of the listener's copy. Only the webhook-second case is drawn.
- Drafts and results go to the operator's master channel (ADR-0006); alerts and notes go to the operator's own chat with the bot, not the listener account's.
- Simplified: album parts from a listened channel go through the album path, and each part matches the same pickup.
