# Sequence: destination channel registration

The operator registers a Telegram channel the bot will publish to. Both the bot and the operator must be admins who can post there, so nobody can publish into a channel that is not theirs. Requests carry the session cookie and CSRF token described in [sequence-auth.md](sequence-auth.md).

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant Portal as Portal (React)
    participant API as Backend (FastAPI)
    participant DB as PostgreSQL
    participant TG as Telegram Bot API

    Op->>Portal: Enter the channel's @username or chat ID
    Portal->>API: POST /api/channels (channel)
    API->>DB: SELECT login_identities (the operator's Telegram user ID)
    alt Not an @username or a chat ID
        API-->>Portal: 422 Enter the channel's @username or chat ID
    else Reference parsed
        API->>TG: getChat
        alt Telegram refuses, or the chat is not a channel
            API-->>Portal: 422 (unreachable, or not a channel)
        else It is a channel
            API->>TG: getChatMember (the bot)
            alt Bot is not an admin with Post messages
                API-->>Portal: 422 The bot isn't an admin of this channel
            else Bot can post
                API->>TG: getChatMember (the operator)
                alt Operator is not an admin with Post messages
                    API-->>Portal: 422 You aren't an admin of this channel
                else Operator can post
                    API->>DB: INSERT channels (status ok) ON CONFLICT DO NOTHING
                    API->>DB: UPDATE listened_channels SET listening false for this chat
                    alt Already registered
                        API-->>Portal: 409 This channel is already registered
                    else New
                        API-->>Portal: 201 the channel
                    end
                end
            end
        end
    end
```

## Notes

- Source: `backend/app/portal/channels.py`, `backend/app/channels.py`.
- A destination channel is never listened to: the listener would pick up the bot's own posts and publish them again, so registering one switches its listening off.
- When Telegram does not answer at all (network error, rate limit, server error), any of the three calls ends in 502 "Telegram didn't answer. Please try again."
- Not drawn: `POST /api/channels/{id}/verify` repeats `getChat` and the bot's `getChatMember` and records the status, and `DELETE /api/channels/{id}` removes the channel. The publisher also re-checks the bot's rights before every send.
