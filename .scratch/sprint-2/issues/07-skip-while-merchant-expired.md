# 07 — Skip listened posts while a merchant connection is expired

**What to build:** While the operator's Daraz connection is expired, listened posts whose merchant links are all Daraz are skipped and counted instead of becoming failed-link drafts. When the operator reconnects Daraz, one line tells them how many were skipped. Manual forwards work as before.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** ready-for-agent

- [ ] In the listener's filter (ticket 04), a post whose matched links all belong to merchants with an Expired connection is skipped, and the count on that merchant connection goes up. A post that also has a link of an Active merchant is forwarded as usual.
- [ ] When the merchant connection becomes Active again (new cookies, or the merchant accepting the old ones), the count is sent as one line ("Skipped N Daraz posts from listened channels while your Daraz connection was expired.") and reset. Zero → no line.
- [ ] Skipped posts are not caught up later.
- [ ] Manual forwards while expired still become failed-link drafts, as today.
- [ ] Tests: Daraz expired → 3 listened Daraz posts → no drafts; new cookies → one line "Skipped 3"; manual forward while expired → failed-link draft; expired again later → counting starts from 0.
