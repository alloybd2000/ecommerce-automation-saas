# 06 — Followed posts are checked against their source

**What to build:** On every reconnect, and on a slow timer, the listener asks each listened channel for its followed posts by message ID. A missing post is a source deletion; a newer edit time is a source edit. Both take the paths of 02–05.

**Blocked by:** 03.

**Status:** ready-for-agent

- [ ] `Client` gains a lookup of posts by ID returning, per ID, absent or the post with its edit time; batched per channel.
- [ ] Runs after catch-up on each (re)connect, and every 30 minutes while connected (a server setting).
- [ ] A change already applied from a live event is not applied twice (compare with the edit time and state on the record).
- [ ] An album with some items missing is an item deletion, not a post deletion.
- [ ] A channel the account can no longer read is skipped, not treated as every post deleted.
- [ ] Tests: deleted while disconnected → removed on reconnect; edited while disconnected → applied on reconnect; nothing changed → no Telegram calls to the bot API; live event then re-check → applied once; channel unreadable → nothing deleted; timer finds a deletion whose event never came.

## Comments
