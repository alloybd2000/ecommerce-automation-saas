# 08 — A post its source deleted is forgotten for Duplicates

**What to build:** A source deletion gives the post's remembered-post row an outcome that does not count as an earlier post, so a corrected repost is a new post. Changes ADR-0008 as ADR-0009 says.

**Blocked by:** 02.

**Status:** ready-for-agent

- [ ] `duplicates.settle` gains the outcome; `duplicates.spot` skips it as it skips failed and skipped.
- [ ] A post the operator rejected is still remembered.
- [ ] Tests: published, deleted by the source, reposted with the same products from an Auto channel → auto-publishes; rejected, then reposted → Duplicate; channel A deletes, channel B's earlier copy still counts → B's copy is what a third post is a Duplicate of.

## Comments
