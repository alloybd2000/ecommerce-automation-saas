# Research: why the Listened channels list stays on "loading"

Date: 2026-12-05. Status: research note. No code has been changed, and no service was
started, stopped or restarted.

## Question

"Why are listener channels loading?"

Read as: in the portal's **Listener** card, the **Listened channels** list shows
"Reading this account's channels from Telegram…" for a long time (and then an error).
What causes that? A second reading, "when and why does the system load the listener's
channels at all", is answered briefly under [Why the list loads at all](#why-the-list-loads-at-all).

The code supports the first reading: the only "loading" state for listened channels is the
spinner in `portal/src/ListenedChannels.tsx:111`, and the running stack's logs show that
request timing out today.

## Short answer

1. **The list is read live from Telegram on every page load and every Refresh**, through
   the operator's live listener client. Nothing is cached
   (`backend/app/listener/channels.py:4`, `:81-82`; `portal/src/api.ts:193-194`). The
   spinner is shown for as long as `GET /api/listener/channels` is pending
   (`portal/src/ListenedChannels.tsx:58-69`, `:110-111`).
2. **Right now that request never gets an answer, because the live Telethon client is
   deaf.** In the running `affiliate-prod` stack, Telethon holds a stale clock correction
   (`time offset -47s`, set at 06:15:07 UTC, one minute after the Mac woke from sleep).
   The container clock is correct again, so every message from Telegram now looks 47 s
   "in the future". Telethon drops messages more than 30 s in the future, replies to
   requests included. The backend log has 1,146 "Server sent a very new message … ignoring"
   warnings since 06:15:07 and a reconnect every 60 s that does not help.
3. **Nothing in the backend bounds the wait.** `list_dialogs()` has no timeout
   (`backend/app/listener/telethon_mtproto.py:120-122`), and Telethon's `timeout` covers
   connecting only. The request ends only when nginx gives up after its default 60 s and
   returns 504. The portal then shows "Something went wrong. Please try again." because
   504 is not in its list of statuses with a readable reason
   (`portal/src/ListenedChannels.tsx:5-10`). Two such 504s are in the portal's nginx log
   today (06:55:08 and 06:56:28 UTC).
4. **The same fault means the listener is not receiving posts at all** since 06:15 UTC,
   while the portal still shows the connection as *Active* and `/health` reports `ok`.

Restarting the backend container, or Disconnect and reconnect in the portal, builds a new
Telethon client with a zero offset and clears it. Neither was done here. It will recur
whenever the host sleeps.

## Evidence

### 1. Code path

| Step | Where |
|---|---|
| The list is rendered only while the connection is *Active* | `portal/src/ListenerConnection.tsx:219` |
| On mount and on Refresh: `setLoading(true)`, call the API, clear in `finally` | `portal/src/ListenedChannels.tsx:58-71`, `:99` |
| Spinner row: `channels === null && loading` | `portal/src/ListenedChannels.tsx:110-111` |
| `fetch` with no timeout or abort | `portal/src/api.ts:98-105`, `:194` |
| nginx proxies `/api/` with no `proxy_read_timeout` set | `portal/nginx.conf.template:10-15` |
| `GET /api/listener/channels` → `channels.list_channels` | `backend/app/portal/listener.py:149-154` |
| Reads destination channels from the DB, then the account's chats from Telegram | `backend/app/listener/channels.py:79-82` |
| Lends the live listener client when it counts as connected | `backend/app/listener/runtime.py:121-144` |
| `iter_dialogs()` with no time limit | `backend/app/listener/telethon_mtproto.py:120-122` |

The wait in `Listener.client()` is bounded only while the listener is *not* connected:
it waits `listener_timeout_seconds` (15 s, `backend/app/config.py:101`) for the
`_connected` event and then raises `TelegramUnreachable` (`runtime.py:125-135`), which the
API turns into a 502 with a readable reason (`backend/app/portal/listener.py:86-89`).
`_connected` is set once at connect (`runtime.py:197`) and cleared only when
`client.listen()` returns or raises (`runtime.py:224-225`). A client that reconnects
inside Telethon never leaves `listen()`, so it stays "connected" and is lent out.

### 2. What the running stack shows (read-only: `docker ps`, `docker logs`, `docker exec … date`)

Containers `affiliate-prod-backend-1` and `affiliate-prod-portal-1`, both up and healthy.

- **Healthy baseline.** 2026-12-04 23:30:15 UTC: `GET /api/listener` at .539 and
  `GET /api/listener/channels` 200 at .790. The list normally takes about a quarter of a
  second.
- **Portal nginx log, today:**
  - `06:55:08 upstream timed out (110: Operation timed out) while reading response header
    from upstream … "GET /api/listener/channels"` → 504
  - `06:56:28` the same again → 504 (a Refresh)
  - The backend logged `GET /api/listener` 200 at 06:54:08, which is exactly 60 s before
    the first 504. The backend access log has no line for either channels request: they
    never completed.
