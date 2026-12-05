# 03 — Drafts are posted and reviewed in the master channel

**What to build:** With a master channel registered, a draft's post and its review summary go to the master channel, and the operator decides there. Manual mode end to end. Without a master channel, today's operator-chat flow still applies until ticket 05 replaces it with holding.

**Blocked by:** 02 — Register the master channel in the portal.

**Status:** done (one test item moved to ticket 05, see the comment)

- [x] A draft records the chat its post and summary are in; new drafts use the master channel, existing ones keep the operator chat (migration backfills it).
- [x] The post (single message or album) and the review summary under it are sent to the master channel; "Converting…" and retry edits happen there too. Drafts with failed links are posted like any other, with Retry / Publish anyway / Reject.
- [x] Button presses are accepted only from the draft's operator (`callback_query.from`); anyone else gets a short refusal notice and nothing changes.
- [x] Progress and the per-destination result are edited into the summary in the master channel; published and rejected posts stay there with their outcome.
- [x] The summary still names the listened channel the draft came from.
- [x] A post forwarded by hand gets no reply in the operator chat unless it fails before becoming a draft (today's error replies stay).
- [x] Previews sent to the operator chat before the upgrade keep working: their buttons publish and reject, and their summaries update there.
- [x] Publishing, deliveries and "at most once per destination channel" are untouched; the master channel never receives a delivery.
- [x] The fake Telegram gains posting and editing in a channel and a button press in a channel by a given user.
- [x] Tests: manual draft → post and buttons in the master channel, nothing in the operator chat; Publish now → every destination channel, result in the master channel; Reject; failed link choices; album; press by another user refused; old operator-chat preview still publishes.
- [ ] ~~Existing suites pass with a master channel in the fixtures.~~ Moved to ticket 05 (see the comment).

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Where a draft is shown:** `drafts.review_chat_id` (migration 0022, backfilled with `operator_chat_id`), fixed when the draft is recorded (`drafts._review_chat_id`): the operator's master channel if they have one, else the operator chat. "Converting…", the post, the review summary, retry redraws, progress, the result and "Rejected" all use it (`app/review.py`, `app/publishing.py`). `operator_chat_id` stays for alerts and, until ticket 04, the auto-publish result line.
- **Only the operator decides:** unchanged code. A press already carries the user who pressed and is checked against the draft's operator, whichever chat it came from; anyone else gets "This isn't your draft." Tested for another operator and for a member who isn't an operator, on Publish now and Reject.
- **Old previews:** a draft recorded before the master channel was set keeps the operator chat: its buttons publish and its summary updates there, and nothing is posted to the master channel for it. A draft recorded in a master channel that is later removed stays there.
- **Publishing:** untouched. The master channel gets the two summary edits and no delivery.
- **Hand forwards:** with a master channel, nothing is sent to the operator chat for a draft (the acknowledgement is in the master channel too).
- **Fakes:** the fake Telegram answers a message sent to a channel as a channel message; `tests/updates.button_press` builds a press in a channel for a negative chat ID. Helpers `with_master_channel` and `messages_in` in `tests/review_helpers.py`.
- **Until ticket 04:** an auto-published draft's "Converting…" appears in the master channel and is deleted, and its result line still goes to the operator chat.
- **Not done here, moved to ticket 05:** "existing suites pass with a master channel in the fixtures". The operator-chat path still exists until ticket 05 removes it, and the existing suites are what cover it meanwhile; they move to the master channel when that path goes.
- **Known gap until ticket 05:** if the bot loses its rights in the master channel, a new draft's post is refused and the draft stays in `converting`: nothing is shown anywhere and nobody is alerted. Ticket 05 (holding and the alert) closes it and now says so.
- **Review (two-axis):** standards: `docs/models/` brought up to date (`draft.md`, `master-channel.md`); comments no longer cite ADR-0006 for the operator-chat fallback, which the ADR doesn't have; `_review_chat_id`, `messages_in`, `reviewing_operator_id` named for what they return; `send_post`'s docstring. Spec: tests added for Publish anyway and for Retry redrawing the post and its buttons in the master channel, and for rejecting an old operator-chat preview. Not changed: the `review_chat_id` / `summary_message_id` pair is passed at five call sites; migration 0022 adds a NOT NULL column without a default (one process deploys and migrates).
- Tests: `tests/test_master_channel_review.py` (17). Full suite passed; mypy and ruff clean.
