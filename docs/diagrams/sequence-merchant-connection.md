# Sequence: merchant connection

The operator connects a merchant (Daraz is the only one in the code) by pasting the cookies of their logged-in affiliate dashboard into the portal. The backend seals them, and uses them only to call the merchant's link generator as that operator. Requests carry the session cookie and CSRF token described in [sequence-auth.md](sequence-auth.md).

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant Portal as Portal (React)
    participant API as Backend (FastAPI)
    participant Vault as Vault
    participant DB as PostgreSQL
    participant Daraz as Daraz affiliate dashboard
    participant Jobs as Job queue

    Note over Op,Jobs: Save the cookies
    Op->>Portal: Paste the Cookie-Editor export
    Portal->>API: PUT /api/connections/daraz (cookies)
    API->>API: adapter.credentials_from(pasted)
    alt Paste is not usable cookies
        API-->>Portal: 422 with the reason
    else Encryption key not set
        API-->>Portal: 503 The server can't store connections yet
    else Accepted
        API->>Vault: seal(credentials, bound to user and merchant)
        API->>DB: UPSERT merchant_connections (secret, status active, connected_at, expiry fields cleared)
        API->>DB: DELETE affiliate_link_cache for this merchant
        opt Listened posts were skipped while it was expired
            API->>DB: UPDATE merchant_connections SET skipped_while_expired 0 RETURNING the count
            API->>Jobs: defer skipped_while_expired_note
        end
        API-->>Portal: 200 status active (never the credentials)
    end

    Note over Op,Jobs: Test connection
    Op->>Portal: Press Test connection
    Portal->>API: POST /api/connections/daraz/test
    API->>DB: SELECT merchant_connections
    alt Not connected
        API-->>Portal: 409 Paste your cookies first
    else Connected
        API->>Vault: open(secret)
        API->>Daraz: POST link generator (the adapter's test product, operator's cookies)
        alt Affiliate link returned
            API->>DB: UPDATE merchant_connections SET status active, last_verified_at, expiry cleared
            API-->>Portal: 200 connection, affiliate_url
        else Daraz asks to log in
            API->>DB: UPDATE merchant_connections SET status expired, expired_at, last_error
            API->>DB: INSERT connection_expiries
            API->>Jobs: defer expiry_alert
            API-->>Portal: 200 connection expired, error
        else Daraz refuses or does not answer
            API->>DB: UPDATE merchant_connections SET last_error
            API-->>Portal: 200 connection, error
        end
    end

    Note over Op,Jobs: Disconnect
    Op->>Portal: Press Disconnect
    Portal->>API: DELETE /api/connections/daraz
    API->>DB: DELETE merchant_connections, DELETE affiliate_link_cache for this merchant
    API-->>Portal: 204
```

## Notes

- Source: `backend/app/portal/connections.py`, `backend/app/connections.py`, `backend/app/links/daraz.py`, `backend/app/vault.py`.
- Every write that records what a call to the merchant showed is conditional on `connected_at`, so cookies pasted during a call are never marked with what the old ones showed.
- Cached affiliate links are dropped on save and on disconnect, because new credentials may belong to a different affiliate account.
- An expiry is also found during link conversion ([sequence-forward-to-review.md](sequence-forward-to-review.md)) and by the periodic session check ([sequence-background-jobs.md](sequence-background-jobs.md)). All three end in the same `record_expired` and one alert.
- Simplified: `GET /api/connections/{merchant}` (read the status) is not drawn, and an unknown merchant in the path answers 404 before anything else.
