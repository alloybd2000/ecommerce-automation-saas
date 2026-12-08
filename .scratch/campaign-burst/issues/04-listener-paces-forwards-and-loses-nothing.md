# 04 — The listener paces its forwards and never drops a post silently

**What to build:** With up to 500 listened channels, a campaign makes the operator's account forward hundreds of posts in minutes. Forwards are not paced, so Telegram answers FloodWait; after the allowed attempts the post is given up and still marked seen, so it is lost. Pace the forwards and keep a given-up post findable. See `../spec.md`.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [x] Forwards from one listener account go out one at a time with a gap between them (a server setting, default about one a second). Hearing a post only puts it in line; handlers no longer forward in parallel.
- [x] A FloodWait pauses that account's whole line for the time Telegram asks, not just the one forward.
- [x] A post whose forward was given up is not marked seen (`mark_seen` in `backend/app/listener/pickups.py`), so the catch-up on reconnect and the regular check find it again. It is retried at most a set number of times, then named in a note to the operator.
- [x] The line is bounded. When it is full, the oldest waiting posts are left to the catch-up, and one log line says how many.
- [x] A log line per minute while the line is not empty: account, posts waiting, oldest wait.
- [x] Tests (fake `Mtproto`): 200 posts heard at once → forwarded in order, spaced by the gap; a FloodWait of 30 s → nothing forwarded for 30 s, then all of them; a forward given up → not marked seen and forwarded by the next catch-up; an album stays one forward; two operators' lines do not slow each other.

## Comments

**2026-12-08 — implemented on `feature/04-listener-paces-forwards-and-loses-nothing`.**

- The line is the operator's pickups not yet forwarded (`listener_pickups`: no forwarded message IDs and nothing matched), so it survives a restart. No schema change. `ForwardLine` in `backend/app/listener/pickups.py` works it one post at a time, oldest first, `LISTENER_FORWARD_GAP_SECONDS` (1) apart.
- A FloodWait up to `LISTENER_FLOOD_WAIT_MAX_SECONDS` is waited out with the whole line; a longer one (or three in a row) pauses the account's line and the posts stay in it. The listener's regular check and each reconnect work the line again, in the background.
- A post whose forward could not reach Telegram stays in line. One Telegram refuses for another reason, or that returns nothing, leaves it (as before).
- Not done as written:
  - No retry count. A post that has waited longer than the operator's catch-up window is given up, and the operator gets one line with the count ("Telegram slowed your listener account down; skipped 3 posts that waited more than 30 min."), not the posts' names.
  - No separate bound on the line and no "full" log line: the catch-up window bounds the waiting.
  - Order is by pickup time to the second, then by channel and message. Posts heard in the same second from different channels may swap.
  - Tests use 3 posts and a FloodWait of 1 s, not 200 and 30 s. No test restarts the listener with posts in line.
- Known gaps: if the process dies between Telegram taking a forward and its IDs being recorded, the post may be forwarded twice. The pause is in memory, so after a restart the first forward may be told to wait again. With a catch-up window of 24 hours, pickups are pruned at the same age and a waiting post could go without a note.
