# 01 — Verify three Telegram behaviours the design depends on

**What to build:** Nothing shipped: answers, against real Telegram, to the three points under "To verify" in ADR-0009, written into this ticket and into the ADR.

**Blocked by:** nothing.

**Status:** ready-for-human

- [ ] Deleting late: with the test bot as admin of a channel, delete one of its own posts at about 47 hours and one past 48 hours. Record which admin rights it had and the exact refusal, if any.
- [ ] Replacing album media: publish an album with `sendMediaGroup`, then replace one item with `editMessageMedia` using a `file_id` from a post forwarded to the bot. Also edit the caption of the first item and delete one item.
- [ ] Deletions in groups: with a listener account in a channel, a supergroup and a small basic group, delete a post in each and record whether Telethon's `MessageDeleted` carries the chat ID.
- [ ] Bot's own edits: does the bot's edit of its post in the master channel come back to the webhook as `edited_channel_post`? (Also open in master-channel ticket 07.)
- [ ] Update ADR-0009's "To verify" with the answers; flag any that change a decision.

## Comments
