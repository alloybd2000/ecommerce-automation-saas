# Sequence: access request

Someone who is not allowlisted types their Telegram ID on the portal's login page. The bot tells the system owner, who approves or declines with a button. The ID is typed, not proven, so a request grants nothing by itself: logging in still needs that Telegram account.

```mermaid
sequenceDiagram
    autonumber
    actor Visitor
    participant Portal as Portal (React)
    participant API as Backend (FastAPI)
    participant DB as PostgreSQL
    participant Jobs as Job worker (Procrastinate)
    participant TG as Telegram Bot API
    actor Owner as System owner

    Visitor->>Portal: Type a Telegram ID
    Portal->>API: POST /api/access-requests (telegram_id)
    API->>DB: SELECT allowlist WHERE telegram_user_id
    alt Already allowlisted
        API-->>Portal: 202 (nothing recorded)
    else Not allowlisted
        API->>DB: COUNT access_requests in the last hour
        alt Hourly cap reached
            API-->>Portal: 429 Too many access requests
        else Under the cap
            API->>DB: INSERT access_requests ON CONFLICT DO NOTHING
            opt Row was new
                API->>Jobs: defer access_request_alert
            end
            API-->>Portal: 202 (same answer in every case)
        end
    end

    Jobs->>DB: SELECT access_requests FOR UPDATE
    Note over Jobs: Stops if the request is gone, already notified, or OWNER_TELEGRAM_ID is not set
    Jobs->>TG: sendMessage to the owner with Approve and Decline buttons
    TG-->>Owner: Alert in the owner's chat with the bot
    Jobs->>DB: UPDATE access_requests SET notified_at

    Owner->>TG: Press Approve or Decline
    TG->>API: POST /telegram/webhook (callback_query)
    Note over API: X-Telegram-Bot-Api-Secret-Token must match, else 401
    alt Presser is not the owner
        API->>Jobs: defer answer_button (Only the system owner can do this)
    else Approve
        API->>DB: INSERT allowlist ON CONFLICT DO NOTHING
        API->>DB: DELETE access_requests
        API->>Jobs: defer answer_button (Approved), defer edit_message
    else Decline
        API->>DB: DELETE access_requests RETURNING
        API->>Jobs: defer answer_button (Declined), defer edit_message
    end
    API-->>TG: 200 ok
    Jobs->>TG: answerCallbackQuery, editMessageText (decision, buttons removed)
```

## Notes

- Source: `backend/app/access_requests.py`, `backend/app/portal/api.py`, `backend/app/telegram/webhook.py`.
- The 202 answer is identical whether the ID is new, already requested or already allowlisted, so the endpoint reveals nothing about who has access.
- A second press on a request that was already declined answers "This request was already handled." Approving always allowlists, even after a decline.
- Simplified: job retries are not drawn. A transient Telegram error retries the alert with backoff; a permanent one (the owner never started the bot) is logged and dropped.
