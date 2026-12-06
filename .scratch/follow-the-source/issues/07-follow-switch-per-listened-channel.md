# 07 — "Follow edits and deletions" switch on each listened channel

**What to build:** Each listened channel has a switch, on by default, shown in the portal next to its approval mode. Off → that channel's edits and deletions are ignored from that moment.

**Blocked by:** 02.

**Status:** ready-for-agent

- [ ] Schema, on the `migration` branch (additive): a boolean on `listened_channels`, default true, so existing channels follow.
- [ ] Portal API and page: the switch beside the approval mode, with one line of explanation.
- [ ] Off: changes in that channel are ignored, including for posts picked up while it was on. What is published stays. On again: posts still inside the follow window are followed again, and the next re-check (06) applies what was missed.
- [ ] Tests: off → a deletion and an edit do nothing; default is on for a newly listed and for an existing channel; another operator can't change it.

## Comments
