# 09 — Auto-publish limit

**What to build:** At most 200 drafts per rolling hour are auto-published per operator (adjustable, or no limit). A draft over the limit falls back to manual review with a note, so a runaway master channel can't flood the operator's channels.

**Blocked by:** 08 — Approval modes and auto-publish when clean.

**Status:** ready-for-agent

- [ ] Publishing settings gain the auto-publish limit per hour (default 200; empty = no limit), with a portal field.
- [ ] Before a draft starts auto-publishing, count the operator's `auto_publish_events` in the last hour, under a per-operator lock. Under the limit → record an event and publish. At the limit → the draft falls back to Manual with "Auto-publish limit reached (200/h)" in its review summary.
- [ ] `/tick` prunes events older than one hour.
- [ ] Tests (with a limit of 2 for speed): 3 clean auto drafts → 2 published, the 3rd waits for review with the note; an hour later → auto again; no limit → all published; two drafts racing for the last slot → only one auto-publishes.
