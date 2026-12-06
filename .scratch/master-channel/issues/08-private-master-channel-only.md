# 08 — Only a private channel can be the master channel

**What to build:** The spec, ADR-0006 and the manual all say the master channel is private, because it holds unreviewed drafts, failed links and rejected posts. The code never checked: a public channel could be registered, by @username or chat ID. Refuse it, and stop using a master channel that is made public later.

**Blocked by:** None — can start immediately.

**Status:** done

- [x] Registration refuses a public channel (one with an @username) with a clear reason, whether it is typed as @username or as a chat ID. A refused replacement keeps the current master channel.
- [x] Re-verify finds a master channel that has been made public: its status says so, it is not usable, and drafts are held until it is private again.
- [x] The held-drafts alert in the operator chat and the portal card say what to do when the channel is public.
- [x] Portal: the card asks for a chat ID only, and shows the new status.
- [x] Spec story 2, issue 02, the manual and `docs/models/master-channel.md` follow.
- [x] Tests at the portal API: refused by @username and by chat ID, made public then private again, drafts held while public.

## Comments

**2026-12-06 (implemented, branch `fix/08-private-master-channel-only`):**

- **Registration** (`app/master_channel.py` `register`): a chat with an @username is refused with `IS_PUBLIC`, after the destination and listened checks, so those keep their more specific reasons.
- **Re-verify:** a master channel the bot can post in but that now has an @username gets the new status `public` (`ChannelStatus.PUBLIC`, a string column, so no migration). `usable_chat_id` already needs `ok`, so drafts are held; the alert and the portal card say to make it private and re-verify. `/tick` re-verifies a master channel with held drafts, so it is picked up again by itself once private.
- **Limit:** Telegram doesn't tell the bot when a channel's type changes. A channel made public is noticed only at a re-verify (the button, or `/tick` while drafts are held for another reason), not before the next draft is posted.
- **Portal:** the card asks for a chat ID only and has a "Public" badge. The API still parses an @username, so typing a public channel's name gets the clear refusal instead of "not a channel reference".
- Tests: `tests/test_master_channel.py` (refused by @username and by chat ID; made public and private again), `tests/test_held_drafts.py` (held while public, released when private).
