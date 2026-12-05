# 05 — Hold drafts while there is no usable master channel

**What to build:** The master channel becomes required. A draft that can't be posted there is held and the operator alerted once; when the master channel works again, recent held drafts are posted and old ones skipped. The operator-chat review path for new drafts is removed.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** ready-for-agent

- [ ] No master channel set → the converted draft is held (a status of its own); nothing is previewed in the operator chat.
- [ ] Posting fails because the bot can't post in the master channel (removed, rights lost, channel gone) → the master channel is marked unusable and the draft held. Transient failures retry as preview sends do today.
- [ ] Since ticket 03, a draft whose post is refused for good by the master channel (the bot lost its rights) stays in `converting` with nothing shown and no alert, and nothing re-queues it (`resume_interrupted` covers only `publishing`). Holding must catch these, including any already stuck when this ticket lands; the review chat of a held draft is set when it is released, not when it is recorded.
- [ ] One alert in the operator chat per outage ("Set your master channel in the portal" / "The bot can't post in your master channel …"), not one per draft; a new outage after a recovery alerts again.
- [ ] Registering a master channel, or its check passing again, releases held drafts: those newer than the operator's catch-up window are posted in order (then manual or auto as usual), older ones are dropped with one note in the operator chat saying how many.
- [ ] Held drafts don't count against the auto-publish limit until released.
- [ ] The portal's master channel card shows how many drafts are held.
- [ ] Drafts already shown in the operator chat before the upgrade are not held or moved.
- [ ] The existing review, publishing, auto-publish, album and listened-post suites get a master channel in their fixtures and assert on it instead of the operator chat (moved from ticket 03); one test keeps a draft that was shown in the operator chat before the upgrade.
- [ ] Tests: no master channel → held, one alert for several drafts; registered → recent posted, old skipped with a count; bot loses rights mid-way → held and alerted, recovers on re-check; auto drafts publish on release; operator isolation.

## Comments