- **Backend log, Telethon:**
  - 17 lines "System clock is wrong, set time offset to Ns" since the container started,
    with N between 0 and 3634. The last: `06:15:07.592 … set time offset to -47s`.
  - From `06:15:07.643` on: 1,146 lines "Server sent a very new message with ID …,
    ignoring", each followed by "Security error while unpacking a received message: Too
    many messages had to be ignored consecutively". Still being written at 06:58.
  - From `06:15:20` on, every 60 s: "Closing current connection to begin reconnect…" →
    "Connection to …:443/TcpFull complete!".
  - No `app.listener` line after 04:55:22 UTC ("listener forward deleted"). No
    "listener disconnected; reconnecting" line at all.
- **Clocks now agree.** `date -u` on the host, the backend container and the portal
  container returned the same second (06:57:04 UTC).
- **The ignored messages are current, not stale.** Message ID 7715710235355438081 was
  logged at 06:56:20.386; its upper 32 bits decode to 06:56:20 UTC. With the offset,
  Telethon compares it to 06:56:20 − 47 s, so it is 47 s "in the future".
- **Host sleep.** `pmset -g log`: the Mac woke at 12:14:04 +06 (06:14:04 UTC) after a
  morning of sleep/dark-wake cycles. The −47 s offset was set 63 s later. The previous
  full wake, 10:30:37 +06 (04:30:37 UTC), lines up with a 28-minute gap in the backend
  log (04:02:35 → 04:30:59) and an offset reset to 0 at 04:31:17.

### 3. Why Telethon stays deaf (Telethon 1.46.0 as installed in the backend image, `/opt/venv/lib/python3.12/site-packages/telethon/`)

- A received message is dropped when `(now + time_offset) − msg_time` is over 300 s
  ("very old") or under −30 s ("very new"): `network/mtprotostate.py:20-21`, `:213-224`.
- `time_offset` is set when Telegram sends a bad-message notification with code 16 or 17
  (our msg_id too low or too high): `network/mtprotosender.py:793-798`. That is the
  "System clock is wrong" log line.
- A reconnect resets the session ID, sequence and ignore counter but **not**
  `time_offset`: `network/mtprotostate.py:74-85`, called from
  `network/mtprotosender.py:387`.
- Why it does not heal: with a −47 s offset, the client's own msg_ids are 47 s old.
  Telegram accepts client messages up to 300 s old, so it sends no new notification, and
  the offset is never recomputed. But 47 s is over the client's 30 s limit for incoming
  messages. The earlier large positive offsets healed because they pushed our msg_ids
  more than 30 s into the future, which Telegram rejects with a fresh notification.
  The 300 s / 30 s rule: <https://core.telegram.org/mtproto/description> ("Message
  Identifier (msg_id)" and "Important Checks").
- The 60 s reconnect loop: the keepalive loop sends a ping every 60 s
  (`client/updates.py:516-544`); with the previous pong never seen, it reconnects instead
  (`network/mtprotosender.py:453-463`). The reconnect succeeds at TCP level, so
  `run_until_disconnected()` never returns and the app never notices.
- No request timeout: the constructor's `timeout` is "the timeout in seconds to be used
  when connecting. This is **not** the timeout to be used when awaiting for invoked
  requests" (`client/telegrambaseclient.py:125-128`).
- Telethon's FAQ lists "Your system time is incorrect" as the first cause of this log
  message: <https://docs.telethon.dev/en/stable/quick-references/faq.html> ("What does
  'Server sent a very new message with ID' mean?").

### 4. Why 60 s, then a generic error

- nginx `proxy_read_timeout` defaults to 60 s:
  <https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout>.
  `portal/nginx.conf.template` does not set it.
- The portal shows the API's own reason only for 404, 409, 422, 502 and 503; anything
  else, 504 included, becomes "Something went wrong. Please try again."
  (`portal/src/ListenedChannels.tsx:5-10`).
- After the failure `channels` is still `null` and `loading` is `false`, so the card shows
  the header, the error and nothing else (`ListenedChannels.tsx:104-111`).

## Why the list loads at all

- **In the portal:** on every mount of the Listener card with an *Active* connection and
  on every Refresh. By design the account's chats are not stored; only chats the operator
  has set something on are (`backend/app/listener/channels.py:4-7`). Each switch or
  approval-mode change also re-reads the chats from Telegram before saving
  (`channels.py:173`), so those would hang the same way today.
- **At startup:** the backend starts one listener per active connection
  (`backend/app/main.py:91-93`, `backend/app/listener/runtime.py:78-86`). Each connect
  calls `get_dialogs()` once to fill Telethon's chat cache
  (`backend/app/listener/telethon_mtproto.py:85-86`), and the set of listened chat IDs is
  loaded from the DB (`runtime.py:158-167`, `:194`).

## Causes, ranked

