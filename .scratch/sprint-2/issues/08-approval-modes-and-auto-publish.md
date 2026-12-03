# 08 — Approval modes and auto-publish when clean

**What to build:** Each listened channel can be set to Auto-publish when clean, and posts forwarded by hand have their own approval mode in publishing settings. A clean draft in auto mode publishes straight away and leaves a single result line in the operator chat. A draft with failed links, or a delivery that fails, shows the full preview as today.

**Blocked by:** 04 — Listened posts reach the bot. Uses sprint 1 ticket 11's publishing settings; if that hasn't landed, this ticket creates `publishing_settings` with only the fields below and a minimal portal section for them.

**Status:** ready-for-agent

- [ ] Publishing settings gain: approval mode for manual forwards (default Manual) and the catch-up window in minutes (default 30, used by ticket 06). Portal fields for both.
- [ ] The approval mode selector on listened channels (ticket 03) is enabled.
- [ ] A draft records its approval mode when it is recorded: its listened channel's mode, or the manual-forward mode. Changing a mode later doesn't change drafts already recorded.
- [ ] When conversion finishes, a clean draft (no failed links, caption within limits) in auto mode goes straight to publishing, without a preview or review buttons. Anything else gets today's preview and review summary.
- [ ] All deliveries sent → one result line: "✅ Auto-published ‹first line, ≤60 chars› from ‹listened channel, or "your forward"› → n/n channels". Partial or failed → the preview plus today's result summary (no buttons; the draft is finished).
- [ ] Idempotency and the "a channel gets a draft at most once" guarantee are unchanged (same publisher).
- [ ] Tests: auto, clean → published to every destination channel, result line only, no preview; auto, failed link → preview with Retry / Publish anyway / Reject; auto, one channel fails → preview with "Published to 2 of 3"; manual channel → unchanged; manual-forward mode Auto → a hand forward publishes; mode switched after recording → draft keeps its mode.
