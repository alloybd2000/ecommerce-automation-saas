# Sequence: portal login

How an operator logs in to the portal with their Telegram account (ADR-0004), how every later request is authenticated, and how logout works. There is no password and no token refresh: the session is a random token in an HTTP-only cookie, looked up in the database on each request.

## Log in with Telegram

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant Portal as Portal (React)
    participant Widget as Telegram Login Widget
    participant API as Backend (FastAPI)
    participant DB as PostgreSQL

    Op->>Portal: Open the portal
    Portal->>API: GET /api/me
    API-->>Portal: 401 Not logged in
    Portal->>API: GET /api/auth/config
    API-->>Portal: telegram_bot_username, telegram_bot_id
    Op->>Widget: Confirm login in Telegram
    Widget-->>Portal: Signed login data (id, names, auth_date, hash)
    Portal->>API: POST /api/auth/telegram (JSON)
    Note over API: require_json refuses non-JSON bodies (415)
    API->>API: verify_telegram_login: HMAC-SHA256 with the bot token, auth_date fresh

    alt Hash wrong, or data too old
        API-->>Portal: 401 Telegram login could not be verified
    else Data genuine
        API->>DB: DELETE expired used_telegram_logins
        API->>DB: INSERT used_telegram_logins (hash) ON CONFLICT DO NOTHING
        alt Hash already used (replay)
            API-->>Portal: 401 Telegram login could not be verified
        else First use
            API->>DB: SELECT allowlist WHERE telegram_user_id
            alt Not allowlisted
                API-->>Portal: 403 This Telegram account is not allowed yet
            else Allowlisted
                API->>DB: SELECT login_identities (telegram, id)
                alt Returning operator
                    API->>DB: UPDATE users SET display_name
                else First login
                    API->>DB: INSERT users, INSERT login_identities
                end
                API->>DB: INSERT portal_sessions (sha256 of token, csrf_token, expires_at)
                API-->>Portal: 200 id, display_name, csrf_token + Set-Cookie session (HttpOnly, Secure, SameSite=Lax)
            end
        end
    end
```

## Authenticated requests and logout

```mermaid
sequenceDiagram
    autonumber
    participant Portal as Portal (React)
    participant API as Backend (FastAPI)
    participant DB as PostgreSQL

    Note over Portal,API: Any read, for example GET /api/channels
    Portal->>API: Request with the session cookie
    API->>DB: SELECT portal_sessions JOIN users, login_identities, allowlist WHERE token_hash AND expires_at in the future
    alt No live session (expired, logged out, or taken off the allowlist)
        API-->>Portal: 401 Not logged in
    else Session found
        API-->>Portal: 200 with the operator's data
    end

    Note over Portal,API: Any change (POST, PUT, DELETE)
    Portal->>API: Request with the cookie and X-CSRF-Token
    API->>DB: Same session lookup
    alt Header missing or not the session's csrf_token
        API-->>Portal: 403 Missing or invalid CSRF token
    else Token matches
        API-->>Portal: Result of the change
    end

    Note over Portal,API: Logout
    Portal->>API: POST /api/auth/logout with the cookie and X-CSRF-Token
    API->>DB: Session lookup
    opt Session still live
        API->>API: Check the CSRF token (403 if wrong)
        API->>DB: DELETE portal_sessions WHERE token_hash
    end
    API-->>Portal: 204 and the cookie cleared
```

## Notes

- Source: `backend/app/portal/api.py`, `backend/app/portal/sessions.py`, `backend/app/identity.py`, `portal/src/TelegramLoginButton.tsx`.
- The session lookup joins the allowlist, so removing an operator from the allowlist ends their sessions at once without touching `portal_sessions`.
- Simplified: the widget's own exchange with Telegram's servers is shown as one step. The backend never calls Telegram during login; it only checks the signature.
- An account that is not allowlisted can ask for access. See [sequence-access-request.md](sequence-access-request.md).
