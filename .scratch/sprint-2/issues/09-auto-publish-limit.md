# 09 — Auto-publish limit

**What to build:** At most 200 drafts per rolling hour are auto-published per operator (adjustable, or no limit). A draft over the limit falls back to manual review with a note, so a runaway master channel can't flood the operator's channels.

**Blocked by:** 08 — Approval modes and auto-publish when clean.

**Status:** done

- [x] Publishing settings gain the auto-publish limit per hour (default 200; empty = no limit), with a portal field.
- [x] Before a draft starts auto-publishing, count the operator's `auto_publish_events` in the last hour, under a per-operator lock. Under the limit → record an event and publish. At the limit → the draft falls back to Manual with "Auto-publish limit reached (200/h)" in its review summary.
- [x] `/tick` prunes events older than one hour.
- [x] Tests (with a limit of 2 for speed): 3 clean auto drafts → 2 published, the 3rd waits for review with the note; an hour later → auto again; no limit → all published; two drafts racing for the last slot → only one auto-publishes.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Setting:** `publishing_settings.auto_publish_limit` (default 200, null = no limit; the API takes 1–10000 or null, a left-out field is unchanged) and a portal field (empty = no limit). Migration 0019.
- **Counting** (`publishing_settings.take_auto_publish_slot`, from `review._auto_publish`): with the operator's `users` row locked (`FOR NO KEY UPDATE`, so new drafts still go in), count `auto_publish_events` in the rolling window; under the limit an event is added and commits with the draft's start of publishing. Only once the operator has destination channels, so no slot goes to a draft that ends in review. The window is `auto_publish_limit_window_seconds` (an hour; a server setting so tests can shorten it). `/tick` prunes events past it.
- **Over the limit:** the draft becomes Manual with `review_note` "Auto-publish limit reached (N/h)" at the top of its review summary; committed at once, so the lock isn't held while the preview is sent. A crash before the commit takes no slot.
- **Race:** tested by pausing the first draft inside its transaction (a `FakeTelegram.while_next` hook on its "Converting…" delete) while the second draft's worker runs; verified to fail without the lock. The delete stays inside the transaction: one short call, only holding up that operator's other auto drafts.
- **Review (two-axis) fixes:** lock blocking draft inserts and held through the preview (now `FOR NO KEY UPDATE`, fallback committed first), channels removed mid-check leaving a draft stuck, event time from the transaction's clock (spec); `LimitReached` instead of a bare int, docstrings (standards). Not changed: no test of the /tick prune; the default 200 written in the model, migration and portal.
- Tests: `tests/test_auto_publish_limit.py` (5). Full suite 313 passed; mypy and ruff clean; portal builds.
