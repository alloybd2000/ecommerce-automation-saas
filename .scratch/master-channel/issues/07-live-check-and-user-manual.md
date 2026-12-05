# 07 — Live check and user manual

**What to build:** The master channel flow is checked against real Telegram, and `docs/user-manual.md` and the deployment guide explain it.

**Blocked by:** 01, 04, 05, 06.

**Status:** ready-for-human

- [x] `docs/user-manual.md`: creating a private master channel and adding the bot as admin, registering it, reviewing there, what auto-published posts look like, held drafts and their alert, editing a waiting post (wait for "edited by hand"; anyone with edit rights can edit; deleting a post doesn't reject it; pasted links go out as written; auto-published posts can't be edited), and that the operator chat now only gets alerts and notes.
- [x] `docs/deployment-render.md` and READMEs: register the webhook again after deploying; the operator sets the master channel straight after.
- [x] `docs/diagrams/sequence-forward-to-review.md` redrawn for the master channel.
- [ ] Live: deploy, re-register the webhook, register a private master channel. Before registering, a deal is held and one alert arrives; after, it appears.
- [ ] Live: Manual source channel → post and buttons in the master channel; Publish now → every destination channel. Auto source channel → post, result line, published. A press from a second account in the master channel is refused.
- [ ] Live: edit a waiting post's text and its photo → "edited by hand" → Publish now sends the edited version. Edit a published post → nothing changes.
- [ ] Live: remove the bot from the master channel → held and alerted; add it back → released.
- [ ] A preview left in the operator chat from before the upgrade still publishes.

## Comments

**2026-12-05 (docs written, branch `sprint-2/listening-and-auto-publish-plan`; the live checks are still open):**

- **`docs/user-manual.md`:** a new section B2 "Set your master channel" (creating it, the bot as admin, finding a private channel's chat ID, who can do what there, and "When drafts are waiting": the alert, Re-verify, the skipped note). The later sections moved down one (B3–B9) and their cross-references follow. B3 and B5 say drafts appear and are reviewed in the master channel; B5 gained "Editing a draft before you publish it" with every limit from the grilling; B7 and B8 cover listening and auto-publish through the master channel and split the bot's lines into those under a post and those in the operator chat; B9 has new troubleshooting rows.
- **`docs/deployment-render.md`:** step 6 says to run `set-webhook` again after a release that handles a new kind of update; step 7 has the operator set their master channel; a new "Upgrading to master channels" under Later deploys gives the two steps in order and what happens in between; two troubleshooting rows. `backend/README.md` quick start sets the master channel before the first forward.
- **Diagrams:** `sequence-forward-to-review.md` redrawn (acknowledgement and post in the master channel, held drafts, and two new diagrams for release and for an edited post). Also brought up to date: `sequence-listening.md` (auto-publish result), `er-diagram.md` (`master_channels`, the new columns), the C4 and architecture labels, and the job list in `sequence-background-jobs.md`. `sequence-review-and-publish.md` was not redrawn: its steps are unchanged. The Mermaid diagrams were edited by hand and not rendered.
- **Still for a human, against real Telegram:** the five "Live" items and the old-preview item above. Things only the live check can settle: whether Telegram reports the bot's own edit of a post back to it as `edited_channel_post`; that a button press in a channel arrives with the presser's ID as the tests assume; that a private channel's chat ID is accepted as typed; what Telegram's refusal reads like when the bot is removed or loses "Post messages" (the code keys on a 403, "chat not found", "not enough rights" and "administrator rights").
