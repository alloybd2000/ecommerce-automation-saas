# Spec: Sprint 1 — Forward → Daraz affiliate link → publish

Status: ready-for-agent

## Problem Statement

The operator promotes deals on their own Telegram channels and earns affiliate commission from Daraz. Today every post is manual: they find a deal in a master channel, copy each Daraz link, paste it into the Daraz affiliate dashboard's link generator, wait for the affiliate link, copy it back, rebuild the caption by hand (including links hidden behind text and links in buttons), and then post it again to each of their destination channels. This is slow, so deals go stale while they work. It is easy to miss a hidden link, which loses commission or even credits another affiliate. It also has to be repeated for every destination channel.

## Solution

The operator forwards a deal post to the bot in Telegram. The system finds every Daraz link in the post (in visible text, behind text, and in buttons), expands short links, removes tracking and other affiliates' codes, and converts each link into the operator's affiliate link through the operator's own Daraz connection. The bot replies in the operator chat with a preview of the draft exactly as it will be published, a summary of the links, and buttons to publish, retry, or reject it. One tap publishes the draft to all of the operator's default destination channels. Each channel receives it exactly once. If the Daraz connection expires, the operator is alerted in the operator chat, both when a conversion fails and through a 6-hourly check.

The portal (web) handles one-time setup: logging in with Telegram, pasting the Daraz connection's cookies, registering destination channels, and editing publishing settings.

The system is built for one operator in this sprint, but every piece of operator-owned data is scoped per operator, and one shared bot serves all operators (ADR-0003).

## User Stories

### Access and identity

1. As an operator, I want to log in to the portal with "Log in with Telegram", so that I don't need another password.
2. As an operator, I want my portal login to also link me to the bot, so that I don't need a separate linking step.
3. As the system owner, I want only allowlisted Telegram accounts to be able to log in during sprint 1, so that strangers cannot use the product before sign-up opens.
4. As an operator, I want the bot to ignore messages from Telegram accounts that are not operators, so that strangers who find the bot cannot use it or see anything.
5. As an operator, I want to log out of the portal, so that I can end my session on a shared computer.
6. As an operator, I want my portal session to persist across browser restarts for a reasonable time, so that I don't need to log in every time.

### Daraz connection

7. As an operator, I want to paste my Daraz affiliate dashboard cookies (exported as JSON) into the portal, so that the system can call the link generator as me.
8. As an operator, I want the portal to reject cookie input that is malformed or not for the Daraz affiliate dashboard, with a clear message, so that I know immediately when I copied the wrong thing.
9. As an operator, I want a "Test connection" button that converts a known Daraz product link and shows me the resulting affiliate link, so that I can confirm the connection works before relying on it.
10. As an operator, I want to see my Daraz connection status (Active / Expired / Not connected) and when it was last verified, so that I know whether conversions will work.
11. As an operator, I want to disconnect and wipe my Daraz connection, so that my stored cookies are deleted when I no longer want the system to use them.
12. As an operator, I want my cookies stored encrypted and never shown back to me or sent to the browser, so that a leak of the portal or database does not expose my Daraz account.
13. As an operator, I want the system to check my Daraz connection every 6 hours, so that I learn about an expired session before I need it.
14. As an operator, I want an alert in the operator chat when my Daraz connection expires, telling me what to do, so that I can paste fresh cookies quickly.
15. As an operator, I want to be alerted only once per expiry, not every 6 hours while it stays expired, so that alerts are not noise.
16. As an operator, I want the system to record when each Daraz session was found expired, so that I can learn how long Daraz sessions actually last.

### Destination channels

17. As an operator, I want to register a destination channel by `@username` or chat ID, so that the bot can publish there.
18. As an operator, I want registration to fail with a clear reason if the bot is not an admin with post rights in that channel, so that I know to add it.
19. As an operator, I want registration to fail if I am not an admin of that channel with post rights, so that nobody can publish into a channel that is not theirs.
20. As an operator, I want to see each destination channel's title and status (OK / Bot not admin / Unreachable), so that I know where my posts will go.
21. As an operator, I want to re-verify a destination channel on demand, so that I can confirm a fix after changing the bot's rights.
22. As an operator, I want to remove a destination channel, so that I stop publishing there.

