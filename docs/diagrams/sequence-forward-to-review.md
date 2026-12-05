# Sequence: forward to review

The primary flow, first half (ADR-0001, ADR-0006): the operator forwards a post to the bot, the webhook records it as a draft and acknowledges at once, and a job converts the links and posts the draft in the operator's master channel with review buttons, or holds it when they have no usable master channel. What happens after a button is pressed is in [sequence-review-and-publish.md](sequence-review-and-publish.md).

## Webhook: record the forward

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant TG as Telegram Bot API
    participant API as Backend webhook
    participant DB as PostgreSQL
    participant Jobs as Job queue

    Op->>TG: Forward a post to the bot
    TG->>API: POST /telegram/webhook (update)
    alt Secret token header missing or wrong
        API-->>TG: 401 Invalid secret token
    else Secret matches
        API->>DB: resolve_operator: login_identities JOIN allowlist
        opt Sender is not an operator
            API->>DB: Is the sender an active listener account? (listener_connections)
        end
        alt Stranger, not a forward, or an unsupported kind
            Note over API: Logged only. No reply is sent.
            API-->>TG: 200 ok
        else Operator's forward
            API->>DB: match_forward: a recent listener_pickups row for this origin?
            API->>DB: approval_mode_for: the listened channel's mode, or the manual-forward mode
            alt Part of an album (media_group_id)
                API->>DB: Claim update_id in telegram_updates
                API->>DB: INSERT collecting draft ON CONFLICT DO NOTHING, append to album_parts
                API->>Jobs: defer flush_album in album_quiet_seconds (one per album)
            else Single post
                API->>DB: Claim update_id in telegram_updates
                alt Redelivery inside the dedup window
                    API->>DB: SELECT the draft already made for this update
                else New update
                    API->>DB: INSERT drafts (status converting), link the update to it
                end
                API->>Jobs: defer send_preview (queueing lock per draft)
            end
            API-->>TG: 200 ok
        end
    end
```

## Album assembly

```mermaid
sequenceDiagram
    autonumber
    participant Jobs as Job worker
    participant DB as PostgreSQL

    Jobs->>DB: flush_album: SELECT draft FOR UPDATE
    alt Draft gone or no longer collecting
        Note over Jobs: Nothing to do
    else A part arrived within the quiet period, and the maximum wait has not passed
        Jobs->>Jobs: defer flush_album again for when it is due
    else Parts have stopped arriving
        Jobs->>DB: UPDATE drafts: forwarded_content from the parts, album_parts emptied, status converting
        Jobs->>Jobs: defer send_preview
    end
