# 09 — Live check and user manual

**What to build:** The feature is checked against real Telegram, and the user manual, model docs and diagrams explain it.

**Blocked by:** 02–08.

**Status:** ready-for-human

- [ ] `docs/user-manual.md`: what happens when a source edits or deletes a post, the 48 hours, the deletion record, why a hand edit stops source edits, the switch, and the admin rights the bot needs in destination channels.
- [ ] `docs/models/`: the followed-post table; the changed `listened-channel`, `remembered-post` and `draft` pages.
- [ ] `docs/diagrams/`: a sequence for a source edit and one for a source deletion.
- [ ] Live: source edits a published post's price → master and every destination change. Source deletes it → gone everywhere, record in the master channel.
- [ ] Live: waiting draft edited by the source; hand-edited draft then source edit; album caption, replaced photo, deleted item.
- [ ] Live: redeploy, delete a source post meanwhile → removed after the restart.
- [ ] Live: switch off → nothing follows.

## Comments
