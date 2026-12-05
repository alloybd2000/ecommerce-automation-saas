# 04 — Auto-published drafts show in the master channel

**What to build:** A clean draft in auto mode is posted in the master channel, published at once, and gets a result line under its post. The operator chat no longer gets a result line.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** ready-for-agent

- [ ] Auto mode, clean draft: the post goes to the master channel, publishing starts without waiting, and a message under it reads as today's result line ("✅ Auto-published … from ‹listened channel or your forward› → n/n channels").
- [ ] Partial or failed deliveries: the same place shows today's full result text, no buttons.
- [ ] Fallbacks to manual (failed link, text too long, over the auto-publish limit with its note, no destination channels) get the review summary with buttons in the master channel.
- [ ] The `auto_result` message to the operator chat is removed for drafts shown in the master channel.
- [ ] The auto-publish limit counts as before.
- [ ] Tests: auto clean → post and result line in the master channel, published everywhere, nothing in the operator chat; one destination fails; failed link falls back; over the limit falls back; hand forward in auto mode.

## Comments
