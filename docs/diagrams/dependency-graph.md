# Module dependency graph

Which backend modules import which, taken from the `import` statements in `backend/app` (51 modules), and the same for the portal's 13 source files. An arrow means "imports". The backend is drawn by layer first, then the two packages with import cycles are drawn module by module.

- [Backend layers](#backend-layers)
- [Circular imports](#circular-imports)
- [Portal](#portal)
- [Every backend module's imports](#every-backend-modules-imports)
- [Notes](#notes)

## Backend layers

```mermaid
flowchart TD
    subgraph entry["Entry points"]
        ENTRY["asgi · main · cli"]
    end

    subgraph http["HTTP routes"]
        HTTP["portal.api · portal.sessions · portal.channels<br/>portal.connections · portal.listener · portal.publishing_settings<br/>telegram.webhook · tick · health"]
    end

    subgraph flows["Workflows (define jobs)"]
        WORK["review · publishing · albums<br/>access_requests · expiry"]
    end

    subgraph feature["Feature packages"]
        LISTENER["listener<br/>runtime · pickups · catch_up · channels<br/>connection · expiry · mtproto · telethon_mtproto"]
        LINKS["links<br/>pipeline · conversion · drafts · summary · content<br/>merchants · daraz · cookies · expander · telegram"]
    end

    subgraph core["Core domain"]
        DOMAIN["drafts · channels · connections<br/>identity · publishing_settings"]
    end

    subgraph infra["Infrastructure"]
        JOBS["jobs"]
        TELEGRAM["telegram<br/>client · updates · media · rate_limit · tasks"]
        VAULT["vault"]
        DBMOD["db"]
        MODELS["models"]
    end

    PG[("PostgreSQL")]
    BOTAPI{{"Telegram Bot API"}}
    MTPROTO{{"Telegram MTProto"}}
    DARAZ{{"Daraz affiliate dashboard"}}
    WEB{{"Link targets"}}

    ENTRY --> HTTP
    ENTRY --> WORK
    ENTRY --> LISTENER
    ENTRY --> JOBS
    ENTRY --> DBMOD

    HTTP --> WORK
    HTTP --> LISTENER
    HTTP --> LINKS
    HTTP --> DOMAIN
    HTTP --> JOBS
    HTTP --> TELEGRAM
    HTTP --> VAULT
    HTTP --> MODELS

    WORK --> LINKS
    WORK --> DOMAIN
    WORK --> JOBS
    WORK --> TELEGRAM
    WORK --> VAULT
    WORK --> MODELS

    LISTENER --> LINKS
    LISTENER --> DOMAIN
    LISTENER --> JOBS
    LISTENER --> TELEGRAM
    LISTENER --> VAULT
    LISTENER --> MODELS

    LINKS <-->|"mutual"| DOMAIN
    LINKS --> JOBS
    LINKS --> TELEGRAM
    LINKS --> VAULT
    LINKS --> MODELS

    DOMAIN --> JOBS
    DOMAIN --> TELEGRAM
    DOMAIN --> VAULT
    DOMAIN --> MODELS

    JOBS <-->|"mutual"| TELEGRAM

    MODELS -.-> PG
    DBMOD -.-> PG
    JOBS -.-> PG
    TELEGRAM -.-> BOTAPI
    LISTENER -.-> MTPROTO
    LINKS -.-> DARAZ
    LINKS -.-> WEB

    classDef entry fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
    classDef http fill:#e0e7ff,stroke:#4338ca,color:#0f172a
    classDef work fill:#fef3c7,stroke:#b45309,color:#0f172a
    classDef feature fill:#dcfce7,stroke:#15803d,color:#0f172a
    classDef domain fill:#fce7f3,stroke:#be185d,color:#0f172a
    classDef infra fill:#e5e7eb,stroke:#374151,color:#0f172a
    classDef store fill:#fee2e2,stroke:#b91c1c,color:#0f172a
    classDef ext fill:#ffffff,stroke:#6b7280,color:#0f172a,stroke-dasharray: 4 3

    class ENTRY entry
    class HTTP http
    class WORK work
    class LISTENER,LINKS feature
    class DOMAIN domain
    class JOBS,TELEGRAM,VAULT,DBMOD,MODELS infra
    class PG store
    class BOTAPI,MTPROTO,DARAZ,WEB ext
```

Solid arrows are imports between layers. Dotted arrows show which layer talks to a data store or outside system. The two arrows marked "mutual" are layers that import each other, though no single pair of modules in them forms a cycle:

- **links and core domain:** `connections` imports `links.merchants` (the adapter types), while `links.conversion` imports `connections` and `drafts`, and `links.drafts` imports `drafts`.
- **jobs and telegram:** `jobs` imports `telegram.client` (for `TelegramError` in the retry policy), while `telegram.tasks` imports `jobs` (to register its two jobs).

## Circular imports

There are two import cycles at module level. Both are already broken at run time, one by a function-local import and one by `TYPE_CHECKING`.

```mermaid
flowchart LR
    subgraph links["links: merchants, daraz, cookies"]
        MERCHANTS["links.merchants<br/>adapter protocol, errors, registry"]
        DARAZ["links.daraz<br/>DarazAdapter"]
        COOKIES["links.cookies"]
        DARAZ --> MERCHANTS
        DARAZ --> COOKIES
        COOKIES --> MERCHANTS
        MERCHANTS -. "inside enabled_adapters()" .-> DARAZ
    end

    subgraph listener["listener: runtime, pickups, catch_up, channels"]
        RUNTIME["listener.runtime<br/>Listener"]
        PICKUPS["listener.pickups"]
        CATCHUP["listener.catch_up"]
        LCHANNELS["listener.channels"]
        RUNTIME --> PICKUPS
        RUNTIME --> CATCHUP
        CATCHUP --> PICKUPS
        PICKUPS -. "TYPE_CHECKING only" .-> RUNTIME
        LCHANNELS -. "TYPE_CHECKING only" .-> RUNTIME
    end

    classDef cycle fill:#fee2e2,stroke:#b91c1c,color:#0f172a
    classDef plain fill:#f3f4f6,stroke:#374151,color:#0f172a
    class MERCHANTS,DARAZ,COOKIES,RUNTIME,PICKUPS,CATCHUP cycle
    class LCHANNELS plain
```

| Cycle | How it is broken | Why it exists |
| --- | --- | --- |
| `links.merchants` → `links.daraz` → `links.merchants` (also through `links.cookies`) | `merchants` imports `DarazAdapter` inside `enabled_adapters()`, not at module level | `merchants` holds both the adapter protocol and the registry of enabled adapters, so the one adapter and its registry need each other |
| `listener.runtime` → `listener.pickups` → `listener.runtime` (also through `listener.catch_up`) | `pickups` imports `Listener` under `TYPE_CHECKING`, for a type hint in `delete_listener_forward_job` | The job gets the running `Listener` from the job context and only needs its type |

`listener.channels` also imports `Listener` under `TYPE_CHECKING`, but `runtime` does not import `channels`, so that one is not a cycle.

## Portal

```mermaid
flowchart TD
    MAIN["main.tsx"] --> APP["App.tsx"]

    APP --> LOGIN["TelegramLoginButton.tsx"]
    APP --> REQ["RequestAccess.tsx"]
    APP --> CH["Channels.tsx"]
    APP --> DZ["DarazConnection.tsx"]
    APP --> LC["ListenerConnection.tsx"]
    APP --> PS["PublishingSettings.tsx"]
    APP --> THEME["theme.tsx"]
    LC --> LCH["ListenedChannels.tsx"]

    LOGIN --> API["api.ts"]
    REQ --> API
    CH --> API
    DZ --> API
    LC --> API
    LCH --> API
    PS --> API
    APP --> API

    LOGIN --> UI["ui.tsx"]
    REQ --> UI
    CH --> UI
    DZ --> UI
    LC --> UI
    LCH --> UI
    PS --> UI
    APP --> UI
    THEME --> UI

    API -.-> BACKEND{{"Backend /api"}}
    LOGIN -.-> WIDGET{{"Telegram Login Widget script"}}

    classDef entry fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
    classDef screen fill:#dcfce7,stroke:#15803d,color:#0f172a
    classDef shared fill:#e5e7eb,stroke:#374151,color:#0f172a
    classDef ext fill:#ffffff,stroke:#6b7280,color:#0f172a,stroke-dasharray: 4 3

    class MAIN,APP entry
    class LOGIN,REQ,CH,DZ,LC,LCH,PS screen
    class API,UI,THEME shared
    class BACKEND,WIDGET ext
```

The portal has no cycles. Every screen depends on the same two shared files: `api.ts` for all backend calls and `ui.tsx` for components.

## Every backend module's imports

Imports of other `app` modules only. `(type)` marks an import under `TYPE_CHECKING`, `(local)` one inside a function.

| Module | Imports |
| --- | --- |
| `asgi` | `config`, `log`, `main` |
| `main` | `access_requests`, `albums`, `config`, `db`, `expiry`, `health`, `jobs`, `links.conversion`, `links.expander`, `links.merchants`, `listener.catch_up`, `listener.expiry`, `listener.mtproto`, `listener.pickups`, `listener.runtime`, `listener.telethon_mtproto`, `portal.api`, `portal.channels`, `portal.connections`, `portal.listener`, `portal.publishing_settings`, `publishing`, `review`, `telegram.client`, `telegram.rate_limit`, `telegram.webhook`, `tick`, `vault` |
| `cli` | `access_requests`, `config`, `db`, `identity`, `telegram.client` |
| `portal.api` | `access_requests`, `identity`, `portal.sessions` |
| `portal.sessions` | `identity`, `models` |
| `portal.channels` | `channels`, `identity`, `models`, `portal.api`, `telegram.client` |
| `portal.connections` | `connections`, `links.merchants`, `portal.api`, `vault` |
| `portal.listener` | `listener.channels`, `listener.connection`, `listener.mtproto`, `listener.runtime`, `portal.api`, `publishing_settings`, `vault` |
| `portal.publishing_settings` | `portal.api`, `publishing_settings` |
| `telegram.webhook` | `access_requests`, `albums`, `drafts`, `identity`, `jobs`, `listener.pickups`, `log`, `publishing_settings`, `review`, `telegram.updates` |
| `tick` | `config`, `expiry`, `listener.expiry`, `listener.pickups`, `publishing`, `publishing_settings` |
| `health` | `connections`, `links.merchants`, `listener.connection` |
| `review` | `config`, `drafts`, `identity`, `jobs`, `links.conversion`, `links.drafts`, `links.merchants`, `links.summary`, `log`, `models`, `publishing`, `publishing_settings`, `telegram.client`, `telegram.tasks`, `telegram.updates` |
| `publishing` | `channels`, `config`, `drafts`, `jobs`, `log`, `models`, `telegram.client`, `telegram.rate_limit`, `telegram.tasks`, `telegram.updates` |
| `albums` | `config`, `drafts`, `jobs`, `log`, `models`, `publishing_settings`, `telegram.updates` |
| `access_requests` | `config`, `identity`, `jobs`, `models`, `telegram.client`, `telegram.tasks`, `telegram.updates` |
| `expiry` | `connections`, `identity`, `jobs`, `links.conversion`, `links.merchants`, `log`, `models`, `telegram.client`, `telegram.tasks`, `vault` |
| `drafts` | `models`, `publishing_settings`, `telegram.client`, `telegram.updates` |
| `channels` | `models`, `telegram.client` |
| `connections` | `jobs`, `links.merchants`, `models`, `vault` |
| `identity` | `models` |
| `publishing_settings` | `models` |
| `links.pipeline` | `links.content`, `links.expander`, `links.merchants`, `links.telegram`, `telegram.updates` |
| `links.conversion` | `connections`, `drafts`, `jobs`, `links.merchants`, `links.pipeline`, `log`, `models`, `vault` |
| `links.drafts` | `drafts`, `links.content`, `links.expander`, `links.merchants`, `links.pipeline`, `log`, `models`, `telegram.updates` |
| `links.summary` | `links.merchants`, `links.pipeline` |
| `links.content` | `telegram.updates` |
| `links.telegram` | `telegram.updates` |
| `links.merchants` | `links.daraz` (local) |
| `links.daraz` | `links.cookies`, `links.merchants` |
| `links.cookies` | `links.merchants` |
| `links.expander` | none |
| `listener.runtime` | `config`, `jobs`, `links.merchants`, `listener.catch_up`, `listener.connection`, `listener.mtproto`, `listener.pickups`, `log`, `models`, `publishing_settings`, `vault` |
| `listener.pickups` | `connections`, `identity`, `jobs`, `links.merchants`, `listener.connection`, `listener.mtproto`, `listener.runtime` (type), `log`, `models` |
| `listener.catch_up` | `identity`, `jobs`, `listener.mtproto`, `listener.pickups`, `log`, `models`, `telegram.client`, `telegram.tasks` |
| `listener.channels` | `listener.mtproto`, `listener.runtime` (type), `models`, `publishing_settings` |
| `listener.connection` | `identity`, `jobs`, `listener.mtproto`, `models`, `vault` |
| `listener.expiry` | `identity`, `jobs`, `listener.connection`, `log`, `models`, `telegram.client`, `telegram.tasks` |
| `listener.telethon_mtproto` | `listener.mtproto` |
| `listener.mtproto` | none |
| `telegram.client` | `telegram.media` |
| `telegram.updates` | `telegram.media` |
| `telegram.tasks` | `jobs`, `telegram.client` |
| `telegram.rate_limit` | `config` |
| `telegram.media` | none |
| `jobs` | `config`, `telegram.client` |
| `db` | `config` |
| `config`, `log`, `models`, `vault` | none |

## Notes

- Source: the import statements of every file under `backend/app` and `portal/src`, extracted with a script, so the table is complete. Tests and migrations are not included.
- Simplified in the layer diagram: imports of `config` and `log` are left out (19 modules import one or both, and they import nothing back), and of `main`'s 28 imports only the arrows to routes, workflows, the listener, jobs and db are drawn. `main` also builds the link expander, merchant HTTP client, Telegram client, rate limiter and vault.
- The layers are a reading aid, not packages in the code. `portal`, `links`, `listener` and `telegram` are real packages; "workflows" and "core domain" are top-level modules grouped by what they do. Workflow modules are the ones that register jobs and that `main` imports for that side effect.
- Third-party libraries are confined to a few modules: Telethon only in `listener.telethon_mtproto`, `cryptography` only in `vault`, `pydantic_settings` only in `config`. FastAPI appears only in the route modules and `main`. Procrastinate is imported by `jobs` and by the nine modules that define jobs. SQLAlchemy is used directly by 23 modules; there is no repository layer.
- Modules with no `app` imports at all (leaves): `config`, `log`, `models`, `vault`, `links.expander`, `listener.mtproto`, `telegram.media`.
