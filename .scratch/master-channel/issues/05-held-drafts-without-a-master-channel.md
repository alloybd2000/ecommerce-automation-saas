# 05 — Hold drafts while there is no usable master channel

**What to build:** The master channel becomes required. A draft that can't be posted there is held and the operator alerted once; when the master channel works again, recent held drafts are posted and old ones skipped. The operator-chat review path for new drafts is removed.

**Blocked by:** 03 — Drafts are posted and reviewed in the master channel.

**Status:** done

- [x] No master channel set → the converted draft is held (a status of its own); nothing is previewed in the operator chat.
- [x] Posting fails because the bot can't post in the master channel (removed, rights lost, channel gone) → the master channel is marked unusable and the draft held. Transient failures retry as preview sends do today.
- [x] Since ticket 03, a draft whose post is refused for good by the master channel (the bot lost its rights) stays in `converting` with nothing shown and no alert, and nothing re-queues it (`resume_interrupted` covers only `publishing`). Holding must catch these, including any already stuck when this ticket lands; the review chat of a held draft is set when it is released, not when it is recorded.
- [x] One alert in the operator chat per outage ("Set your master channel in the portal" / "The bot can't post in your master channel …"), not one per draft; a new outage after a recovery alerts again.
- [x] Registering a master channel, or its check passing again, releases held drafts: those newer than the operator's catch-up window are posted in order (then manual or auto as usual), older ones are dropped with one note in the operator chat saying how many.
- [x] Held drafts don't count against the auto-publish limit until released.
- [x] The portal's master channel card shows how many drafts are held.
- [x] Drafts already shown in the operator chat before the upgrade are not held or moved.
- [x] The existing review, publishing, auto-publish, album and listened-post suites get a master channel in their fixtures and assert on it instead of the operator chat (moved from ticket 03); one test keeps a draft that was shown in the operator chat before the upgrade.
- [x] Tests: no master channel → held, one alert for several drafts; registered → recent posted, old skipped with a count; bot loses rights mid-way → held and alerted, recovers on re-check; auto drafts publish on release; operator isolation.

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Required:** a draft no longer falls back to the operator chat. Its review chat (`drafts.review_chat_id`, now nullable, migration 0023) is set when it is first posted, not when it is recorded: the operator's master channel if its status is `ok`.
- **Held** (`DraftStatus.HELD`, `review._hold`): the draft is still converted, then kept with nothing shown, when the operator has no master channel, when it is known not to work, or when it refuses the acknowledgement or the post because the bot can't post there (removed, rights lost, channel gone: `master_channel.record_refusal`, which also records that as the channel's status). Other refusals and transient errors behave as before.
- **One alert per outage** (`users.master_channel_alerted_at`, `master_channel.alert_once`, job `master_channel_alert`): in the operator chat, saying to set the master channel, or naming it and saying to make the bot an admin and re-verify. Cleared when held drafts are released, so the next outage alerts again.
- **Release** (`master_channel.release_held`): on registering a master channel, on Re-verify finding it `ok`, and on `/tick`, which looks again at master channels that didn't work and have drafts held (`recheck_unusable`). Held drafts go back through the usual job, oldest first, so they are reviewed or auto-published as usual; those older than the operator's catch-up window are deleted, with one note ("…skipped N drafts held longer than M min.").
- **Stuck since ticket 03:** a draft still `converting` after 10 minutes with a review chat and nothing posted is released like a held one.
- **Auto drafts:** the auto-publish slot is taken only when a draft is released and decided. If the master channel refuses an auto-published draft's post, that draft is already on its way out: it is published, the channel is marked, the operator alerted, and the next drafts are held.
- **Portal:** `GET/PUT /api/master-channel` and `/verify` return `held_drafts`; the card shows how many are waiting and what to do.
- **Old operator-chat drafts** keep their review chat and are never held or moved. The system can no longer make one, so the two tests for them write what the upgrade left behind (`review_helpers.shown_in_the_operator_chat`).
- **Test suites:** every operator a test logs in gets a master channel (`conftest.give_master_channel`; `@pytest.mark.without_master_channel` for tests about not having one), and the review, publishing, auto-publish, album, catch-up and listened-post suites assert on it instead of the operator chat.
- **Not done / to know:**
  - Held drafts are kept until a master channel works; nothing prunes them if the operator never sets one.
  - The age that decides skipping is the draft's own (since it was forwarded), not how long the master channel was out.
  - "Converting…" left in a master channel that then refused the post is not cleaned up (the bot can't delete there any more).
  - A draft waiting for review in a master channel the operator then replaces stays in the old one.
- Tests: `tests/test_held_drafts.py` (13). Full suite 379 passed; mypy and ruff clean; portal builds.

**2026-12-05 (after the branch review):**

- **Held with a working master channel:** a draft held while the operator has a usable master channel (refused by a channel that is no longer theirs, or held just as theirs started working) is released at once (`review._hold`), and `/tick` releases any still held for a working channel (`master_channel.recheck_held`, was `recheck_unusable`). An alert that finds nothing wrong no longer counts as the outage's one alert.
- **Stuck since ticket 03, removed:** the clause that released a draft still `converting` after 10 minutes could queue a second job for one that was only slow. No deployed database has such drafts (ticket 03 never ran without ticket 05 outside this branch), so it is gone.
- **Review chat after a rollback:** a draft sent to review after auto-publishing found its destination channels gone keeps its review chat (`review._show`). No test: it needs two races at once.
