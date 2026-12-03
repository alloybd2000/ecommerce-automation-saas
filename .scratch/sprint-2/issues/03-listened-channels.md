# 03 — Choosing listened channels

**What to build:** On the Listener page, the operator sees the channels and groups their connected account has joined, and switches listening on per channel. Everything starts off. Their own destination channels are not offered.

**Blocked by:** 02 — Listener connection in the portal.

**Status:** done

- [x] Portal API: list the account's dialogs that are channels or groups (through the MTProto interface), merged with the stored `listened_channels` rows; refresh re-reads the dialogs. Channels are keyed by chat ID; title and username are cached and updated on refresh.
- [x] The operator's destination channels (matched by chat ID) are left out of the list and can't be switched on.
- [x] Switching listening on or off stores it. Default off. A channel the account has left stays listed as "Not joined" and is not listened to.
- [x] Each channel also shows an approval mode selector (Manual / Auto-publish when clean), stored now and defaulting to Manual. It takes effect in ticket 08; until then the portal shows Auto as "coming soon" or disabled.
- [x] No connection, or an expired one → the page says so and offers Connect / Reconnect instead of the list.
- [x] Tests: list excludes destination channels; switch on/off persists; default is off; title change on refresh keeps the switch; operator isolation.

## Comments

**2026-12-04 (implemented, branch `sprint-2/listening-and-auto-publish-plan`):**

- **Read live, store little:** the account's chats are read from Telegram (`Mtproto.list_dialogs`) on every list, so "Refresh" is a re-read. Only chats the operator has set something on get a `listened_channels` row: a personal account's other chats aren't stored. Stored rows keep their title, username and kind up to date from each listing, keyed by chat ID.
- **Left out:** private chats (people, bots), and the operator's destination channels. Registering a destination channel also switches listening off on it, so it can't feed auto-publish even if it was switched on before.
- **Left channels:** listed as "Not joined" and switched off (stored). Rejoining takes switching it on again; switching on a chat the account isn't in is refused.
- **Approval mode:** stored (`manual` default, `auto_when_clean`); the portal disables Auto as "coming soon" until ticket 08.
- **Session ended by Telegram** (logged out elsewhere, revoked, banned): listing marks the connection Expired (`connection.record_expired`, guarded by `connected_at` like merchant connections) and the card shows Reconnect. **Ticket 05** still adds the single alert, and detection in the running listener.
- **API:** `GET /api/listener/channels`, `PUT /api/listener/channels/{chat_id}` `{listening?, approval_mode?}`.
- **Portal:** "Listened channels" inside the Listener card, shown while the connection is Active: switch and approval mode per channel, Refresh.
- **Deviation:** `last_seen_message_id` from the spec's data model is left for ticket 06, which uses it. Added a `kind` column (channel / group) for the portal's "Group" badge.
- **Review (two-axis) fixes:** destination after listening, left-channel listening state, expiry on ended session (spec); duplicated dialog fields, double destinations query, class-level reasons on `ListenerNotConnected`/`ListenerExpired`, clearer names (`ChatKind.PRIVATE`, `_refresh_from`), a named `ListenedChannelChanges` type (standards). Not changed: the portal's per-component `errorMessage` copies (an existing pattern), and `_run`'s single error map in `app/portal/listener.py` (revisit when it grows).
- Tests: `tests/test_listened_channels.py` (13). Full suite 263 passed; mypy and ruff clean; portal builds.