| # | Cause | Likelihood | Evidence | How to confirm |
|---|---|---|---|---|
| 1 | Live Telethon client deaf after a host clock jump (stale `time_offset`), with no timeout on `list_dialogs()` | **Confirmed in the running stack** | Section 2 and 3 | `docker logs affiliate-prod-backend-1 2>&1 \| grep -c "very new message"` keeps growing; the Network tab shows the request pending 60 s, then 504 |
| 2 | Normal live read from Telegram | Always present, about 0.25 s | Baseline in section 2; `channels.py:81-82` | Network tab timing on a healthy stack |
| 3 | Listener reconnecting or in backoff (up to 300 s between attempts, `runtime.py:46`, `:227-228`) | Plausible on a real network drop | `runtime.py:125-135` | Spinner for 15 s, then "Telegram couldn't be reached. Please try again." (502) |
| 4 | No listener task in the process (`LISTENER_RUN=false`, or the supervisor ended on an unexpected error, `runtime.py:175-176`): every request makes a brief connection that reads all dialogs twice (`telethon_mtproto.py:86`, then `:122`) | Low here. `LISTENER_RUN` is not set in `backend/.env`, so the default `True` applies (`config.py:103`) | Code only | Log line "listener stopped by an unexpected error"; slow but finishing requests |
| 5 | Very large account (many dialogs), or the same client busy with catch-up | Low. Unverified | `iter_dialogs()` pages through every dialog | Time the request on a healthy stack |
| 6 | Frontend only | Ruled out as the cause | `loading` is always cleared in `finally` (`ListenedChannels.tsx:68`); `load` is stable because the parent's callback is memoised (`ListenerConnection.tsx:51-56`). `StrictMode` (`portal/src/main.tsx:7`) double-runs the effect in the Vite dev server only | n/a |

Cause 1 is worse than a slow list: `Listener.delete_forward` and the listening itself use
the same client (`runtime.py:110-113`, `:200-203`), so no post has been picked up since
06:15 UTC, and after a restart catch-up will only go back `catch_up_minutes`.

## Suggested fixes (not applied)

1. **Now:** restart the backend container, or Disconnect and reconnect the listener in
   the portal. Either builds a new client (`runtime.py:92-96`, `:195`).
2. **Bound every call made as the operator's account.** Wrap `list_dialogs`, `history`,
   `latest_message_id`, `forward` and `delete_own` in `asyncio.timeout(...)` inside
   `_translated()` (`telethon_mtproto.py:32-42` already maps `TimeoutError` to
   `TelegramUnreachable`). The portal then gets a 502 with a readable reason in 15 to 30 s
   in place of a 60 s spinner and a 504.
3. **Detect a deaf client and replace it.** A watchdog in `_keep_listening`
   (`runtime.py:184-228`): periodically make a cheap request with a timeout, and on
   failure leave the `connect()` block so the supervisor builds a fresh `TelegramClient`
   (fresh `time_offset`). This is the fix that restores listening, not only the list.
4. **Make the failure readable.** Add 504 to the portal's handled statuses or map any
   5xx to "Telegram couldn't be reached"; consider setting `proxy_read_timeout` in
   `portal/nginx.conf.template` above the backend's own timeout so nginx is never the one
   to give up.
5. **Make it visible.** `/health` reads only the database (`backend/app/health.py:25-45`).
   Report the listener as degraded when its client fails the watchdog, or when
   `last_post_at` is old while channels are listened to.
6. **Environment.** Keep the Mac awake while the production-like stack is meant to listen
   (for example `caffeinate`), or run it on a host that does not sleep. On Render the
   host does not sleep, so cause 1 is unlikely there, but fixes 2 and 3 still apply to any
   clock step or half-dead connection.

## Not verified

- That the operator's browser showed the spinner: inferred from the 60 s pending requests
  and the component code. The browser itself was not inspected.
- The exact arithmetic that produced −47 s at 06:15:07 (which notification, and what the
  VM clock read at that instant). The log shows the result and the timing against the
  wake; the VM clock at that moment was not recorded.
- That a restart clears it: follows from the code (a new `TelegramClient` starts with
  `time_offset = 0`, `mtprotostate.py:65`) but was not tried, as it would restart a
  service.
- What happens to the two abandoned request handlers in the backend after nginx closed
  the connection (they may still be waiting on Telethon).
- Behaviour behind Render's own proxy (its timeout for a pending request was not looked
  up).
- No tests were run. `backend/tests/fake_mtproto.py` has no case for a client that never
  answers.

## Sources

- Repo source and config, cited inline as `path:line`.
- Telethon 1.46.0 source as installed in the backend image (pinned in
  `backend/pyproject.toml:16`).
- <https://core.telegram.org/mtproto/description>
- <https://docs.telethon.dev/en/stable/quick-references/faq.html>
- <https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout>
- Read-only commands on 2026-12-05 around 06:57 UTC: `docker ps`, `docker logs`,
  `docker exec <container> date`, `pmset -g log`.
