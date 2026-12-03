# 03 — Choosing listened channels

**What to build:** On the Listener page, the operator sees the channels and groups their connected account has joined, and switches listening on per channel. Everything starts off. Their own destination channels are not offered.

**Blocked by:** 02 — Listener connection in the portal.

**Status:** ready-for-agent

- [ ] Portal API: list the account's dialogs that are channels or groups (through the MTProto interface), merged with the stored `listened_channels` rows; refresh re-reads the dialogs. Channels are keyed by chat ID; title and username are cached and updated on refresh.
- [ ] The operator's destination channels (matched by chat ID) are left out of the list and can't be switched on.
- [ ] Switching listening on or off stores it. Default off. A channel the account has left stays listed as "Not joined" and is not listened to.
- [ ] Each channel also shows an approval mode selector (Manual / Auto-publish when clean), stored now and defaulting to Manual. It takes effect in ticket 08; until then the portal shows Auto as "coming soon" or disabled.
- [ ] No connection, or an expired one → the page says so and offers Connect / Reconnect instead of the list.
- [ ] Tests: list excludes destination channels; switch on/off persists; default is off; title change on refresh keeps the switch; operator isolation.
