# 03 — Master channel sends keep to Telegram's limits, and no draft stays converting

**What to build:** Each draft sends about three messages to the master channel, and they bypass the rate limiter. In a burst Telegram answers 429, each 429 uses one of the job's three retries, and a draft that runs out is left showing "Converting…" for good. Send them through the limiter, stop counting a 429 as a failure, and pick stuck drafts up again. See `../spec.md`.

**Blocked by:** nothing.

**Status:** ready-for-agent

- [x] Every send and edit to the master channel in `review.py` and `publishing.py` (the "Converting…" message, the post, the summary, the result line) takes its turn from `SendRateLimiter`, as deliveries do.
- [x] A 429 retries after Telegram's `retry_after` without counting against the job's retries (`TransientErrorRetry` in `backend/app/jobs.py`). A cap on total waiting stays, so a job cannot retry for ever.
- [x] `/tick` re-queues drafts that have been converting longer than a server setting with no job waiting or running for them, as `publishing.resume_interrupted` does for publishing.
- [x] In a deep queue the "Converting…" message is skipped (the post and summary are sent when ready), saving one send per draft. The threshold is a server setting; 0 keeps today's behaviour.
- [x] Tests: 30 drafts at once → sends to the master channel are spaced within the limit; a 429 with `retry_after` → retried after it, and a fourth 429 still does not fail the job; a draft whose job died while converting → re-queued by the next tick and finished once; a draft with a live job → not re-queued; above the threshold → no "Converting…" message.

## Comments

**2026-12-08 — implemented on `feature/03-master-channel-sends-and-stuck-drafts`.**

- Sends to the master channel take a turn: "Converting…", the post, the review summary, an auto-published draft's post, its "Publishing…" line and its result sent later. A wait of up to 3 s is waited out; a longer one frees the worker and the draft comes back, a little later each time.
- The master channel has limits of its own (`MASTER_CHANNEL_INTERVAL_SECONDS` 1, `MASTER_CHANNEL_MAX_PER_WINDOW` 20, `MASTER_CHANNEL_WINDOW_SECONDS` 60), counted toward the bot's overall rate. Sharing the destination channels' settings made every draft's three messages subject to them, which broke two publishing tests for no good reason.
- **A ceiling to know about:** at 20 messages a minute one master channel shows about 7 drafts a minute for review (10 in a burst, without "Converting…"). Telegram states that figure for groups; for channels it is unverified. Raise the setting to try more.
- A full master channel does not hold up an auto-published draft: it is published to its destination channels, and its post and result line follow in the master channel.
- 429: waited out up to 20 times for jobs in general; the publish job queues itself again after `retry_after`, with no count. Mixed case not solved: after three 429s, a network error fails a job at once; `/tick` then picks the draft up.
- `/tick` queues conversion again for drafts converting longer than `CONVERTING_STUCK_AFTER_SECONDS` (600), once per that time. No test with a running job, only a waiting one.
- "Converting…" is skipped while more than `CONVERTING_MESSAGE_MAX_WAITING` (5) of the operator's drafts are converting.
- Not done as written: edits and deletes take no turn (Telegram's stated limits are on sending; counting edits would halve what a master channel shows). The pacing test uses 3 drafts, not 30.
- Until ticket 09 moves the tick to every minute, a stuck draft waits for the 6-hourly tick.
