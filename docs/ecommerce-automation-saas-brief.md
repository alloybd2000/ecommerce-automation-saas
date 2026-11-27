> **Superseded.** This is the original client brief, kept for reference.
> Current decisions: CONTEXT.md, docs/adr/, and .scratch/sprint-1/.

# Project Brief: Affiliate Post Automation Portal — Daraz & Cartup (Telegram Edition)

**Version:** 2.1
**Date:** 26 November 2026
**Status:** Draft for implementation
**Scope:** Single operator, Telegram → Telegram, affiliate links for **Daraz Bangladesh** and **Cartup**

---

## 1. Executive Summary

A web portal that automates the curation, affiliate link conversion, human review, and publishing of promotional deal posts on Telegram.

Today the workflow is manual: copy a post from a deal channel, open each merchant's affiliate portal (Daraz at `adsense.daraz.com.bd`, Cartup at its own affiliate dashboard), generate a link for each product, rebuild the caption, and repost to each owned channel. The portal replaces this with configurable **automation rules**:

1. New posts in configured source channels are ingested automatically.
2. Every supported merchant link (visible, hidden behind text, or in buttons) is resolved, cleaned, and replaced with the operator's own affiliate link for that merchant. A single post can mix Daraz and Cartup links.
3. The processed draft lands in a **Pending Review** queue.
4. The operator approves, edits, schedules, or rejects it. Approved posts are published to all mapped destination channels, and each delivery is tracked.

### 1.1 Design Principles

- **Merchant-agnostic core.** All merchant-specific logic (URL recognition, product ID extraction, link generation, session checks) lives in a **merchant adapter**. The pipeline, database, and UI treat merchants generically, so adding a third merchant later means writing one adapter and nothing else.
- **Single operator now, multi-user ready later.** All tables keep a `user_id` column and all credentials are scoped per user, but no multi-tenant scaling, billing, or isolation work is done in this phase.
- **Light over heavy.** Use plain HTTP calls with stored cookies or tokens for link generation, and use a browser only where one is unavoidable (login).
- **Never lose a post.** Any failure (expired session, failed conversion, publish error) routes the post to review with a clear warning instead of dropping it.
- **Never double-post.** Every delivery is idempotent.

### 1.2 Supported Merchants

| Merchant             | Affiliate portal              | Link strategy                                                                                          | Status                                                             |
| :------------------- | :---------------------------- | :----------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------- |
| **Daraz Bangladesh** | `adsense.daraz.com.bd`        | Portal-generated short link (`s.daraz.com.bd/...`) via the portal's link endpoint with session cookies | Known; endpoint to be captured in Phase 2                          |
| **Cartup**           | _To confirm_ (see Section 15) | _To confirm:_ portal-generated link, or affiliate parameter appended to the product URL                | Adapter designed for both strategies; details confirmed in Phase 2 |

### 1.3 Out of Scope (This Phase)

| Item                                   | Reason                                                                                                                                     | Revisit                                                          |
| :------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------- |
| WhatsApp ingestion/publishing          | Unofficial clients (Baileys) breach WhatsApp terms and carry high ban risk. The official Cloud API cannot read groups or post to Channels. | After Telegram is stable, as an opt-in "at your own risk" module |
| Merchants other than Daraz and Cartup  | Not needed now                                                                                                                             | Add via a new adapter (Section 5.5)                              |
| Multi-user scaling, quotas, billing    | One operator today                                                                                                                         | When a second user is onboarded                                  |
| Remote in-portal browser login (noVNC) | Large effort; cookie import covers the need                                                                                                | Only if cookie import proves unworkable                          |
| Per-user worker isolation, KMS         | Not justified for one operator                                                                                                             | Required before multi-user launch                                |

---

## 2. Glossary

| Term                    | Meaning                                                                                                                       |
| :---------------------- | :---------------------------------------------------------------------------------------------------------------------------- |
| **Merchant**            | An e-commerce platform with an affiliate program: `daraz` or `cartup`.                                                        |
| **Merchant adapter**    | The module that knows how to recognize, clean, and convert one merchant's links.                                              |
| **Source channel**      | A Telegram channel or group the system reads deals from.                                                                      |
| **Destination channel** | A Telegram channel the operator owns, where the bot publishes.                                                                |
| **Rule**                | A mapping of one source to one or more destinations, with filters and formatting options.                                     |
| **Draft**               | An ingested post after link conversion and formatting, waiting for review.                                                    |
| **Delivery**            | One attempt to publish one draft to one destination channel.                                                                  |
| **Product key**         | A merchant-qualified product identifier, e.g. `daraz:123456:789` or `cartup:<productId>`. Used for caching and deduplication. |

---

## 3. Portal Modules

### 3.1 `Automate` — Rules

Create, edit, duplicate, pause, and delete rules. Each rule has:

**General**

- Name (e.g. _"Flash Deals BD → Main Channel"_) and Active/Paused toggle.

**Source**

