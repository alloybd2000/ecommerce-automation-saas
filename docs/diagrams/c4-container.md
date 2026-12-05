# C4: containers

The system is three deployable parts: a React portal, one Python web process, and PostgreSQL. The web process does everything server-side: it serves the portal API and the Telegram webhook, runs the job worker, and runs the listener that reads channels as operators' own Telegram accounts.

```mermaid
C4Container
    title Containers: Affiliate Post Automation

    Person(operator, "Operator", "Runs Telegram deal channels")
    Person(owner, "System owner", "Decides who is allowed in")

    System_Boundary(system, "Affiliate Post Automation") {
        Container(portal, "Portal", "React 19, Vite, TypeScript", "Single-page app for login, channels, connections and publishing settings")
        Container(backend, "Backend", "Python 3.12, FastAPI, SQLAlchemy, Procrastinate, Telethon", "Portal API, Telegram webhook and /tick. Also runs the job worker and the listener in the same process")
        ContainerDb(db, "Database", "PostgreSQL 16", "Operator data, sealed credentials, the job queue and the affiliate link cache")
    }

    System_Ext(botapi, "Telegram Bot API", "The shared bot: receives forwards, posts drafts in master channels, publishes")
    System_Ext(mtproto, "Telegram MTProto", "Operators' own accounts: read listened channels, forward to the bot")
    System_Ext(widget, "Telegram Login Widget", "Proves a Telegram account to the portal")
    System_Ext(daraz, "Daraz affiliate dashboard", "Affiliate link generator")
    System_Ext(web, "Link targets", "Shorteners and other sites")
    System_Ext(cron, "External cron", "Scheduled caller")

    Rel(operator, portal, "Uses", "HTTPS")
    Rel(operator, botapi, "Forwards posts, presses review buttons", "Telegram app")
    Rel(owner, botapi, "Approves access requests", "Telegram app")
    Rel(portal, widget, "Loads the login button, receives signed login data", "HTTPS")
    Rel(portal, backend, "Calls /api with a session cookie and CSRF token", "HTTPS, JSON")
    Rel(botapi, backend, "POST /telegram/webhook with a secret header", "HTTPS, JSON")
    Rel(backend, botapi, "sendMessage, media sends, edits, getChat, getChatMember", "HTTPS, JSON")
    Rel(backend, mtproto, "Login, listen, history, forward, as the operator's account", "MTProto (Telethon)")
    Rel(backend, daraz, "Link generator and session check with the operator's cookies", "HTTPS, JSON")
    Rel(backend, web, "Follows redirects", "HTTPS")
    Rel(cron, backend, "POST /tick with a secret header", "HTTPS")
    Rel(backend, db, "Reads and writes data, defers and fetches jobs", "SQL (psycopg), LISTEN/NOTIFY")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")
```

## Inside the backend process

These are not separate containers. They start and stop together in the FastAPI lifespan (`backend/app/main.py`).

| Part | What it does | Code |
| --- | --- | --- |
| Portal API | Session-cookie authenticated JSON API under `/api` | `app/portal/` |
| Telegram webhook | Fast path only: identify the operator, record the forward, enqueue, acknowledge | `app/telegram/webhook.py` |
| Tick endpoint | Queues timed work when the cron calls | `app/tick.py` |
| Job worker | Procrastinate worker, supervised and restarted with backoff; can be switched off with `JOBS_RUN_WORKER` | `app/jobs.py` |
| Listener | One supervised Telethon client per active listener connection; can be switched off with `LISTENER_RUN` | `app/listener/runtime.py` |
| Vault | Seals and opens merchant cookies and Telegram sessions with a master key from the environment | `app/vault.py` |

## Notes

- Source: `backend/app/main.py`, `backend/app/jobs.py`, `backend/pyproject.toml`, `portal/package.json`, `render.yaml`, `backend/docker-compose.yml`, `backend/compose.prod.yml`, `portal/nginx.conf.template`, `docs/deployment-render.md`.
- There is no separate queue or cache container. The job queue is tables in the same PostgreSQL database, and the affiliate link cache is the `affiliate_link_cache` table. The publish rate limiter and the merchant call pacer are in memory in the one backend process.
- Only one backend process may run the listener, since Telegram allows one live client per session (ADR-0005).
- The portal and the API share one origin, so the session cookie is first-party. In the Render deployment the static site rewrites `/api/*` to the backend; in `compose.prod.yml` an nginx container serves the built portal and proxies `/api`, `/telegram`, `/tick` and `/health`; in development the Vite dev server proxies.
- Hosting from the deployment guide: backend on a Render free web service, portal on a Render static site, database on Supabase Postgres. `alembic upgrade head` runs before the backend starts.
- Simplified: the operational CLI (`python -m app.cli`: allowlist, access requests, set-webhook) talks to the database and the Bot API directly and is not drawn. The ngrok tunnel in the development compose profile is also left out.
- Mermaid's C4 layout is automatic and experimental, so line routing may look crowded on GitHub.
