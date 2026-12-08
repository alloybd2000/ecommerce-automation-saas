# 07 — Daraz pacing that speeds up when it is safe and backs off when it is not

**What to build:** Replace the fixed 1 to 2 second gap with pacing that follows what ticket 06 found: a shorter gap while Daraz answers normally, a wider one as soon as it throttles, and bulk conversion if the dashboard has it.

**Blocked by:** 06.

**Status:** needs-info

**Open decision (product owner):** how much risk to the operator's Daraz affiliate account is acceptable for speed. The gap exists so that calls "look like a person working, not a flood". A shorter gap is a setting change today; the question is whether to make it, and to what. Decide after 06, and after 01 and 05 show whether 40 new links a minute is ever reached once the same product is asked for once.

Once decided:

- [ ] The gap's range stays a server setting; the default becomes the value agreed.
- [ ] `DarazAdapter.generate` tells throttling apart from other failures (the shape recorded in 06) and raises it as its own error. Today any non-success answer is a failed link.
- [ ] On throttling, the pacer widens that operator's gap (doubling up to a ceiling), the link is tried again later and is not shown as failed, and the gap narrows back after a run of normal answers.
- [ ] If 06 found bulk conversion: a draft's uncached links, and those of drafts waiting behind it, go in one request up to the size found.
- [ ] Tests: normal answers → calls spaced by the configured gap; a throttled answer → the gap widens, the link is retried and ends converted; repeated throttling → the gap stops at its ceiling and the draft's links end failed with a reason the operator can read; other operators are not slowed.

## Comments
