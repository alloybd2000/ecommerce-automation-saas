# 09 — Anyone in the master channel can decide a draft

**What to build:** The operator reviews from a different Telegram account than the one they log in to the portal with, and every press from it is refused with "This isn't your draft." (`docs/research/this-isnt-your-draft-notice.md`). Remove the check on who pressed a review button (ADR-0010, replacing ADR-0006's "Only the operator decides").

**Blocked by:** None — can start immediately.

**Status:** done

- [x] A press by someone other than the draft's operator publishes or rejects the draft, for its operator: to that operator's destination channels.
- [x] ADR-0010 records the decision and what it gives up.
- [x] Spec story 9, the glossary (**Review summary**) and the manual (B2, troubleshooting) follow.
- [x] Tests at the webhook: Publish now by another operator and by a member who isn't an operator; Reject by a member who isn't an operator.

## Comments

**2026-12-07 (implemented, branch `feature/09-anyone-in-the-master-channel-decides`):**

- **The check** (`app/review.py` `_act`): the comparison of the draft's operator with the presser is removed, with its notice `NOT_YOURS` and the lookup of the presser. No schema change.
- **First built as "admins of the master channel who can post decide"**, then dropped for the simpler rule. ADR-0010 keeps it as the option to return to.
- **Left open** (ADR-0010, Consequences): two operators can register the same master channel; a listener account can also be an operator login; the presser is not logged.
- Tests: `tests/test_master_channel_review.py` (anyone can publish, anyone can reject). `tests/test_publish_and_reject.py` lost "another operator cannot press", which no longer holds.
