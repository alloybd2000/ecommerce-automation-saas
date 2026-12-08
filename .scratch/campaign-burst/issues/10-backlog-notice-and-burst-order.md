# 10 — Tell the operator about a backlog, and decide what goes first in one

**What to build:** Even with every other ticket done, a destination channel takes at most 20 messages a minute, so a burst of 1,000 posts for one channel needs 50 minutes. The operator should be told, and the order in which a backlog drains should be chosen, not accidental.

**Blocked by:** 02.

**Status:** needs-info

**Open decisions (product owner):**

1. In a backlog, which post goes first: the oldest (today's order, fair but every post is late) or the newest (fresh deals go out on time, old ones may go out stale)?
2. Should a post that has waited longer than some time (say 30 minutes) still auto-publish, or wait in the master channel for the operator's press, or be dropped with a note?
3. Should some listened channels count as more important than others, and go first?

Not blocked by those decisions:

- [ ] When an operator's waiting conversions or deliveries pass a threshold (a server setting), one message in the master channel: how many posts are waiting and about how long the slowest destination channel will take at Telegram's limit. It is edited as the backlog drains, not repeated, and replaced by a closing line when it is gone.
- [ ] A log line per minute while any queue is deep: queue, jobs waiting, oldest wait.
- [ ] Tests: backlog passes the threshold → one notice; it grows → the same message is edited; it drains → the closing line; a second burst → a new notice; below the threshold → none.

Once decided, the order and the age rule are added here as cases.

## Comments
