# 06 — Albums, buttons, and reliable delivery

**What to build:** Forwarded albums are reviewed and published as one post, URL buttons survive into published posts, and publishing copes with Telegram's limits and failures without the operator's help.

**Blocked by:** 05 — Publish now / Reject.

**Status:** ready-for-agent

- [x] Forwarded messages sharing a media group ID are buffered into one draft: flushed 2 s after the last part arrives, hard limit 10 s after the first.
- [x] Albums publish as a media group with the caption on the first item. The preview shows the album too.
- [x] URL buttons from the forwarded post are rebuilt on the published post.
- [x] Rate limits: at most 1 message/s and 20/min per channel (an album counts once per item), plus an overall limit for the shared bot.
- [x] 429 waits for `retry_after`, then retries. Network/5xx errors retry up to 3 times with exponential backoff, except on a send to a channel: there, only a 429 or a connection that never opened is resent. A timeout or 5xx on a send may already have posted, so it is reported as "may have been posted" (at most once, story 52; decided with the operator 2026-11-28).
- [x] Permanent errors (bot removed, chat not found) fail that delivery immediately, set the channel's status, and show in the summary as a partial result.
- [x] Tests (seam 1): 3-photo album → one draft, one media group per channel; buttons preserved; 429 then success; 5xx ×2 (on the rights re-check) then success; bot removed from one of three channels → partially published, channel marked.

## Comments

**2026-11-28 — implemented (agent):** Branch `ticket/06-albums-buttons-reliable-delivery`.

- **Albums:**
  - Each part is added to the operator's *collecting* draft for its media group. A partial unique index means parts that arrive at the same time make one draft, and redelivered parts are ignored.
  - A `flush_album` job closes the album 2 s after the last part, or 10 s after the first (`ALBUM_QUIET_SECONDS`, `ALBUM_MAX_WAIT_SECONDS`). A part arriving after that starts its own draft and is logged.
  - Items keep message order. The caption goes on the first item, and if several parts had captions they are joined, with their formatting kept. The preview is a media group too.
- **URL buttons** (only `url` buttons; another bot's callback buttons would do nothing) are rebuilt on single posts and shown in the preview. Telegram allows no buttons on albums, and forwarded albums carry none.
- **Rate limits:**
  - In memory, per process (`PUBLISHING_CHANNEL_*`, `PUBLISHING_BOT_MAX_PER_SECOND`): 1 message/s and 20/min per channel, where an album counts once per item, and 25/s for the whole bot.
  - The publisher sends first to whichever channel may go soonest, so a channel at its limit holds up no other. A turn is used only when the post really goes out.
  - Waits up to 3 s happen in the job, outside any transaction. Longer waits free the worker, and the job comes back when the limits allow.
- **Retries:** a 429 waits for `retry_after`. Network errors and 5xx retry 3 times with backoff, except for the send itself, which stays at most once (see the checklist).
- **Permanent refusals of a send** (bot removed or blocked, chat not found, no rights) fail that delivery at once. The channel is marked `unreachable` / `bot_not_admin`, and the summary shows the reason. Telegram only distinguishes these in the description's wording (`TelegramError.bot_lost_the_chat` / `bot_lacks_rights`).
- **Tests:** the album timing and rate-limit tests use real (shortened) waits with small margins. They were stable over repeated runs.
- Not yet verified against the real bot.
