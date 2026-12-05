# 04 — Auto-published drafts show in the master channel

**What to build:** A clean draft in auto mode is posted in the master channel, published at once, and gets a result line under its post. The operator chat no longer gets a result line.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** done

- [x] Auto mode, clean draft: the post goes to the master channel, publishing starts without waiting, and a message under it reads as today's result line ("✅ Auto-published … from ‹listened channel or your forward› → n/n channels").
- [x] Partial or failed deliveries: the same place shows today's full result text, no buttons.
- [x] Fallbacks to manual (failed link, text too long, over the auto-publish limit with its note, no destination channels) get the review summary with buttons in the master channel.
- [x] The `auto_result` message to the operator chat is removed for drafts shown in the master channel.
- [x] The auto-publish limit counts as before.
- [x] Tests: auto clean → post and result line in the master channel, published everywhere, nothing in the operator chat; one destination fails; failed link falls back; over the limit falls back; hand forward in auto mode.

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **The post:** the publish job posts an auto-published draft in the master channel before its first delivery, with "Publishing to n channels…" under it (`publishing._Publisher.post_auto_published`). It is in the publish job, not where auto-publishing is decided, so it is retried and resumed with the job; each message is recorded once sent, so a retry doesn't post again.
- **The result:** that message is edited to today's result line when every delivery was sent, or to the full result text otherwise, with no buttons (`_report_auto_published`). No second copy of the post is sent for a partial or failed result, since the post is already there.
- **Best effort:** if the master channel refuses the post for good, publishing goes on, and the post and its result are sent there once publishing is done (the existing `auto_result` job). If it still refuses, nothing is shown: ticket 05's alert covers an unusable master channel.
- **Operator chat:** gets nothing for a draft shown in the master channel. A draft recorded without a master channel behaves as before (result line in the operator chat) until ticket 05.
- **Fallbacks:** unchanged code; with ticket 03 they already show in the master channel. Tested for a failed link and the auto-publish limit. The limit counts as before.
- Tests: `tests/test_master_channel_auto_publish.py` (9), including a publish job retried after a destination's transient error, and the master channel refusing the post. Full suite passed; mypy and ruff clean.
