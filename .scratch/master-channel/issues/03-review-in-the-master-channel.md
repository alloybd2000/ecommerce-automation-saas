# 03 — Drafts are posted and reviewed in the master channel

**What to build:** With a master channel registered, a draft's post and its review summary go to the master channel, and the operator decides there. Manual mode end to end. Without a master channel, today's operator-chat flow still applies until ticket 05 replaces it with holding.

**Blocked by:** 02 — Register the master channel in the portal.

**Status:** ready-for-agent

- [ ] A draft records the chat its post and summary are in; new drafts use the master channel, existing ones keep the operator chat (migration backfills it).
- [ ] The post (single message or album) and the review summary under it are sent to the master channel; "Converting…" and retry edits happen there too. Drafts with failed links are posted like any other, with Retry / Publish anyway / Reject.
- [ ] Button presses are accepted only from the draft's operator (`callback_query.from`); anyone else gets a short refusal notice and nothing changes.
- [ ] Progress and the per-destination result are edited into the summary in the master channel; published and rejected posts stay there with their outcome.
- [ ] The summary still names the listened channel the draft came from.
- [ ] A post forwarded by hand gets no reply in the operator chat unless it fails before becoming a draft (today's error replies stay).
- [ ] Previews sent to the operator chat before the upgrade keep working: their buttons publish and reject, and their summaries update there.
- [ ] Publishing, deliveries and "at most once per destination channel" are untouched; the master channel never receives a delivery.
- [ ] The fake Telegram gains posting and editing in a channel and a button press in a channel by a given user.
- [ ] Tests: manual draft → post and buttons in the master channel, nothing in the operator chat; Publish now → every destination channel, result in the master channel; Reject; failed link choices; album; press by another user refused; old operator-chat preview still publishes; existing suites pass with a master channel in the fixtures.

## Comments