```

## Job: convert links and show for review

```mermaid
sequenceDiagram
    autonumber
    participant Jobs as Job worker (send_preview)
    participant DB as PostgreSQL
    participant TG as Telegram Bot API
    participant Web as Link targets (HTTP)
    participant Daraz as Daraz affiliate dashboard
    participant MC as Master channel
    actor Op as Operator

    Jobs->>DB: SELECT draft FOR UPDATE (must be converting)
    Jobs->>DB: SELECT master_channels (the operator's, status ok)
    opt A usable master channel
        Jobs->>TG: sendMessage "Converting…"
        TG-->>MC: Acknowledgement
        Jobs->>DB: UPDATE drafts SET review_chat_id, ack_message_id
    end

    Note over Jobs,Web: process_links: find every link and classify it
    loop Each short or unknown link, concurrently
        Jobs->>Web: Follow redirects (LinkExpander)
        Web-->>Jobs: Final URL, or an expansion error
    end
    Jobs->>DB: UPDATE drafts SET processed_content, INSERT link_results
    Note over Jobs: Links back to the source channel are removed. Product links are pending.

    Note over Jobs,Daraz: Converter: pending links, in reading order
    loop Each pending link
        Jobs->>DB: SELECT affiliate_link_cache (user, product_key, not expired)
        alt Cached
            Jobs->>DB: UPDATE link_results SET status cached, affiliate_url
        else Not cached
            Jobs->>DB: SELECT merchant_connections, open the secret with the vault
            alt Not connected, or known to be expired
                Jobs->>DB: UPDATE link_results SET status failed, error
            else Credentials opened
                Note over Jobs: MerchantPacer spaces calls by a random gap
                Jobs->>Daraz: POST link generator (jumpUrl, operator's cookies)
                alt Affiliate link returned
                    Jobs->>DB: UPSERT affiliate_link_cache, UPDATE link_results SET status converted
                    Jobs->>DB: UPDATE merchant_connections SET last_verified_at (first success only)
                else Daraz asks to log in
                    Jobs->>DB: UPDATE merchant_connections SET status expired, INSERT connection_expiries
                    Jobs->>Jobs: defer expiry_alert
                    Jobs->>DB: UPDATE link_results SET status failed (connection expired)
                else Daraz refuses or does not answer
                    Jobs->>DB: UPDATE link_results SET status failed, error
                end
            end
        end
    end

    Jobs->>DB: SELECT draft FOR UPDATE, SELECT link_results
    alt No usable master channel (none set, or its status is not ok)
        Jobs->>DB: UPDATE drafts SET status held
        Jobs->>DB: UPDATE users SET master_channel_alerted_at (only if it was null)
        opt First held draft of this outage
            Jobs->>Jobs: defer master_channel_alert
            TG-->>Op: "⚠ Drafts are waiting…" in the operator chat
        end
    else Auto mode, clean, and never shown
        Note over Jobs: Publishes without review: the publish job posts it in the master channel. See sequence-listening.md.
    else Goes to review
        Jobs->>TG: sendMessage, a media send or sendMediaGroup (the converted post)
        alt The bot can't post there (removed, rights lost, channel gone)
            Jobs->>DB: UPDATE master_channels SET status, UPDATE drafts SET status held
            Note over Jobs: Alerted once, as above
        else Posted
            TG-->>MC: The draft's post
            Jobs->>DB: UPDATE drafts SET preview_message_ids, publishable_content
            Jobs->>TG: sendMessage (link summary with review buttons)
            TG-->>MC: Summary: Publish now and Reject, or Retry, Publish anyway and Reject when links failed
            Jobs->>DB: UPDATE drafts SET summary_message_id
            Jobs->>TG: deleteMessage (the acknowledgement)
            Jobs->>DB: UPDATE drafts SET status ready
        end
    end
```

## Held drafts are released

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant API as Portal API / tick
    participant DB as PostgreSQL
    participant Jobs as Job queue
    participant TG as Telegram Bot API

    alt The operator sets a master channel, or presses Re-verify
        Op->>API: PUT /api/master-channel, or POST /api/master-channel/verify
    else The scheduled check
        API->>DB: SELECT master_channels not ok that have held drafts
    end
    API->>TG: getChat, getChatMember (may the bot post?)
    API->>DB: UPDATE master_channels SET status
    opt Status ok
        API->>DB: SELECT held drafts FOR UPDATE, oldest first
        loop Each held draft
            alt Older than the operator's catch-up window
                API->>DB: DELETE the draft
            else Recent
                API->>DB: UPDATE drafts SET status converting
                API->>Jobs: defer send_preview
            end
        end
        API->>DB: UPDATE users SET master_channel_alerted_at = null
        opt Some were deleted
            API->>Jobs: defer held_drafts_note
            TG-->>Op: "…skipped N drafts held longer than M min." in the operator chat
        end
    end
```

## A post edited in the master channel

```mermaid
sequenceDiagram
    autonumber
    actor Ed as Operator, or an admin who may edit
    participant TG as Telegram Bot API
    participant API as Backend webhook
    participant DB as PostgreSQL
    participant Jobs as Job queue

    Ed->>TG: Edit a draft's post in the master channel
    TG->>API: POST /telegram/webhook (edited_channel_post: the post as it is now)
    API->>DB: SELECT draft by review_chat_id and preview_message_ids FOR UPDATE
    alt No such draft, not ready, or nothing changed
        Note over API: Ignored
    else A waiting draft
        API->>DB: UPDATE drafts SET publishable_content (as edited), hand_edited
        API->>Jobs: defer redraw_summary (one waiting per draft)
        Jobs->>TG: editMessageText (summary: "Edited by hand", Publish now and Reject)
    end
    API-->>TG: 200 ok
```

## Notes

- Source: `backend/app/master_channel.py`, `backend/app/telegram/webhook.py`, `backend/app/drafts.py`, `backend/app/albums.py`, `backend/app/review.py`, `backend/app/links/drafts.py`, `backend/app/links/pipeline.py`, `backend/app/links/conversion.py`, `backend/app/links/daraz.py`.
- The webhook does no slow work. Everything that calls Telegram or a merchant runs in a job, in the worker inside the same web process.
- Each step of `send_preview` is committed as it finishes, so a retried job does not send the post or summary twice.
- A draft's review chat is fixed when it is first posted. Drafts shown in the operator chat before master channels keep it and are reviewed there; no new draft is.
- Telegram does not say who edited a channel post, and does not report deletions.
- A failed link is published with its clean URL (no affiliate credit) unless the operator retries it.
- Simplified: the album path's dedup and row locking, and the job retry policy (transient Telegram errors with backoff, at most 3 retries), are not drawn. Daraz is the only merchant adapter in the code today.
