# 05 — Publish now / Reject (single message)

**What to build:** The draft preview in the operator chat gets **Publish now** and **Reject** buttons. Publish sends a text, photo, or video post to every registered destination channel exactly once and updates the summary message with the result. Reject deletes the draft. Finished drafts leave no content behind.

**Blocked by:** 04 — Destination channels.

**Status:** ready-for-agent

- [ ] The preview has a summary message with inline buttons Publish now / Reject.
- [ ] Every button press checks that the presser owns the draft and that the draft is still `ready`. Otherwise it is refused with a short notice.
- [ ] Publish creates one delivery per destination channel (until ticket 11, that means every registered channel), with (draft, channel) as the idempotency guard. The bot's rights are re-checked before sending. The post is sent as a message, photo, or video by `file_id`.
- [ ] Delivery message IDs are recorded. The draft becomes published / partially published / failed, and the summary message is edited to show the result per channel.
- [ ] When every delivery has finished, or on Reject, the draft's content, link results, and deliveries are deleted.
- [ ] Tests (seam 1): photo post → one send per channel; double-tap Publish → one send per channel; crash between deliveries and resume → no channel receives it twice; Reject → no sends and buttons dead; operator 2 pressing operator 1's button → refused; finished draft content no longer stored.
