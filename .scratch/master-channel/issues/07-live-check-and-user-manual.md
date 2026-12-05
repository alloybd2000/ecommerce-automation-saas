# 07 — Live check and user manual

**What to build:** The master channel flow is checked against real Telegram, and `docs/user-manual.md` and the deployment guide explain it.

**Blocked by:** 01, 04, 05, 06.

**Status:** ready-for-human

- [ ] `docs/user-manual.md`: creating a private master channel and adding the bot as admin, registering it, reviewing there, what auto-published posts look like, held drafts and their alert, editing a waiting post (wait for "edited by hand"; anyone with edit rights can edit; deleting a post doesn't reject it; pasted links go out as written; auto-published posts can't be edited), and that the operator chat now only gets alerts and notes.
- [ ] `docs/deployment-render.md` and READMEs: register the webhook again after deploying; the operator sets the master channel straight after.
- [ ] `docs/diagrams/sequence-forward-to-review.md` redrawn for the master channel.
- [ ] Live: deploy, re-register the webhook, register a private master channel. Before registering, a deal is held and one alert arrives; after, it appears.
- [ ] Live: Manual source channel → post and buttons in the master channel; Publish now → every destination channel. Auto source channel → post, result line, published. A press from a second account in the master channel is refused.
- [ ] Live: edit a waiting post's text and its photo → "edited by hand" → Publish now sends the edited version. Edit a published post → nothing changes.
- [ ] Live: remove the bot from the master channel → held and alerted; add it back → released.
- [ ] A preview left in the operator chat from before the upgrade still publishes.

## Comments
