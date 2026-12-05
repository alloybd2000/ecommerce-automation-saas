# 02 — Register the master channel in the portal

**What to build:** The operator registers one master channel in the portal, sees its status and can replace it. Nothing uses it yet.

**Blocked by:** None — can start immediately.

**Status:** ready-for-agent

- [ ] Storage for one master channel per operator: chat ID, title, username, status, last checked (migration; `docs/models/` entry).
- [ ] Portal API to read, set (by @username or chat ID) and remove it, with the checks destination channels have: the bot is an admin who may post, and so is the operator. Same error texts.
- [ ] The bot also needs the right to edit and delete its own posts there; if Telegram reports it separately, it is checked and explained.
- [ ] Refused with a clear reason: a channel that is one of the operator's destination channels as master channel, and the master channel as a destination channel.
- [ ] The listened channels list leaves the master channel out, as it does destination channels; a channel already listened to can't become the master channel until listening is off.
- [ ] Portal: a "Master channel" card above destination channels, with status, the explanation that drafts are posted and reviewed there, and Replace / Remove.
- [ ] The periodic channel check (`/tick`) covers the master channel; `/health` lists each operator's master channel status.
- [ ] Tests: register, refused for each reason, replace, remove, operator isolation, left out of the listened list, health.

## Comments