### Publishing settings

23. As an operator, I want to choose which destination channels are the defaults for every draft, so that one tap publishes to all of them.
24. As an operator, I want to set a footer that is appended to every draft (with Telegram formatting), so that my channels have a consistent signature.
25. As an operator, I want to define text patterns to strip from forwarded posts (such as a master channel's signature line), so that drafts don't carry other people's branding.
26. As an operator, I want `t.me` links and `@mentions` that point back to the master channel removed automatically, so that I don't advertise the channel I took the deal from.
27. As an operator, I want other links (other shops, other Telegram invites) kept in the draft and listed in the preview, so that I can see them and reject the draft if needed.

### Forwarding and conversion

28. As an operator, I want to forward any post to the bot and get a draft back, so that content enters the system the moment I choose it.
29. As an operator, I want forwarded albums (several photos or videos) to become a single draft, so that an album is reviewed and published as one post.
30. As an operator, I want Daraz links found in visible text, in links hidden behind text, and in URL buttons, so that no Daraz link is missed.
31. As an operator, I want Daraz short links (`s.daraz.com.bd`, `c.daraz.com.bd`) and general shorteners expanded to the real product page, so that they can be converted.
32. As an operator, I want every Daraz link turned into my affiliate link through my Daraz connection, so that I earn commission on every product in the post.
33. As an operator, I want another affiliate's code or tracking in a source link removed before conversion, so that nobody else is credited.
34. As an operator, I want each converted link replaced at exactly the same place (visible text, hidden link, or button), so that the post's formatting and layout are preserved.
35. As an operator, I want the same product converted only once per week and reused from cache after that, so that the system makes as few calls to Daraz as possible.
36. As an operator, I want conversions spaced by a random 1–2 seconds, so that Daraz traffic looks like a person and not a flood.
37. As an operator, I want a draft to appear even when the post contains no Daraz links, with a note that it earns nothing, so that I can still repost announcements.
38. As an operator, I want a re-forward of an already published post to create a new draft, so that I can deliberately repost a deal.
39. As an operator, I want the bot to acknowledge a forward quickly ("Converting…") and then update it with the preview, so that I know the forward arrived even if conversion takes a few seconds.
40. As an operator, I want a forward that arrives while the server is waking up to still be processed, so that no forward is lost.

### Review in the operator chat

41. As an operator, I want the preview to show the draft exactly as it will be published (text, media, buttons), so that I can judge it without opening the portal.
42. As an operator, I want a link summary under the preview (e.g. "Daraz ×2 ✓", "⚠ 1 of 2 links failed: connection expired", "Other links: 1"), so that I see problems at a glance.
43. As an operator, I want a **Publish now** button on clean drafts, so that a good deal goes out with one tap.
44. As an operator, I want **Retry**, **Publish anyway**, and **Reject** buttons when some links failed, so that I can try again after fixing the Daraz connection, or accept the loss.
45. As an operator, I want **Publish anyway** to use the clean URL for failed links, so that no other affiliate is credited even when I don't earn.
46. As an operator, I want a warning when the caption is too long for Telegram (1024 characters with media, 4096 without), with publishing blocked, so that publishing does not fail halfway.
47. As an operator, I want **Reject** to delete the draft, so that nothing is kept that I don't need.
48. As an operator, I want buttons on a draft to stop working once the draft is published or rejected, so that a double tap cannot publish twice.
49. As an operator, I want the preview message to be updated with the result ("Published to 3 channels ✓", "Published to 2 of 3 — @x: bot not admin"), so that I know what happened without checking each channel.

### Publishing

50. As an operator, I want a draft published to every default destination channel, so that one approval reaches all my audiences.
51. As an operator, I want photos, videos, albums, text-only posts, and URL buttons published correctly, so that the post looks like the original with my links.
52. As an operator, I want each destination channel to receive a draft at most once, even if the server restarts or a request is retried, so that my audience never sees duplicates.
53. As an operator, I want temporary failures (network errors, Telegram 5xx, rate limits) retried automatically with backoff, so that brief glitches don't need my attention.
54. As an operator, I want permanent failures (bot removed, channel not found) to fail immediately, mark the channel's status, and be reported in the preview update, so that I can fix the channel.
55. As an operator, I want the draft deleted once every delivery has finished, so that the system keeps no content after publishing.
56. As an operator, I want publishing to respect Telegram's limits (per channel, and overall for the shared bot), so that the bot is not throttled or banned.

### Multi-operator safety (built now, used later)

57. As an operator, I want my drafts, settings, channels, and Daraz connection to be visible and usable only by me, so that other operators of the same bot cannot see or affect them.
58. As an operator, I want review buttons to work only for the operator who owns the draft, so that nobody else can publish my drafts.
59. As an operator, I want my affiliate link cache kept separate from other operators', so that I never publish someone else's affiliate link.

### Operations

60. As the system owner, I want a `/health` endpoint reporting database reachability and each operator's Daraz connection status, so that I can tell whether the system is working.
61. As the system owner, I want a `/tick` endpoint that an external cron calls, protected by a shared secret, so that timed work runs even when the free host sleeps and strangers cannot trigger it.
62. As the system owner, I want structured logs with the draft ID and operator ID on every line, so that I can trace one post through the whole pipeline.
63. As the system owner, I want background jobs to survive restarts and deploys, so that a deploy never drops a conversion or publish.

## Implementation Decisions

### Architecture (ADR-0002, ADR-0003, ADR-0004)

- **One backend service** (Python, FastAPI) holds the portal API, the Telegram webhook, `/tick`, `/health`, and the background job runner, all in one process. It is hosted on a Render free web service in this sprint.
- **Portal frontend**: React single-page app built with Vite, hosted as a Render static site. It talks only to the portal API.
- **Postgres (Supabase free)** is the only data store. It holds operator data, the job queue, and the affiliate-link cache. There is no Redis.
- **Job queue**: a Postgres-backed queue (Procrastinate) running as an asyncio task inside the backend process. It uses `LISTEN/NOTIFY` for instant pickup, falling back to polling every few seconds if the Supabase connection mode does not support `LISTEN` (to verify on day one: the session pooler supports it, the transaction pooler does not). Jobs: *convert a draft's links*, *publish one delivery*, *check a Daraz connection*.
- **Telegram updates arrive by webhook**, secured with Telegram's secret-token header. The webhook handler does only fast work (identify the operator, record the forward, enqueue a job, acknowledge) and returns quickly.
- **One shared bot**: the bot token is server configuration, not operator input.
- **No media storage.** The bot republishes media by the Telegram `file_id` it received in the forward.
- **External cron** (cron-job.org) calls `/tick` every 6 hours with a shared secret. `/tick` enqueues session checks that are due.

### Modules

- **Identity**: verifies Telegram Login Widget data (hash checked with the bot token, freshness window), enforces the allowlist, and maps a login identity `(provider, provider_user_id)` to an operator. It resolves "which operator is this Telegram user?" for both the portal and the bot. Portal sessions use an HTTP-only secure cookie with CSRF protection.
- **Merchant adapter interface** (from brief §5.5, unchanged in shape): `matches(url)`, `extract(url) → product key + clean URL`, `generate(ref, connection) → affiliate link`, `check_session(connection) → status`, plus a description of the connection's credential form. Only the **Daraz adapter** is implemented in this sprint. Cartup will be a second adapter later with no change elsewhere.
- **Daraz adapter**:
  - Hosts: `daraz.com.bd`, `www.daraz.com.bd`, `s.daraz.com.bd`, `c.daraz.com.bd`.
  - Product key: item ID and optional SKU ID from the `-i<itemId>[-s<skuId>].html` pattern → `daraz:<itemId>[:<skuId>]`.
  - Clean URL: the canonical product URL with all query parameters removed.
  - Generation: reproduces the request the Daraz affiliate dashboard's link generator makes, using the operator's stored cookies. The exact request is captured in the first two days, after first checking whether Daraz offers an official affiliate API. If it does, use that instead and record an ADR.
  - Session check: a lightweight logged-in request. A login redirect or 401/403 means expired.
- **Link pipeline** (merchant-agnostic): finds every link in text, text-link entities, and URL buttons. It expands shorteners (at most 10 redirects, 10 s timeout, and meta/JS refresh parsing) and routes each link to the first adapter that matches. Otherwise the link is an other link: links back to the master channel are removed, others are kept. It looks up the per-operator cache (7-day lifetime), generates on a miss with a random 1–2 s gap between calls to the same merchant, records a per-link result (converted / cached / failed with reason / other), and rewrites each link at its exact position. An expired connection makes every link of that merchant fail fast with reason "connection expired", and a single alert is sent.
- **Formatter**: works on Telegram entities, never by re-parsing plain text. It strips configured patterns and master-channel mentions and links, appends the footer, and validates caption length after rewriting (1024 with media, 4096 without).
- **Album assembly**: forwarded messages sharing a media group ID are buffered and become one draft when no new part has arrived for 2 s (hard limit 10 s).
- **Review (bot UI)**: sends the preview (the draft as it will be published) and a summary message with inline buttons. Every button press checks that the draft belongs to the presser and that the draft is still in a state that allows the action. Buttons: Publish now / Publish anyway / Retry / Reject. The summary message is edited to show progress and the final result.
- **Publisher**: on approval, creates one delivery per default destination channel, with the unique key (draft, channel) as the idempotency guard. Before sending, it re-checks the bot's rights, then sends as photo/video with caption, media group (caption on the first item), or message, rebuilding URL buttons. Rate limits are at most 1 message per second and 20 per minute per channel (an album counts once per item) plus an overall limit for the shared bot. A 429 waits for `retry_after`. Network or 5xx errors retry up to 3 times with exponential backoff. Permanent errors fail immediately and set the channel's status. The draft's final status is published, partially published, or failed. When every delivery has finished, the draft and its content are deleted (only a minimal log line remains).
- **Channel registry**: registration requires that the bot is an admin with post rights *and* that the registering operator is an admin with post rights (`getChatMember` for both). It stores the chat ID, title, username, and status.
- **Credential vault**: AES-256-GCM encryption of merchant connection secrets with a master key from an environment variable. Secrets are decrypted only inside the job that uses them and never returned by the API. The API exposes only status and non-secret display information.

### Data model (sprint 1 subset, every operator-owned table carries `user_id`)

- **users**: id (uuid), display name, timezone (default Asia/Dhaka), created at.
- **login_identities**: user, provider (`telegram`), provider user ID (unique per provider).
- **allowlist**: Telegram user IDs allowed to log in.
- **merchants**: seeded reference rows. `daraz` is enabled; `cartup` is present but disabled.
- **merchant_connections**: user, merchant, encrypted secret, status (active / expired / error / disconnected), last verified at, last error, expired-at history for session-lifetime learning. Unique on (user, merchant).
- **channels**: user, chat ID (unique per user), title, username, status, last checked at.
- **publishing_settings**: one per user. Default destination channels, enabled merchants, strip patterns, footer, master-channel link stripping on.
- **drafts**: user, forwarded content (text, entities, buttons, media `file_id`s in order), processed content, link summary, warnings, status, preview message IDs in the operator chat. Deleted when finished.
- **link_results**: per draft and link: location, original URL, resolved URL, product key, clean URL, affiliate URL, status, error. Deleted with the draft.
- **deliveries**: draft, channel (kept as a name snapshot if the channel is removed), status (queued / sending / sent / unknown / failed), when sending started, Telegram message IDs, attempts, last error. Unique on (draft, channel). Kept only until the draft is finished. `unknown`: the post may have gone out (no answer, a server error, or the process died mid-send), so it is not sent again.
- **affiliate_link_cache**: user, product key, affiliate URL, expires at. Unique on (user, product key).
- **audit_log**: user, action, entity, details, created at.

### Draft status

`converting → ready` (clean or with failed links) → `publishing → published | partially_published | failed | unconfirmed → deleted`, or `ready → rejected → deleted`. Retry moves `ready → converting`. Actions on a draft that is not `ready` are refused.

### Portal API (summary)

- Login with Telegram, logout, current operator.
- Daraz connection: read status, save cookies, test, disconnect and wipe.
- Channels: list, register, re-verify, remove.
- Publishing settings: read, update.
- `/tick` (shared secret), `/health`, and the Telegram webhook (secret token) are not part of the portal API.

## Testing Decisions

- **Good tests check external behaviour only**: what reaches the fake Telegram and the fake Daraz, and what the portal API returns. They never test internal functions, table layout, or job internals. A refactor that keeps behaviour must not break a test.
- **Seam 1 (main): the backend's HTTP edges.** Tests drive the Telegram webhook (sending crafted updates), the portal API, and `/tick`. They fake the Telegram Bot API and Daraz (link generator, session check, short-link redirects) at the outbound HTTP layer, and they run against a **real Postgres**, so that the job queue, idempotency guards, and per-operator scoping are actually exercised. Tests run the job runner to completion before asserting. Scenarios include at least:
  - forward with Daraz links in text, behind text, and in a button → preview with all converted → Publish → exactly one send per default channel with affiliate links at the same positions;
  - album forward → one draft → one media group per channel;
  - short link and other affiliate's code → converted from the clean product;
  - cache hit → no Daraz call on the second forward of the same product;
  - expired connection → links fail with reason, single alert, Retry after new cookies succeeds;
  - Publish anyway → clean URL used for the failed link;
  - no Daraz links → draft with note, publishable;
  - re-forward of a published post → new draft;
  - crash or retry halfway through publishing → no channel receives the post twice;
  - 429 → waits and succeeds; bot removed → delivery fails, channel marked, partial result reported;
  - caption too long after rewriting → warning, Publish blocked;
  - Reject → draft gone, buttons no longer work; double-tap Publish → one publish;
  - stranger messages the bot → ignored; non-allowlisted Telegram login → refused;
  - operator 2 registers operator 1's channel → refused; operator 2 presses operator 1's button → refused; caches do not leak between operators;
  - `/tick` without the secret → refused; with it → session checks run and expiry alerts once;
  - finished draft → its content is no longer stored.
- **Seam 2 (narrow): Daraz adapter link recognition.** A table of real Daraz URLs collected from master channels (short, long, with tracking, with someone else's affiliate code, with SKU, non-product pages) is checked against the expected match, product key, and clean URL. Target: 20 real samples.
- **Not tested automatically in sprint 1**: the React portal (a thin layer over the portal API covered by seam 1), and live Telegram or Daraz. The portal's "Test connection" is the manual live check.
- **Prior art**: none. The repo has no code yet. These tests set the pattern for later sprints.

## Out of Scope

- Cartup (its adapter and connection). Cartup links are treated as other links in this sprint.
- Scheduling posts, and the one-minute `/tick`.
- Editing drafts in the portal (caption editor, per-draft destination selection, per-link retry), and the portal review queue.
- History, and editing or deleting published messages on Telegram.
- Bulk actions and keyboard shortcuts.
- Splitting captions that are too long.
- The Chrome extension for connecting Daraz (the SaaS path; cookie paste is used now).
- Open sign-up, billing, quotas, teams, KMS-backed secrets.
- Listening to channels automatically, WhatsApp, and auto-publish.
- Paid Render plan and migrating to GitHub Issues (after sprint 1).

## Further Notes

- **Day-one checks**:
  - Does Daraz offer an official affiliate or link-generation API? (If yes, use it and write an ADR.)
  - Capture the link generator request.
  - Confirm that Render can reach Supabase and which connection mode supports `LISTEN`.
- **Compliance**: the operator accepts the risk under Daraz's affiliate terms for their own account. Written permission or an official API is required before onboarding SaaS customers.
- **Free-tier behaviour**: the first forward after the service sleeps may take 30–60 s. Telegram retries the webhook, so it is not lost.
- Brief v2.1 (`docs/ecommerce-automation-saas-brief.md`) is superseded where it conflicts with ADR-0001 to ADR-0004 and `CONTEXT.md`.
- **Done when**: the operator forwards a real deal post with two Daraz links and a photo, taps Publish, and it appears in two of their channels with their affiliate links. When the Daraz cookies are made to expire, a Telegram alert arrives.
