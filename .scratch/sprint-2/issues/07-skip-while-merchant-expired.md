# 07 — Skip listened posts while a merchant connection is expired

**What to build:** While the operator's Daraz connection is expired, listened posts whose merchant links are all Daraz are skipped and counted instead of becoming failed-link drafts. When the operator reconnects Daraz, one line tells them how many were skipped. Manual forwards work as before.

**Blocked by:** 04 — Listened posts reach the bot.

**Status:** done

- [x] In the listener's filter (ticket 04), a post whose matched links all belong to merchants with an Expired connection is skipped, and the count on that merchant connection goes up. A post that also has a link of an Active merchant is forwarded as usual.
- [x] When the merchant connection becomes Active again (new cookies, or the merchant accepting the old ones), the count is sent as one line ("Skipped N Daraz posts from listened channels while your Daraz connection was expired.") and reset. Zero → no line.
- [x] Skipped posts are not caught up later.
- [x] Manual forwards while expired still become failed-link drafts, as today.
- [x] Tests: Daraz expired → 3 listened Daraz posts → no drafts; new cookies → one line "Skipped 3"; manual forward while expired → failed-link draft; expired again later → counting starts from 0.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Skipping** (`connections.skip_if_expired`, from `pickups._pick_up`): a listened post whose merchant links all belong to merchants with an Expired connection is counted on those connections (`merchant_connections.skipped_while_expired`, migration 0017) and not forwarded. A merchant with no connection at all is not expired: its posts are forwarded (failed-link drafts, as today). The skipped post keeps its pickup row, so a post heard twice (live and in catch-up, or redelivered) counts once; it is marked seen, so catch-up doesn't bring it back.
- **Reporting** (`connections._report_skipped`): when the connection is Active again, by new cookies (`save`) or the merchant accepting them (`record_verified`, whose callers now pass `jobs`), the count is read and reset in one locked statement and one line is queued: "Skipped N Daraz posts from listened channels while your Daraz connection was expired." Zero → nothing. The increment only applies while the connection is Expired, so a late one can't leak into the next report. If the note can't be queued, the reset is rolled back and the count kept.
- **Known limits:** disconnecting deletes the connection and its count (no line). The "merchant accepted the old cookies" path is covered by `record_verified`'s guard (an expiry found after the link was asked stays) but has no test of its own here.
- **Review (two-axis) fixes:** double count, increment after reset, lost count on a failed queue (spec); one helper for a post's merchants, guard order, why-note on the CTE (standards). Not changed: the note job lives in `app/expiry.py` beside the merchant alert; the `post`/`posts` plural is written twice.
- Tests: `tests/test_listened_while_expired.py` (4). Full suite 299 passed; mypy and ruff clean.
