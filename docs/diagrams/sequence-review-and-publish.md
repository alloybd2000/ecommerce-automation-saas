# Sequence: review and publish

The primary flow, second half: the operator presses a review button under the preview, and the publisher sends the draft to each destination channel at most once, reports the result and deletes the draft. The first half is in [sequence-forward-to-review.md](sequence-forward-to-review.md).

## Button press

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant TG as Telegram Bot API
    participant API as Backend webhook
    participant DB as PostgreSQL
    participant Jobs as Job queue

    Op->>TG: Press a review button
    TG->>API: POST /telegram/webhook (callback_query, data "action:draft_id")
    API->>DB: resolve_operator (presser)
    API->>DB: SELECT draft FOR UPDATE
    alt Draft gone, not the presser's, or not ready
        API->>Jobs: defer answer_button (short notice, nothing changes)
    else Publish now, or Publish anyway
        API->>DB: SELECT channels of the operator
        alt No destination channels
            API->>Jobs: defer answer_button (Register a destination channel first)
        else Has channels
            API->>DB: INSERT deliveries (one per channel, queued), UPDATE drafts SET status publishing
            API->>Jobs: defer publish (announce), defer answer_button (Publishing…)
        end
    else Retry
        API->>DB: UPDATE link_results SET status pending WHERE failed
        API->>DB: UPDATE drafts SET status converting
        API->>Jobs: defer send_preview, defer answer_button (Retrying…)
    else Reject
        API->>DB: DELETE drafts (link results cascade)
        API->>Jobs: defer edit_message (Rejected), defer answer_button (Rejected.)
    end
    API-->>TG: 200 ok
```

## Publish job

```mermaid
sequenceDiagram
    autonumber
    participant Jobs as Job worker (publish)
    participant DB as PostgreSQL
    participant TG as Telegram Bot API
    participant Ch as Destination channels
    actor Op as Operator

    opt First attempt after a button press
        Jobs->>TG: editMessageText summary to "Publishing to N channels…"
    end
    Jobs->>DB: UPDATE deliveries SET status unknown WHERE sending for longer than the send timeout

    loop Until no delivery is queued
        Jobs->>DB: SELECT queued deliveries FOR UPDATE SKIP LOCKED
        alt Every queued delivery must wait for the rate limit
            Note over Jobs: A short wait is slept out. A longer one re-queues the job and frees the worker.
        else One may go now
            Jobs->>DB: UPDATE deliveries SET status sending, claimed_at, attempts + 1
            Note over Jobs,DB: Committed before anything is sent
            alt Channel was removed
                Jobs->>DB: UPDATE deliveries SET status failed (channel removed)
            else Channel exists
                Jobs->>TG: getChatMember (can the bot still post?)
                Jobs->>DB: UPDATE channels SET status, last_checked_at
                alt Bot is not an admin, or the channel is unreachable
                    Jobs->>DB: UPDATE deliveries SET status failed
                else Bot can post
                    Jobs->>TG: sendMessage, a media send or sendMediaGroup
                    alt Sent
                        TG-->>Ch: Post appears
                        Jobs->>DB: UPDATE deliveries SET status sent, message_ids
                    else Unclear whether it went out
                        Jobs->>DB: UPDATE deliveries SET status unknown
                    else Refused before sending, transient
                        Jobs->>DB: UPDATE deliveries SET status queued
                        Note over Jobs: The error is re-raised and the job retries later
                    else Refused for good
                        Jobs->>DB: UPDATE deliveries SET status failed (and the channel's status if it is the cause)
                    end
                end
            end
        end
    end

    Jobs->>DB: SELECT draft FOR UPDATE, SELECT deliveries
    alt A delivery is still sending (another process)
        Jobs->>Jobs: defer publish again after the send timeout
    else All finished
        alt Reviewed draft
            Jobs->>Jobs: defer edit_message (result per channel)
        else Auto-published draft
            Jobs->>Jobs: defer auto_result
        end
        Jobs->>DB: DELETE drafts (deliveries and link results cascade)
        Jobs->>TG: editMessageText or sendMessage with the result
        TG-->>Op: "Published to N channels ✓", or a line per channel
    end
```

## Notes

- Source: `backend/app/review.py`, `backend/app/publishing.py`, `backend/app/telegram/rate_limit.py`, `backend/app/jobs.py`.
- At most once: a delivery is committed as `sending` before its post is sent, and is sent again only when the send certainly did not happen. When that is unclear it is reported as `unknown` ("may have been posted; check the channel") instead of risking a second post.
- Never stuck: the publish job retries every error, and if it still gives up, startup and `/tick` queue it again for any draft left in `publishing`. See [sequence-background-jobs.md](sequence-background-jobs.md).
- The draft's final status (`published`, `partially_published`, `failed`, `unconfirmed`, `rejected`) is logged as the row is deleted; it is never stored.
- Simplified: the last-attempt handling of the retry policy and the per-channel and whole-bot rate-limit arithmetic are reduced to one branch each.
