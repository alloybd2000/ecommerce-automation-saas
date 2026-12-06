# 02 — Register the master channel in the portal

**What to build:** The operator registers one master channel in the portal, sees its status and can replace it. Nothing uses it yet.

**Blocked by:** None — can start immediately.

**Status:** done

- [x] Storage for one master channel per operator: chat ID, title, username, status, last checked (migration; `docs/models/` entry).
- [x] Portal API to read, set (by chat ID; a public channel is refused, issue 08) and remove it, with the checks destination channels have: the bot is an admin who may post, and so is the operator. Same error texts.
- [x] The bot also needs the right to edit and delete its own posts there; if Telegram reports it separately, it is checked and explained.
- [x] Refused with a clear reason: a channel that is one of the operator's destination channels as master channel, and the master channel as a destination channel.
- [x] The listened channels list leaves the master channel out, as it does destination channels; a channel already listened to can't become the master channel until listening is off.
- [x] Portal: a "Master channel" card above destination channels, with status, the explanation that drafts are posted and reviewed there, and Replace / Remove.
- [x] The periodic channel check (`/tick`) covers the master channel; `/health` lists each operator's master channel status.
- [x] Tests: register, refused for each reason, replace, remove, operator isolation, left out of the listened list, health.

## Comments

**2026-12-05 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Storage:** `master_channels` (migration 0021, model `MasterChannel`), one row per operator (`user_id` unique). `docs/models/master-channel.md`.
- **Registry** (`app/master_channel.py`): `register` sets or replaces it, `reverify`, `remove`. The admin checks were pulled out of `channels.register` into `channels.administered_channel`, so both use the same checks and error texts.
- **API** (`app/portal/master_channel.py`): `GET /api/master-channel` → `{"master_channel": {...} | null}`, `PUT` (`{"channel": "..."}`), `POST /verify`, `DELETE`. 422 with the reason when refused, 502 when Telegram doesn't answer, 404 when there is none.
- **Kept apart:** a destination channel is refused as master channel and the master channel as a destination channel (per operator: another operator may use the same channel differently). The listened channels list leaves it out, switching listening on for it is refused (409), a channel being listened to is refused as master channel until listening is off, and the listener never picks up posts from it.
- **Health:** `/health` gains `master_channels` (operator, status, last check).
- **Portal:** a "Master channel" card above destination channels (`portal/src/MasterChannel.tsx`): set, status, Re-verify, Replace, Remove.
- **Two checklist items turned out not to apply:**
  - *Edit and delete rights:* a bot that may post in a channel can already edit and delete its own posts there; the Bot API's `can_edit_messages` and `can_delete_messages` are about other people's posts. Nothing extra is checked.
  - *The periodic channel check:* `/tick` has no channel check today; destination channels are re-checked by Re-verify and before each send. The master channel has Re-verify now, and ticket 05 records a failed post as its status.
- **Note for ticket 03:** the card's description already says drafts are posted and reviewed there, which becomes true with ticket 03.
- Tests: `tests/test_master_channel.py` (18). Full suite 343 passed; mypy and ruff clean; portal builds.
