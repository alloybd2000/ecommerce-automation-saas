---
Status: superseded in part by ADR-0005 (2026-12-03): channels are now listened to, through the operator's own account, which still forwards each post to the bot.
---

# Posts enter by forwarding to the bot, not by listening to channels

The original brief (v2.1, §5.1) had a Telegram user account (Telethon) listening to source channels around the clock. We replaced that with the operator forwarding chosen posts to the publishing bot. A forwarded message arrives with full text, hidden links, URL buttons, and media `file_id`s, so nothing is lost, unlike copy-paste. It needs no user-account session (no OTP, no ban risk), no always-on listener (the bot webhook wakes the service, which suits Render's free tier), and no media storage, because the bot republishes by `file_id`.

## Consequences

- The operator, not a rule, decides which posts enter the system. Automatic pickup of every new post is gone.
- Deliberately re-forwarding a published post is allowed and creates a new draft. No duplicate-content or product-key check runs across drafts. (Changed by ADR-0008 for posts picked up from listened channels; a re-forward by hand is still never checked.)
- Channels with "Restrict saving content" turned on cannot be forwarded from.
- If automatic listening is wanted later, it means bringing back a user-account session and an always-on worker.