- A source channel, chosen from channels the ingestion account has joined, or added by `@username` / invite link (the system joins it).

**Destinations**

- One or more destination channels from the `Channels` list (Section 3.4). The bot must be an admin with post rights in each.

**Merchants**

- Which merchants this rule converts: `Daraz`, `Cartup`, or both (default: both, limited to merchants with an active connection).

**Filters** (all optional)

- **Include keywords:** publish only if the text contains any of these (e.g. `flash sale`, `৳`).
- **Exclude keywords:** skip if the text contains any of these.
- **Require merchant link:** skip posts with no link from an enabled merchant (default: on).
- **Media requirement:** any / media only / text only.

**Link handling**

- **On conversion failure:** `Hold in review with warning` (default) or `Keep original link`.
- **Links from a merchant not enabled on this rule:** `Keep` or `Flag in review` (default: Flag).
- **Other links:** `Keep`, `Remove`, or `Flag in review` (default: Flag). Covers other shops, competitor referral links, and `t.me` invite links.

**Formatting**

- Strip source `@mentions` and `t.me/` links to the source channel.
- Strip text matching custom patterns (e.g. a source's signature line).
- Append a custom footer (supports Telegram formatting).

**Approval mode**

- `Manual` (default): every draft waits in review.
- `Auto-publish when clean`: publish immediately if every merchant link converted, no link was flagged, and the post passed filters. Otherwise it goes to review.

### 3.2 `Pending Review & Publish` — Approval Queue

**Card view per draft**

- **Original:** source channel, original text, media, timestamp, link to the source post.
- **Draft:** editable caption with live **Telegram preview**, media thumbnails (reorder/remove), and a link table:

  | Original link            | Merchant | Product | Affiliate link           | Status           |
  | :----------------------- | :------- | :------ | :----------------------- | :--------------- |
  | `s.daraz.com.bd/s.abc`   | Daraz    | 123456  | `s.daraz.com.bd/s.xyz`   | ✓ Converted      |
  | `cartup.com/product/...` | Cartup   | P-8841  | `cartup.com/...?ref=...` | ✓ Converted      |
  | `bit.ly/…`               | —        | —       | —                        | ⚠ Failed — retry |
  | `t.me/joinchat/…`        | —        | —       | —                        | ⚑ Other link     |

- **Merchant badges** on the card (e.g. `Daraz ×2`, `Cartup ×1`) so mixed posts are visible at a glance.
- **Warnings banner:** a merchant session expired, caption over 1024 characters with media, failed links, source post edited or deleted.

**Actions**

- **Approve & Publish Now** → all destinations of the rule (destinations can be unticked per post).
- **Schedule** → pick date/time (Asia/Dhaka shown, stored as UTC).
- **Retry conversion** → per link or all failed links.
- **Reject** → archived, not deleted.
- **Bulk actions:** approve/reject selected.
- **Keyboard shortcuts:** `A` approve, `S` schedule, `R` reject, `E` edit, `J`/`K` next/previous.
- **Queue filters:** by rule, merchant, warning type.

**History tab**

- All processed posts with status, filterable by rule, merchant, date, and status.
- Per-destination delivery result, with a link to the published message.
- Actions on published posts: **Edit on Telegram** and **Delete from Telegram** (possible because platform message IDs are stored).

### 3.3 `Profile` — Connections

**Merchant connections** — one card per merchant, same layout:

| Element           | Daraz                                                                                              | Cartup                                                                                                          |
| :---------------- | :------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------- |
| Status badge      | `Active` / `Expired` / `Not connected`, last verified time                                         | Same                                                                                                            |
| Credentials       | Cookie import (JSON paste/upload)                                                                  | Depends on strategy: cookie import (portal-generated), or affiliate ID / referral code field (parameter-append) |
| Helper login      | Local CLI tool opens a real browser, operator logs in (OTP/CAPTCHA), session uploads to the portal | Same tool, Cartup profile (only if Cartup uses a session)                                                       |
| Test connection   | Converts a known product link and shows the result                                                 | Same                                                                                                            |
| Disconnect & wipe | Deletes stored credentials                                                                         | Same                                                                                                            |

**Telegram Bot (publishing)**

- Bot token input, validated with `getMe`. Shows bot username.

**Telegram User Session (ingestion)**

- Phone number + OTP (+ 2FA password if set) login via Telethon.
- Shows account name, joined-channel count, and connection health.
- **Disconnect & wipe.**

**Notifications**

- Telegram chat ID (usually the operator's own DM with the bot) for alerts: merchant session expired, publish failures, queue backlog.

### 3.4 `Channels` — Destination Registry

- Add a destination by forwarding a message from it to the bot, or by entering `@username` / chat ID.
- The system verifies the bot is an admin with post rights and stores the title and chat ID.
- Status: `OK` / `Bot not admin` / `Unreachable`. Rechecked daily and before publishing.

---

## 4. System Architecture

```
┌──────────────────────────────┐
│  Source Telegram channels    │
└──────────────┬───────────────┘
               │ (1) NewMessage / MessageEdited / MessageDeleted
               ▼
┌──────────────────────────────┐
│  Ingestion Worker (Telethon) │ ─▶ Album assembly by grouped_id
│  one user session            │ ─▶ Media download to local storage / MinIO
│                              │ ─▶ Extract text + entities + buttons
└──────────────┬───────────────┘
               │ (2) enqueue ingest job
               ▼
┌──────────────────────────────┐
│  Backend API + Job Queue     │ ─▶ Dedup (source msg, content hash, product keys)
│  FastAPI + ARQ (Redis)       │ ─▶ Match active rules, apply filters
└──────────────┬───────────────┘
               │ (3) link conversion job
               ▼
┌──────────────────────────────────────────────┐
│  Affiliate Linker                            │
│  ─▶ Unshorten → route to merchant adapter    │
│  ─▶ Cache lookup (product key)               │
│  ┌──────────────────┐  ┌──────────────────┐  │
│  │  Daraz adapter   │  │  Cartup adapter  │  │
│  │  portal endpoint │  │  portal endpoint │  │
│  │  + cookies       │  │  or URL param    │  │
│  └──────────────────┘  └──────────────────┘  │
└──────────────┬───────────────────────────────┘
               │ (4) draft saved: pending_review (or auto-publish)
               ▼
┌──────────────────────────────┐
│  Portal (Next.js)            │ ─▶ Live updates via SSE
│  Review / edit / schedule    │
└──────────────┬───────────────┘
               │ (5) approve / scheduler fires
               ▼
┌──────────────────────────────┐
│  Publisher (Bot API)         │ ─▶ One delivery per destination, idempotent
│  aiogram                     │ ─▶ Upload once, reuse file_id
│                              │ ─▶ Rate-limited, retries with backoff
└──────────────────────────────┘
```

### 4.1 Components

| Component                         | Responsibility                                                                                             |
| :-------------------------------- | :--------------------------------------------------------------------------------------------------------- |
| **Portal (Next.js + Tailwind)**   | Auth, rules, review queue, channels, profile. Receives live updates over SSE.                              |
| **API (FastAPI)**                 | REST endpoints, SSE stream, auth, rule CRUD, review actions.                                               |
| **Ingestion worker (Telethon)**   | Long-running process holding the Telegram user session. Listens to all sources referenced by active rules. |
| **Job queue (ARQ on Redis)**      | Ingest processing, link conversion, publishing, retries.                                                   |
| **Affiliate linker**              | Shared unshortener, cache, and dispatcher, plus one adapter per merchant (Daraz, Cartup).                  |
| **Scheduler**                     | Polls Postgres every 30 seconds for due scheduled posts; runs merchant session health checks.              |
| **Publisher (aiogram / Bot API)** | Sends drafts to destination channels and records deliveries.                                               |
| **Storage**                       | PostgreSQL for state; local disk or MinIO for media (auto-purged after 14 days).                           |

All components run as Docker Compose services on one VPS.

---

## 5. Processing Pipeline in Detail

### 5.1 Ingestion

1. Telethon receives `NewMessage` from a source channel.
2. **Albums:** messages sharing a `grouped_id` are buffered. The buffer flushes 2 seconds after the _last_ part arrives, with a hard limit of 10 seconds from the first part.
3. Media is downloaded and stored with type, order, size, and checksum.
4. The worker captures:
   - plain text,
   - **all entities**, including `MessageEntityTextUrl` (links hidden behind text) and `MessageEntityUrl`,
   - **inline keyboard buttons** with URLs,
   - source chat ID, message ID, date.
5. An ingest job is enqueued.

**Edits and deletions:** `MessageEdited` and `MessageDeleted` events on sources are recorded. If a matching draft is still pending, it is flagged (_"Source edited — review changes"_ / _"Source deleted — deal may have ended"_). Published posts are flagged in History but never changed automatically.

### 5.2 Deduplication

A post is dropped as a duplicate (logged, not shown in the queue) if any of these match within the last 72 hours:

1. Same `(source_chat_id, source_message_id)` — protects against reprocessing.
2. Same normalized content hash (text with links and whitespace stripped + media checksums).
3. Same set of **product keys** already published or pending for the same destinations (optional per rule, default on). Catches the same deal arriving from multiple sources. Product keys are merchant-qualified, so a Daraz item and a Cartup item never collide.

### 5.3 Rule Matching & Filters

For each active rule whose source matches: apply include/exclude keywords, merchant-link requirement (against the rule's enabled merchants), and media requirement. Each rule that passes creates its own draft.

### 5.4 Link Conversion (Shared Flow)

For every link found in text, entities, and buttons:

1. **Unshorten:** if the host is a known shortener (`bit.ly`, `s.daraz.com.bd`, `c.daraz.com.bd`, any Cartup short domain, etc.) or unrecognized, HTTP GET with redirects followed (maximum 10 hops, 10-second timeout). If the final page uses a JavaScript or meta refresh, parse the target from the HTML.
2. **Route:** ask each adapter `matches(resolved_url)`. The first match owns the link. No match → "other link".
3. **Check rule:** if the merchant isn't enabled on this rule, apply the "not enabled" policy.
4. **Extract & clean:** the adapter returns a product key and a canonical clean URL with all tracking parameters removed.
5. **Cache lookup:** key `aff:<user_id>:<product_key>` in Redis, 7-day TTL.
6. **Generate:** the adapter produces the affiliate link (Section 5.5). Calls to the same merchant are spaced with a random 1–2 second delay; different merchants run in parallel.
7. **Record** the result in `link_conversions` with merchant and status `converted`, `cached`, `failed` (with error), `merchant_disabled`, or `other`.
8. **Rewrite** the link at its exact position: visible URL text, entity URL, or button URL.

Failed merchant links are handled per the rule's failure policy. If a merchant's session is expired, its links skip generation, fail fast with reason `session_expired`, and the draft carries a warning naming that merchant. Links for the other merchant still convert normally.

### 5.5 Merchant Adapter Interface

Every merchant implements the same interface:

```python
class MerchantAdapter(Protocol):
    code: str                      # "daraz" | "cartup"
    display_name: str
    link_strategy: Literal["portal", "url_param"]

    def matches(self, url: str) -> bool: ...
    def extract(self, url: str) -> ProductRef: ...          # product key + clean canonical URL
    async def generate(self, ref: ProductRef, creds: Credentials) -> str: ...
    async def check_session(self, creds: Credentials) -> SessionStatus: ...
    def credential_schema(self) -> dict: ...                # drives the Profile form
```

Two link strategies are supported:

| Strategy    | How it works                                                                                                                         | Session needed | Health check                                              |
| :---------- | :----------------------------------------------------------------------------------------------------------------------------------- | :------------- | :-------------------------------------------------------- |
| `portal`    | Call the merchant's affiliate portal endpoint over HTTP with stored session cookies/token; it returns a tracked (usually short) link | Yes            | Authenticated request every 6 hours                       |
| `url_param` | Append the operator's affiliate ID/referral code to the clean product URL using a template, e.g. `{clean_url}?ref={affiliate_id}`    | No             | Format check only; optionally verify the tagged URL loads |

Adding a new merchant = one adapter class + registering it. No schema or UI changes.

### 5.6 Daraz Adapter

- **Hosts:** `daraz.com.bd`, `www.daraz.com.bd`, `s.daraz.com.bd`, `c.daraz.com.bd`.
- **Product key:** pattern `-i(\d+)(?:-s(\d+))?\.html` → `daraz:<itemId>[:<skuId>]`.
- **Clean URL:** `https://www.daraz.com.bd/products/-i<itemId>[-s<skuId>].html`, all query parameters (`spm`, `aff_*`, `utm_*`, etc.) removed.
- **Strategy:** `portal`.
  - **Phase 2 spike:** first check whether Daraz/Lazada offers an official affiliate or deep-link API for Bangladesh. If yes, use it and skip cookie automation.
  - Otherwise, capture the request `adsense.daraz.com.bd` makes when generating a link (browser DevTools) and reproduce it with `httpx` using stored cookies.
- **Session check:** every 6 hours, call a lightweight authenticated endpoint. A login redirect or 401/403 → mark `expired`, alert the operator, warn on new drafts.

### 5.7 Cartup Adapter

Cartup's affiliate mechanics are not publicly documented, so the adapter is built for either strategy and the specifics are confirmed in the Phase 2 spike (open items in Section 15).

- **Hosts:** `cartup.com`, `www.cartup.com`, plus any short-link or app deep-link domains Cartup uses (to confirm).
- **Product key:** extracted from the product URL pattern (to confirm, e.g. a numeric ID or slug in the path) → `cartup:<productId>`. Until confirmed, fall back to the normalized URL path as the key.
- **Clean URL:** canonical product URL with all tracking/referral query parameters removed, including any existing referral code from the source channel.
- **Strategy (decided in spike):**
  - **If Cartup's dashboard generates links** → `portal` strategy, same pattern as Daraz: capture the endpoint, call it with stored session cookies, same health check.
  - **If Cartup uses a referral code or ID in the URL** → `url_param` strategy: operator enters the affiliate ID in Profile; the adapter appends it via a configurable template. No session, no expiry.
- **App deep links:** if source posts contain Cartup app links (e.g. links that open the app), resolve them to the web product URL before extraction.
- **Session check:** only for the `portal` strategy.

### 5.8 Formatting

Applied after link rewriting:

1. Strip source mentions and patterns as configured.
2. Append footer.
3. Validate length: **1024 characters for media captions**, 4096 for text-only posts. If over the limit, the draft is flagged. The operator can trim the caption, or choose "send text as a separate message after the media." Long Cartup URLs (if `url_param`) count toward this limit, so the check runs after rewriting.

All text is stored as Telegram entities (or HTML), never re-parsed from plain text, so formatting survives editing.

### 5.9 Publishing

1. On approval (or when the scheduler fires), create one `post_deliveries` row per destination with a unique idempotency key `(post_id, channel_id)`.
2. Re-check that the bot can post to the channel.
3. Send:
   - single media → `sendPhoto` / `sendVideo` with caption;
   - album → `sendMediaGroup` (caption on the first item);
   - text only → `sendMessage` with link preview settings;
   - inline buttons → rebuilt with converted URLs.
4. After the first successful upload, **reuse Telegram `file_id`s** for the remaining destinations.
5. **Rate limits:** at most 1 message per second per channel and 20 per minute per channel; an album counts as one message per item. On `429 Too Many Requests`, wait for `retry_after` and retry.
6. **Retries:** up to 3 attempts with exponential backoff for network or 5xx errors. Permanent errors (bot removed, chat not found) fail immediately and mark the channel's status.
7. Store the returned `message_id` per delivery. Post status becomes `published`, `partially_published`, or `failed`.

---

## 6. Data Model

PostgreSQL. All timestamps are `timestamptz` stored in UTC. `user_id` columns are kept for future multi-user support.

### 6.1 Tables

**`users`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| email | text unique | |
| password_hash | text | argon2 |
| full_name | text | |
| timezone | text | default `Asia/Dhaka` |
| created_at | timestamptz | |

**`merchants`** (reference table, seeded)
| Column | Type | Notes |
| :--- | :--- | :--- |
| code | text PK | `daraz`, `cartup` |
| display_name | text | |
| link_strategy | enum | `portal`, `url_param` |
| config | jsonb | non-secret settings: hosts, URL template, portal base URL, rate-limit delay |
| is_enabled | boolean | |

**`user_connections`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| user_id | uuid FK | |
| provider | text | `merchant:daraz`, `merchant:cartup`, `telegram_bot`, `telegram_user` |
| encrypted_credentials | bytea | AES-256-GCM (see Section 8): cookies, token, or affiliate ID |
| display_info | jsonb | bot username, account name, affiliate account name (non-secret) |
| status | enum | `active`, `expired`, `error`, `disconnected` |
| last_verified_at | timestamptz | |
| last_error | text | |
| | | **unique** `(user_id, provider)` |

**`channels`** (destinations)
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| user_id | uuid FK | |
| platform | enum | `telegram` (WhatsApp later) |
| chat_id | bigint | unique per user |
| title | text | |
| username | text | nullable |
| status | enum | `ok`, `bot_not_admin`, `unreachable` |
| last_checked_at | timestamptz | |

**`sources`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| user_id | uuid FK | |
| platform | enum | `telegram` |
| chat_id | bigint | |
| title | text | |
| username / invite_link | text | |
| is_joined | boolean | |

**`automation_rules`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| user_id | uuid FK | |
| name | text | |
| source_id | uuid FK → sources | |
| is_active | boolean | |
| enabled_merchants | text[] | e.g. `{daraz,cartup}` |
| include_keywords | text[] | |
| exclude_keywords | text[] | |
| require_merchant_link | boolean | default true |
| media_requirement | enum | `any`, `media_only`, `text_only` |
| on_conversion_failure | enum | `hold`, `keep_original` |
| disabled_merchant_link_policy | enum | `keep`, `flag` |
| other_link_policy | enum | `keep`, `remove`, `flag` |
| strip_source_mentions | boolean | |
| strip_patterns | text[] | regex |
| caption_footer | text | stored as Telegram HTML |
| approval_mode | enum | `manual`, `auto_when_clean` |
| dedupe_by_product | boolean | default true |
| created_at / updated_at | timestamptz | |

**`rule_destinations`** — `rule_id` FK, `channel_id` FK, primary key on both.

**`posts`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| user_id | uuid FK | |
| rule_id | uuid FK | |
| source_id | uuid FK | |
| source_message_id | bigint | |
| source_grouped_id | bigint | nullable |
| original_text | text | |
| original_entities | jsonb | |
| original_buttons | jsonb | |
| processed_text | text | |
| processed_entities | jsonb | |
| processed_buttons | jsonb | |
| content_hash | text | indexed |
| product_keys | text[] | indexed (GIN), e.g. `{daraz:123456,cartup:8841}` |
| merchants | text[] | merchants present in the post, for filtering |
| warnings | text[] | e.g. `session_expired:cartup`, `caption_too_long`, `source_edited` |
| status | enum | see 6.2 |
| scheduled_for | timestamptz | nullable |
| approved_at | timestamptz | |
| published_at | timestamptz | |
| created_at | timestamptz | |
| | | **unique** `(rule_id, source_id, source_message_id)` |

**`post_media`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| post_id | uuid FK | |
| position | int | order in album |
| media_type | enum | `photo`, `video`, `document`, `animation` |
| storage_key | text | |
| size_bytes | bigint | |
| checksum | text | |
| telegram_file_id | text | filled after first upload |

**`link_conversions`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| post_id | uuid FK | |
| merchant_code | text FK → merchants | null for other links |
| location | enum | `text`, `entity`, `button` |
| original_url | text | |
| resolved_url | text | |
| product_key | text | |
| clean_url | text | |
| affiliate_url | text | |
| status | enum | `converted`, `cached`, `failed`, `merchant_disabled`, `other` |
| error | text | e.g. `session_expired`, `endpoint_error`, `unrecognized_product_url` |
| created_at | timestamptz | |

**`post_deliveries`**
| Column | Type | Notes |
| :--- | :--- | :--- |
| id | uuid PK | |
| post_id | uuid FK | |
| channel_id | uuid FK | |
| status | enum | `queued`, `sending`, `sent`, `failed` |
| platform_message_ids | bigint[] | one per album item |
| attempts | int | |
| last_error | text | |
| sent_at | timestamptz | |
| | | **unique** `(post_id, channel_id)` = idempotency key |

**`audit_log`** — `id`, `user_id`, `action` (e.g. `post.approved`, `post.edited`, `connection.updated`), `entity_type`, `entity_id`, `details` jsonb, `created_at`.

### 6.2 Post Status Machine

```
              ┌──────────────┐
  ingest ───▶ │  processing  │
              └──────┬───────┘
         filtered out│ │ duplicate
     ┌───────────────┘ └──────────────┐
     ▼                                ▼
 [skipped]        ┌────────────────┐  [duplicate]
                  │ pending_review │◀── conversion done
                  └──┬─────┬────┬──┘
           reject    │     │    │ schedule
     ┌───────────────┘     │    └──────────────┐
     ▼                     │ approve           ▼
 [rejected]                │              ┌───────────┐
                           │              │ scheduled │
                           ▼              └─────┬─────┘
                     ┌────────────┐   time due  │
                     │ publishing │◀────────────┘
                     └──┬────┬──┬─┘
                        ▼    ▼  ▼
              [published] [partially_published] [failed]
```

`auto_when_clean` rules go from `processing` directly to `publishing` when every condition is met. `skipped` and `duplicate` posts are kept for 7 days for debugging, then purged.

---

## 7. API Surface (Summary)

| Method & Path                                                                 | Purpose                                              |
| :---------------------------------------------------------------------------- | :--------------------------------------------------- |
| `POST /auth/login`, `POST /auth/logout`                                       | Session auth (HTTP-only cookie)                      |
| `GET/POST/PATCH/DELETE /rules`                                                | Rule CRUD, toggle active                             |
| `GET/POST/DELETE /channels`, `POST /channels/{id}/verify`                     | Destination registry                                 |
| `GET/POST /sources`, `POST /sources/join`                                     | Source registry                                      |
| `GET /merchants`                                                              | Supported merchants, strategy, and connection status |
| `POST /merchants/{code}/convert`                                              | Manual test: convert one URL                         |
| `GET /posts?status=&rule=&merchant=&from=&to=`                                | Queue and history                                    |
| `PATCH /posts/{id}`                                                           | Edit caption, media order, destinations              |
| `POST /posts/{id}/approve`                                                    | Publish now                                          |
| `POST /posts/{id}/schedule`                                                   | Schedule                                             |
| `POST /posts/{id}/reject`                                                     | Reject                                               |
| `POST /posts/{id}/links/retry`                                                | Retry failed conversions                             |
| `POST /posts/bulk`                                                            | Bulk approve/reject                                  |
| `POST /posts/{id}/telegram/edit`, `/telegram/delete`                          | Manage published messages                            |
| `GET/PUT/DELETE /connections/{provider}`, `POST /connections/{provider}/test` | Profile connections (merchants and Telegram)         |
| `POST /connections/telegram_user/otp/start`, `/otp/verify`                    | Telethon login flow                                  |
| `GET /events`                                                                 | SSE stream: new drafts, status changes, alerts       |

---

## 8. Security

- **Credential encryption:** AES-256-GCM with a master key from an environment variable (not committed, not in the database). Credentials are decrypted only inside the worker that needs them and are never returned to the frontend; the API exposes only `display_info` and status.
- **Merchant credentials:** Daraz and Cartup sessions or IDs are stored as separate connections, so wiping or rotating one never affects the other.
- **Highest sensitivity:** the Telethon session string gives full control of the Telegram account. Use a dedicated Telegram account for ingestion, not the operator's personal one.
- **Portal access:** single login with argon2 password hashing, HTTP-only secure session cookie, CSRF protection, login rate limiting. Optionally restrict access to the operator's IP or put the portal behind a VPN/Cloudflare Access.
- **Transport:** HTTPS only (Caddy or Nginx with Let's Encrypt).
- **Backups:** daily encrypted Postgres dump, kept for 14 days.
- **Wipe:** "Disconnect & wipe" deletes credentials and invalidates the session where possible (Telethon `log_out()`).
- **Before multi-user:** move the master key to a KMS/Vault with envelope encryption, and isolate workers per user.

---

## 9. Reliability & Observability

- **Structured logs** (JSON) for every service, with `post_id` as a correlation ID and `merchant` on every linker log line.
- **Dead-letter queue** for jobs that exhaust their retries; visible in an admin page with a "retry" button.
- **Alerts to the operator's Telegram DM:**
  - A merchant session expired (names the merchant).
  - Telethon disconnected for more than 5 minutes, or a `FloodWaitError` longer than 5 minutes.
  - Publish failure, or bot removed from a channel.
  - **Per-merchant** link conversion failure rate above 20% in the last hour (a Cartup outage shouldn't hide behind healthy Daraz numbers).
  - Repeated `unrecognized_product_url` errors for a merchant (likely a URL format change).
  - More than 30 drafts pending for longer than 2 hours.
- **Health endpoint** `/health` covering DB, Redis, Telethon connection, and each merchant's connection status.
- **Telethon resilience:** automatic reconnect; on restart, fetch messages missed since the last processed message ID per source (catch-up), deduplicated by the unique constraint.

---

## 10. Technology Stack

| Layer               | Technology                                                                       |
| :------------------ | :------------------------------------------------------------------------------- |
| Frontend            | Next.js (App Router), React, Tailwind CSS, TanStack Query                        |
| Backend API         | Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, Pydantic                           |
| Job queue           | ARQ on Redis                                                                     |
| Telegram ingestion  | Telethon (MTProto user session)                                                  |
| Telegram publishing | aiogram (Bot API)                                                                |
| Affiliate linker    | httpx; one adapter module per merchant; Playwright only in the helper-login tool |
| Database            | PostgreSQL 16                                                                    |
| Media storage       | Local volume or MinIO, 14-day retention                                          |
| Deployment          | Docker Compose on a single VPS (2 vCPU / 4 GB RAM is sufficient), Caddy for TLS  |

---

## 11. Risks & Mitigations

| Risk                                                                            | Impact                                  | Mitigation                                                                                                                                       |
| :------------------------------------------------------------------------------ | :-------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------- |
| Merchant affiliate terms (Daraz or Cartup) may prohibit automating their portal | Account suspension, lost commissions    | Check for official APIs first (Phase 2 spike); keep request volume low with caching and jitter; review each program's T&C                        |
| **Cartup affiliate mechanics are undocumented**                                 | Adapter design may need rework          | Adapter supports both `portal` and `url_param`; spike confirms before building; Cartup can ship a few days after Daraz without blocking the rest |
| A merchant changes its portal endpoint or product URL format                    | Conversions fail for that merchant      | Failures go to review, never dropped; per-merchant failure alerts; adapters isolated so one can be fixed without touching the other              |
| A merchant session expires                                                      | Conversions fail for that merchant only | 6-hourly health check per merchant, Telegram alert, quick re-import via helper tool; other merchant unaffected                                   |
| Telegram restricts the ingestion account                                        | Ingestion stops                         | Use a dedicated account; join channels gradually; respect FloodWait; keep source count reasonable                                                |
| Source channel owners object to copied content                                  | Reports, reputational issues            | Keep watermark stripping conservative; consider adding original commentary in the footer; rely on review step                                    |
| Duplicate or wrong posts published                                              | Audience annoyance                      | Dedup on three levels; idempotent deliveries; manual approval by default; edit/delete from History                                               |
| Caption too long after rewriting                                                | Publish error                           | Length check after rewriting, with warning and split option                                                                                      |

---

## 12. Implementation Roadmap

Estimated **5.5 weeks** for a solo developer (half a week added for Cartup). Each phase ends with something usable.

### Phase 1 — Foundation (Week 1)

- Repository, Docker Compose (Postgres, Redis, API, worker, frontend, Caddy).
- Database schema and migrations (Section 6), with `merchants` seeded for Daraz and Cartup.
- Portal login, layout with `Automate`, `Pending Review`, `Channels`, `Profile`.
- Credential encryption; Telegram bot token connection and test.
- Channels registry with admin-rights verification.

**Done when:** the operator can log in, connect the bot, and register a destination channel that shows `OK`.

### Phase 2 — Affiliate Linker: Daraz + Cartup (Weeks 2 – 2.5)

- **Spike (days 1–2), both merchants:**
  - Check for official affiliate/deep-link APIs.
  - Daraz: capture and reproduce the link-generation request with httpx.
  - Cartup: confirm the open items in Section 15 and choose `portal` or `url_param`.
- Shared unshortener, adapter interface, dispatcher, Redis cache, `link_conversions` logging.
- Daraz adapter (item ID extraction, cleaner, generator, health check) with unit tests on real URL samples.
- Cartup adapter (strategy chosen in spike) with unit tests on real URL samples, including app deep links if found.
- Profile merchant cards: credential forms driven by each adapter's schema, test connection, wipe.
- Helper-login CLI (profiles for each `portal` merchant).
- Manual test page: paste any URL, see merchant detected and affiliate link returned.

**Done when:** 20 sample Daraz URLs and 15 sample Cartup URLs (short, long, with tracking, with someone else's referral code) convert correctly, a mixed post converts both merchants, and an expired session for one merchant alerts without affecting the other.

### Phase 3 — Ingestion & Review Queue (Week 3.5)

- Telethon OTP login flow from the portal; source join and listing.
- Listener with album assembly, entity and button extraction, media download.
- Dedup, rule matching, filters, link rewriting at every location, formatting.
- Rules UI (all fields in Section 3.1, including merchant selection).
- Pending Review UI: card view, caption editor with Telegram preview, link table with merchant column and badges, warnings, reject, merchant filter.
- SSE live updates.

**Done when:** a post in a test source channel appears in the queue within 10 seconds with converted links for both merchants.

### Phase 4 — Publishing (Week 4.5)

- Publisher with deliveries, idempotency, `file_id` reuse, rate limiting, retries.
- Approve now, per-post destination selection, bulk actions, keyboard shortcuts.
- Scheduler (Postgres poller) and Schedule action.
- History tab with delivery results; edit/delete published messages.

**Done when:** an approved album publishes to three channels with correct captions and buttons, and a forced failure retries without double-posting.

### Phase 5 — Hardening (Week 5.5)

- Source edit/delete handling; Telethon catch-up after restart.
- `auto_when_clean` approval mode.
- Alerts (per-merchant), dead-letter page, health endpoint, media and log retention jobs.
- Backups; end-to-end tests covering the full pipeline for Daraz-only, Cartup-only, and mixed posts; a short runbook (reconnecting sessions per merchant, rotating the bot token, restoring a backup, adding a new merchant adapter).

**Done when:** the system runs unattended for 72 hours on real sources with no lost or duplicated posts.

---

## 13. Acceptance Criteria (MVP)

1. A new post in a source channel appears in Pending Review within **10 seconds** (excluding the album buffer).
2. **100% of Daraz and Cartup links** in visible text, hidden text links, and buttons are detected; at least 95% convert successfully per merchant when that merchant's connection is active.
3. Posts containing both Daraz and Cartup links convert both correctly in a single draft.
4. An expired or failing connection for one merchant never blocks conversion for the other.
5. No post is ever silently dropped: every ingested message ends in one of `skipped`, `duplicate`, `pending_review`, `published`, `partially_published`, `failed`, or `rejected`, and is visible in the portal.
6. No destination ever receives the same post twice.
7. An expired merchant session (for `portal` strategy) is detected within **6 hours** and the operator is alerted on Telegram.
8. A scheduled post publishes within **60 seconds** of its scheduled time.

---

## 14. Future Work

- **WhatsApp module** (opt-in, with explicit ban-risk disclosure).
- **More merchants** via new adapters (e.g. other Bangladeshi marketplaces with affiliate programs).
- **Cross-merchant suggestions:** if a product exists on both Daraz and Cartup, show both prices in review.
- **Multi-user:** KMS-backed secrets, per-user workers, quotas, billing, admin panel.
- **Deal freshness check:** fetch price and stock before publishing; skip or flag out-of-stock items.
- **Analytics:** clicks and conversions per post, channel, and merchant (if the affiliate portals expose reports).
- **Caption assistant:** optional AI rewrite so posts are not identical to the source.

---

## 15. Open Items — Cartup (Resolve in Phase 2 Spike)

| #   | Question                                                                                                                                                 | Why it matters                                            | How to find out                                                     |
| :-- | :------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------- | :------------------------------------------------------------------ |
| 1   | What is the Cartup affiliate dashboard URL, and how do affiliates get links?                                                                             | Decides `portal` vs `url_param` strategy                  | Operator's own Cartup affiliate account                             |
| 2   | Does the dashboard generate a short link, or is it the product URL plus a parameter? If a parameter, what is its name (e.g. `ref`, `aff`, `utm_source`)? | Adapter generation logic; what to strip from source links | Generate one link manually and inspect it                           |
| 3   | What does a Cartup product URL look like, and where is the product ID?                                                                                   | Product key extraction, caching, dedup                    | Inspect several product URLs from the site and the app share button |
| 4   | Does Cartup use its own short-link or app deep-link domain?                                                                                              | Unshortener and host matching                             | Share a product from the Cartup app and inspect the link            |
| 5   | If session-based, how long do sessions last and is there OTP/CAPTCHA on login?                                                                           | Health check interval, helper-login flow                  | Observe over a few days                                             |
| 6   | Do Cartup's affiliate terms restrict automated link generation or posting on Telegram?                                                                   | Compliance risk                                           | Read the program's terms                                            |
| 7   | Is there an official affiliate API?                                                                                                                      | Could replace session automation entirely                 | Ask Cartup affiliate support                                        |
