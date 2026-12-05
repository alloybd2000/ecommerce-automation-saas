# Architecture overview

One level below the [C4 container diagram](c4-container.md): what runs inside the single backend process and how its parts reach the database and the outside world, followed by the two ways the system is deployed. For the people and outside systems alone, see [c4-context.md](c4-context.md).

- [Runtime architecture](#runtime-architecture)
- [Deployment: Render](#deployment-render)
- [Deployment: Docker Compose](#deployment-docker-compose)
- [Notes](#notes)

## Runtime architecture

The backend is one process. The HTTP routes only record and enqueue; everything slow runs as a job in the worker, and the listener holds long-lived Telegram connections. All three share one database, one job queue, one vault and one set of outbound clients, created once in the FastAPI lifespan.

```mermaid
flowchart TB
    OP(["Operator"])
    OWNER(["System owner"])
    CRON{{"External cron"}}

    subgraph browser["Browser"]
        PORTAL["Portal<br/>React single-page app"]
    end

    subgraph backend["Backend process (FastAPI, uvicorn)"]
        direction TB
        subgraph routes["HTTP routes"]
            API["Portal API<br/>/api/*"]
            WEBHOOK["Telegram webhook<br/>/telegram/webhook"]
            TICK["Tick<br/>/tick"]
            HEALTH["Health<br/>/health"]
        end
        subgraph workers["Long-running tasks"]
            WORKER["Job worker<br/>Procrastinate, 13 job types"]
            LISTENER["Listener<br/>one Telethon client per operator"]
        end
        subgraph shared["Shared services"]
            QUEUE["Job queue client"]
            VAULT["Vault<br/>seals and opens secrets"]
            TGCLIENT["Bot API client<br/>with send rate limiter"]
            MERCHANT["Merchant adapter<br/>Daraz, with call pacer"]
            EXPANDER["Link expander"]
        end
    end

    PG[("PostgreSQL<br/>app tables + job queue tables")]

    BOTAPI{{"Telegram Bot API"}}
    MTPROTO{{"Telegram MTProto"}}
    WIDGET{{"Telegram Login Widget"}}
    DARAZ{{"Daraz affiliate dashboard"}}
    WEB{{"Link targets"}}

    OP -->|"HTTPS"| PORTAL
    OP -->|"forwards, review buttons"| BOTAPI
    OWNER -->|"approves access"| BOTAPI
    PORTAL -->|"login button"| WIDGET
    PORTAL -->|"JSON, session cookie, CSRF token"| API
    BOTAPI -->|"updates, secret header"| WEBHOOK
    CRON -->|"POST, secret header"| TICK

    API --> QUEUE
    WEBHOOK --> QUEUE
    TICK --> QUEUE
    LISTENER --> QUEUE
    QUEUE -->|"defer"| PG
    PG -->|"fetch, LISTEN/NOTIFY"| WORKER

    API --> VAULT
    WORKER --> VAULT
    LISTENER --> VAULT

    API -->|"channel checks"| TGCLIENT
    WORKER -->|"drafts for review, publishing, alerts"| TGCLIENT
    API -->|"test connection"| MERCHANT
    WORKER -->|"convert links, session checks"| MERCHANT
    WORKER --> EXPANDER
    API -->|"login steps, list chats"| LISTENER
    WORKER -->|"delete forwarded copy"| LISTENER

    API -->|"SQL"| PG
    WEBHOOK -->|"SQL"| PG
    TICK -->|"SQL"| PG
    HEALTH -->|"SQL"| PG
    WORKER -->|"SQL"| PG
    LISTENER -->|"SQL"| PG

    TGCLIENT -->|"HTTPS"| BOTAPI
    LISTENER -->|"MTProto"| MTPROTO
    MERCHANT -->|"HTTPS, operator's cookies"| DARAZ
    EXPANDER -->|"HTTPS redirects"| WEB
    MTPROTO -.->|"listener forwards posts to the bot"| BOTAPI

    classDef person fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
    classDef ui fill:#e0e7ff,stroke:#4338ca,color:#0f172a
    classDef route fill:#fef3c7,stroke:#b45309,color:#0f172a
    classDef task fill:#dcfce7,stroke:#15803d,color:#0f172a
    classDef svc fill:#e5e7eb,stroke:#374151,color:#0f172a
    classDef store fill:#fee2e2,stroke:#b91c1c,color:#0f172a
    classDef ext fill:#ffffff,stroke:#6b7280,color:#0f172a,stroke-dasharray: 4 3

    class OP,OWNER person
    class PORTAL ui
    class API,WEBHOOK,TICK,HEALTH route
    class WORKER,LISTENER task
    class QUEUE,VAULT,TGCLIENT,MERCHANT,EXPANDER svc
    class PG store
    class BOTAPI,MTPROTO,WIDGET,DARAZ,WEB,CRON ext
```

How to read it:

- **The webhook and the tick never call out.** They write to the database and defer jobs, so Telegram and the cron get an answer at once. The Portal API does call out, but only where the operator is waiting for the answer (registering a channel, testing a connection, listener login).
- **The listener loops back through Telegram.** It does not create drafts itself: it forwards a listened post to the bot, and the bot's update arrives at the webhook like any other forward (ADR-0005). That is the dotted arrow.
- **The database is also the queue.** Jobs are deferred into Procrastinate's tables in the same PostgreSQL database and picked up by the worker in the same process.

## Deployment: Render

The hosted deployment from `docs/deployment-render.md` (ADR-0002). Only the backend service is defined in `render.yaml`; the static site, the database and the cron are set up by hand following that guide.

```mermaid
flowchart LR
    OP(["Operator's browser"])
    TG{{"Telegram"}}
    DARAZ{{"Daraz"}}

    subgraph render["Render"]
        STATIC["Static site<br/>portal, built with Vite"]
        WEBSVC["Web service (free plan)<br/>backend: API, webhook, tick,<br/>job worker, listener"]
    end

    subgraph supabase["Supabase"]
        PG[("PostgreSQL<br/>session pooler")]
    end

    CRONJOB{{"cron-job.org"}}

    OP -->|"HTTPS"| STATIC
    STATIC -->|"rewrite /api/*"| WEBSVC
    TG -->|"webhook, direct"| WEBSVC
    CRONJOB -->|"POST /tick, direct"| WEBSVC
    WEBSVC -->|"SQL"| PG
    WEBSVC -->|"HTTPS, MTProto"| TG
    WEBSVC -->|"HTTPS"| DARAZ

    classDef host fill:#dcfce7,stroke:#15803d,color:#0f172a
    classDef store fill:#fee2e2,stroke:#b91c1c,color:#0f172a
    classDef ext fill:#ffffff,stroke:#6b7280,color:#0f172a,stroke-dasharray: 4 3
    classDef person fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
    class STATIC,WEBSVC host
    class PG store
    class TG,DARAZ,CRONJOB ext
    class OP person
```

- The web service runs `alembic upgrade head` and then uvicorn, with `/health` as its health check.
- The free plan sleeps after about 15 minutes without traffic. That is why timed work is driven by an outside cron and not an in-process scheduler, and why startup re-queues interrupted publishing.
- Only `/api` goes through the static site, so the session cookie belongs to the portal's domain. Telegram and the cron call the backend's own URL.

## Deployment: Docker Compose

`backend/compose.prod.yml` runs the same parts on one machine from production images. `backend/docker-compose.yml` is the development variant: the same shape, with the backend on live reload, the portal on the Vite dev server, and no tick container.

```mermaid
flowchart LR
    OP(["Browser"])
    TG{{"Telegram"}}
    DARAZ{{"Daraz"}}

    subgraph compose["Docker Compose project"]
        NGINX["portal<br/>nginx: static files + reverse proxy"]
        BACKEND["backend<br/>prod image: migrations, then uvicorn"]
        PG[("postgres<br/>PostgreSQL 16, named volume")]
        TICKC["tick<br/>curl loop, every TICK_INTERVAL_SECONDS"]
        subgraph tunnel["profile: tunnel (optional)"]
            NGROK["ngrok<br/>public HTTPS URL for the portal"]
            SETHOOK["telegram-webhook<br/>one-off: app.cli set-webhook"]
        end
    end

    OP -->|"HTTP"| NGINX
    NGINX -->|"/api, /telegram, /tick, /health"| BACKEND
    BACKEND -->|"SQL"| PG
    TICKC -->|"POST /tick, secret header"| BACKEND
    BACKEND -->|"HTTPS, MTProto"| TG
    BACKEND -->|"HTTPS"| DARAZ
    TG -->|"webhook"| NGROK
    NGROK --> NGINX
    SETHOOK -->|"reads the public URL"| NGROK
    SETHOOK -->|"setWebhook"| TG

    classDef host fill:#dcfce7,stroke:#15803d,color:#0f172a
    classDef opt fill:#f3f4f6,stroke:#6b7280,color:#0f172a
    classDef store fill:#fee2e2,stroke:#b91c1c,color:#0f172a
    classDef ext fill:#ffffff,stroke:#6b7280,color:#0f172a,stroke-dasharray: 4 3
    classDef person fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
    class NGINX,BACKEND,TICKC host
    class NGROK,SETHOOK opt
    class PG store
    class TG,DARAZ ext
    class OP person
```

- Here everything from outside, including Telegram's webhook, enters through the portal's nginx, which proxies to the backend. On Render only `/api` does.
- The tick container exits without ticking when `TICK_SECRET` is not set, because the backend would refuse every call.

## Notes

- Source: `backend/app/main.py`, `backend/app/jobs.py`, `backend/app/listener/runtime.py`, `backend/app/health.py`, `render.yaml`, `backend/Dockerfile`, `portal/Dockerfile`, `portal/nginx.conf.template`, `backend/docker-compose.yml`, `backend/compose.prod.yml`, `docs/deployment-render.md`.
- The boxes inside the backend are not separately deployable and are not all single modules. "Portal API" is `app/portal/`, "Merchant adapter" is `app/links/merchants.py` and `app/links/daraz.py`, and the domain modules the routes and jobs call (drafts, channels, connections, review, publishing) are folded into the arrows. [dependency-graph.md](dependency-graph.md) has the module-level picture.
- The send rate limiter and the merchant call pacer are in memory, and only one process may run the listener, so the design assumes a single backend instance.
- `/health` reports the database and every operator's merchant and listener connection status.
- Simplified: the operational CLI is shown only as the one-off `telegram-webhook` container. Its `allowlist` and `access-requests` commands talk to the database directly and are not drawn. Ports, hostnames and environment values are left out.
