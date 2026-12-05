# 01 — Rename master channel to source channel

**What to build:** Everything that calls a third-party channel a "master channel" calls it a "source channel". No behaviour changes. `CONTEXT.md` and ADR-0006 already use the new terms; ADR-0005 keeps its wording with a note.

**Blocked by:** None — can start immediately.

**Status:** done

- [x] Portal wording (`portal/src/App.tsx`, `api.ts`, `ListenedChannels.tsx`): "master channel(s)" → "source channel(s)".
- [x] Backend comments, docstrings and operator-facing strings (`app/models.py`, `app/links/`, `app/telegram/updates.py`) and test names and helpers.
- [x] Docs: `docs/user-manual.md`, `docs/models/`, `docs/diagrams/sequence-forward-to-review.md`, READMEs. Old migrations and `docs/research/` notes are left as written.
- [x] No table, column or API field is renamed (none carries the word); if one does, it stays and the ticket says so in a comment.
- [x] `grep -ri "master channel"` outside `.scratch/`, `docs/adr/`, `docs/research/` and old migrations finds only the new meaning.
- [x] Full test suite, mypy, ruff and the portal typecheck pass.

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Wording:** "master channel" → "source channel" in the portal (`App.tsx`, `api.ts`, `ListenedChannels.tsx`), backend comments and docstrings, `docs/user-manual.md`, `docs/models/` and the sequence diagram. The review summary's line is now "Removed N links to the source channel."
- **Code names:** `MasterChannel` → `SourceChannel` and `ForwardedContent.master_channel` → `source_channel` (`app/telegram/updates.py`, `app/links/`), so the old name is free for ADR-0006's master channel. Test helpers and constants follow.
- **One stored name did carry the word:** the `master_channel` key inside `drafts.forwarded_content` / `processed_content` / `publishable_content` (JSONB). New drafts write `source_channel`; `ForwardedContent.from_json` reads either, so drafts stored before the rename keep their source channel. No migration. Test: `test_a_draft_stored_before_the_rename_keeps_its_source_channel`.
- **Left as written:** old migrations, `docs/research/`, ADR-0005 (it has a terminology note), and sample channel names such as "Deals Master" / `@deals_master` in tests.
- Full suite 325 passed; mypy and ruff clean; portal typecheck passes. The grep in the checklist finds nothing.
