# 01 — Rename master channel to source channel

**What to build:** Everything that calls a third-party channel a "master channel" calls it a "source channel". No behaviour changes. `CONTEXT.md` and ADR-0006 already use the new terms; ADR-0005 keeps its wording with a note.

**Blocked by:** None — can start immediately.

**Status:** ready-for-agent

- [ ] Portal wording (`portal/src/App.tsx`, `api.ts`, `ListenedChannels.tsx`): "master channel(s)" → "source channel(s)".
- [ ] Backend comments, docstrings and operator-facing strings (`app/models.py`, `app/links/`, `app/telegram/updates.py`) and test names and helpers.
- [ ] Docs: `docs/user-manual.md`, `docs/models/`, `docs/diagrams/sequence-forward-to-review.md`, READMEs. Old migrations and `docs/research/` notes are left as written.
- [ ] No table, column or API field is renamed (none carries the word); if one does, it stays and the ticket says so in a comment.
- [ ] `grep -ri "master channel"` outside `.scratch/`, `docs/adr/`, `docs/research/` and old migrations finds only the new meaning.
- [ ] Full test suite, mypy, ruff and the portal typecheck pass.

## Comments
