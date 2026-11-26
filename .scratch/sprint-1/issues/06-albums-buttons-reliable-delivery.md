# 06 — Albums, buttons, and reliable delivery

**What to build:** Forwarded albums are reviewed and published as one post, URL buttons survive into published posts, and publishing copes with Telegram's limits and failures without the operator's help.

**Blocked by:** 05 — Publish now / Reject.

**Status:** ready-for-agent

- [ ] Forwarded messages sharing a media group ID are buffered into one draft: flushed 2 s after the last part arrives, hard limit 10 s after the first.
- [ ] Albums publish as a media group with the caption on the first item. The preview shows the album too.
- [ ] URL buttons from the forwarded post are rebuilt on the published post.
- [ ] Rate limits: at most 1 message/s and 20/min per channel (an album counts once per item), plus an overall limit for the shared bot.
- [ ] 429 waits for `retry_after`, then retries. Network/5xx errors retry up to 3 times with exponential backoff.
- [ ] Permanent errors (bot removed, chat not found) fail that delivery immediately, set the channel's status, and show in the summary as a partial result.
- [ ] Tests (seam 1): 3-photo album → one draft, one media group per channel; buttons preserved; 429 then success; 5xx ×2 then success; bot removed from one of three channels → partially published, channel marked.
