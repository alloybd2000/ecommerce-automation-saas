# 02 — Duplicate window in Publishing settings

**What to build:** The operator sets how long a post's products are remembered for spotting a Duplicate, or switches the check off. See `../spec.md` and ADR-0008.

**Blocked by:** 01 — Remember each post's products and hold Duplicates for review.

**Status:** done

- [x] Schema, on the `migration` branch (additive): Publishing settings gain the Duplicate window in hours, default 24, nullable (null = off).
- [x] The portal API takes 1–168 or null; a left-out field is unchanged, as with the auto-publish limit.
- [x] The check from ticket 01 uses the operator's window in place of the server setting. Off → nothing is checked; posts are still recorded.
- [x] Portal: a field beside the catch-up window and the auto-publish limit, in hours, empty = off, with a line saying what it does ("A post from a listened channel with the same products as one from the last N hours waits for your decision").
- [x] A change applies to posts arriving from then on; drafts already in the master channel keep their note and their buttons.
- [x] User manual: what a Duplicate is, what the note means, and that a product a channel reposts more often than the window is held every time after the first (shorten the window, or publish by hand).
- [x] Tests: window of 1 hour → a copy after 2 hours is not a Duplicate; off → two copies both auto-publish; off, then on → a copy of a post that arrived while it was off is a Duplicate; the API refuses 0 and 169; the portal builds.

## Comments

**2026-12-06 (implemented, branch `feature/duplicate-window`):**

- **Setting:** `publishing_settings.duplicate_window_hours` (default 24, null = off; the API takes 1–168 or null, a left-out field is unchanged). Migration 0026, written on `migration`.
- **The check** (`duplicates.spot`) reads the operator's window itself, under the lock it already holds. The server setting `duplicate_window_seconds` from ticket 01 is gone, and `process_links` no longer takes a window. `duplicate_memory_keep_seconds` (a week) stays as what `/tick` prunes by, and is why the window stops at 168 hours.
- **Portal:** a "Duplicate window (hours)" field in the Publishing settings card, empty = off. The card's description of a clean draft now includes "not a duplicate".
- **User manual:** a "Duplicates" part in B8, a row in "What works today", the note in the table of the bot's lines, and the troubleshooting row for Auto asking for review.
- **Tests:** time passes by moving `remembered_posts.arrived_at` back (`hours_pass`), so the two window tests of ticket 01 no longer sleep. New: a 1-hour window, off and then on, a waiting Duplicate keeping its note after the window changes, and the API's default and range. `tests/test_duplicates.py` (17). Full suite 408 passed; mypy and ruff clean; the portal builds; one Alembic head (0026).
- Not checked in a browser: the portal field was only typechecked and built.
