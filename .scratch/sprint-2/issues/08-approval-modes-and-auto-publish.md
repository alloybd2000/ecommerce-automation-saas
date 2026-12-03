# 08 — Approval modes and auto-publish when clean

**What to build:** Each listened channel can be set to Auto-publish when clean, and posts forwarded by hand have their own approval mode in publishing settings. A clean draft in auto mode publishes straight away and leaves a single result line in the operator chat. A draft with failed links, or a delivery that fails, shows the full preview as today.

**Blocked by:** 04 — Listened posts reach the bot. Uses sprint 1 ticket 11's publishing settings; if that hasn't landed, this ticket creates `publishing_settings` with only the fields below and a minimal portal section for them.

**Status:** done

- [x] Publishing settings gain: approval mode for manual forwards (default Manual) and the catch-up window in minutes (default 30, used by ticket 06). Portal fields for both.
- [x] The approval mode selector on listened channels (ticket 03) is enabled.
- [x] A draft records its approval mode when it is recorded: its listened channel's mode, or the manual-forward mode. Changing a mode later doesn't change drafts already recorded.
- [x] When conversion finishes, a clean draft (no failed links, caption within limits) in auto mode goes straight to publishing, without a preview or review buttons. Anything else gets today's preview and review summary.
- [x] All deliveries sent → one result line: "✅ Auto-published ‹first line, ≤60 chars› from ‹listened channel, or "your forward"› → n/n channels". Partial or failed → the preview plus today's result summary (no buttons; the draft is finished).
- [x] Idempotency and the "a channel gets a draft at most once" guarantee are unchanged (same publisher).
- [x] Tests: auto, clean → published to every destination channel, result line only, no preview; auto, failed link → preview with Retry / Publish anyway / Reject; auto, one channel fails → preview with "Published to 2 of 3"; manual channel → unchanged; manual-forward mode Auto → a hand forward publishes; mode switched after recording → draft keeps its mode.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Publishing settings** (`app/publishing_settings.py`, `publishing_settings` table, migration 0018): sprint 1 ticket 11 never landed, so this creates the table with only the manual-forward approval mode (default Manual) and the catch-up window (default 30, 1–1440 minutes), and a minimal "Publishing settings" card in the portal. Ticket 06's catch-up now reads the window per operator; the server setting is gone. `ApprovalMode` moved here from `app/listener/channels.py`.
- **Recording:** the webhook fixes `drafts.approval_mode` when the draft is recorded (`approval_mode_for`: the listened channel's mode, else the manual-forward mode). An album's mode follows its first listened part.
- **Auto-publish** (`review._auto_publish`): after conversion, a draft in auto mode that is clean (no failed links, and text within Telegram's caption/message limit: `drafts.fits_telegram`) goes straight to publishing, never shown; its "Converting…" message is deleted. Only before it was ever shown: a draft retried from review stays in review. No destination channels → review. The draft records `auto_published_from` (the listened channel's title then, or "your forward").
- **Result** (`publishing._report_auto_published`, job `auto_result`): all deliveries sent → "✅ Auto-published ‹first line, ≤60› from ‹source› → n/n channels". Otherwise the preview, then today's result text, no buttons. The preview and the result are separate jobs, each queued once per draft. Same publisher, so "at most once" per channel and resuming after a crash are unchanged.
- **Review (two-axis) fixes:** the source said "your forward" if the listened channel was deleted meanwhile; a permanent error on the preview lost the result; the result could be queued twice (spec); typed approval mode through recording, owner-scoped title lookup, an explicit auto-published marker instead of "no preview", tests for the length limit and operator isolation (standards). Not changed: the ack delete under the draft's row lock (as the preview sends are); result-line text built in `publishing.py`.
- Tests: `tests/test_auto_publish.py` (9). Full suite 308 passed; mypy and ruff clean; portal builds.
