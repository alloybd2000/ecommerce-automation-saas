# 05 — Publish now / Reject (single message)

**What to build:** The draft preview in the operator chat gets **Publish now** and **Reject** buttons. Publish sends a text, photo, or video post to every registered destination channel exactly once and updates the summary message with the result. Reject deletes the draft. Finished drafts leave no content behind.

**Blocked by:** 04 — Destination channels.

**Status:** ready-for-agent

- [x] The preview has a summary message with inline buttons Publish now / Reject.
- [x] Every button press checks that the presser owns the draft and that the draft is still `ready`. Otherwise it is refused with a short notice.
- [x] Publish creates one delivery per destination channel (until ticket 11, that means every registered channel), with (draft, channel) as the idempotency guard. The bot's rights are re-checked before sending. The post is sent as a message, photo, or video by `file_id`.
- [x] Delivery message IDs are recorded. The draft becomes published / partially published / failed, and the summary message is edited to show the result per channel.
- [x] When every delivery has finished, or on Reject, the draft's content, link results, and deliveries are deleted.
- [x] Tests (seam 1): photo post → one send per channel; double-tap Publish → one send per channel; crash between deliveries and resume → no channel receives it twice; Reject → no sends and buttons dead; operator 2 pressing operator 1's button → refused; finished draft content no longer stored.

## Comments

**2026-11-28 — implemented (agent):** Branch `ticket/05-publish-now-reject`.

- **Review summary:** a message under the preview with Publish now / Reject. The preview job sends the preview, then the summary, and records each step, so a retry never sends the preview twice. Pressing Publish edits the summary to "Publishing to N channels…", which removes the buttons. It then shows one line per channel: ✓ sent, ✗ failed with the reason, or ? may have been posted.
- **Presses** are checked in the webhook while the draft row is locked. The presser must be the allowlisted operator who owns the draft, and the draft must be `ready`. Otherwise they get a notice: not your draft / no longer available / already being published / not ready yet / register a channel first. Answering presses and editing messages run as jobs.
- **At most once:**
  - A delivery is committed as `sending` (with `claimed_at`) before its post is sent.
  - A delivery is sent again only when the send certainly did not happen: Telegram refused it (429, 5xx), or the connection never opened.
  - If the answer never came back (read timeout, dropped connection), the delivery is `unknown` and is not resent.
  - On startup, drafts still `publishing` are queued again. A delivery still `sending` after `PUBLISHING_SEND_TIMEOUT_SECONDS` (60 s) becomes `unknown`. Until then the job looks again later, because the old process may still be sending during a deploy.
- Before each send, the bot's rights are re-checked with `getChatMember`. A channel where the bot can't post is marked `bot_not_admin` or `unreachable` and skipped.
- **Finished drafts** (published or rejected) are deleted along with their deliveries. A test reads every table and checks that the post's text and file_id are gone.
- **For ticket 06:** the spec retries "network or 5xx errors". Here, a timeout or dropped connection after the request was sent is not retried, because it may already have been posted. A 5xx is still retried, as the spec says, but Telegram may occasionally have posted before answering 5xx. Worth deciding when the full retry policy is built.
- Not yet verified against the real bot.
