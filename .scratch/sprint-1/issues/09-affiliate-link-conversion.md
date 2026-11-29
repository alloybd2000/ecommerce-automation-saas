# 09 — Affiliate link conversion

**What to build:** Every Daraz link in a forwarded post becomes the operator's own affiliate link, at exactly the same place, before the preview arrives. If some links fail, the operator can retry or publish anyway with clean URLs. This is sprint 1's "done when" demo.

**Blocked by:** 05 — Publish now / Reject; 07 — Daraz link detection and cleaning; 08 — Daraz connection in the portal.

**Status:** ready-for-agent

- [x] Each Daraz link is converted through the operator's Daraz connection, using the clean URL (another affiliate's code is never passed on).
- [x] Per-operator cache of affiliate links by product key, kept 7 days. A cache hit makes no Daraz call.
- [x] Calls to Daraz are spaced by a random 1–2 s.
- [x] Converted links are rewritten at their exact location (visible text, text-link entity, button) without re-parsing the text.
- [x] The bot acknowledges the forward ("Converting…") and then edits it into the preview with a summary such as "Daraz ×2 ✓" or "⚠ 1 of 2 links failed: <reason>". **Deviation, needs the owner's OK:** the acknowledgement is deleted and replaced by the preview and summary, not edited (see Comments).
- [x] Clean drafts show Publish now / Reject. Drafts with failed links show Retry / Publish anyway / Reject. Publish anyway uses each failed link's clean URL. Retry re-runs conversion for failed links only.
- [x] Posts with no Daraz links become drafts with "ℹ No Daraz links found — publishing earns nothing" and can be published.
- [x] A re-forward of an already published post makes a new draft.
- [x] Tests (seam 1): links in text + behind text + button → all converted at their positions and published; same product forwarded twice → one Daraz call; operator 1 and 2 forwarding the same product get their own affiliate links; Daraz error on one link → Publish anyway publishes the clean URL; Retry after fix → converted; no-Daraz post → note and publishable.
- [ ] Manual demo: a real post with two Daraz links and a photo is forwarded, published to two channels, and both links credit the operator.

## Comments

**2026-11-29: implemented (agent). The manual demo is still open: it needs ticket 02's real link generator request (see ticket 08's comment).**

- **Flow** (`send_preview` job, `app/review.py`):
  1. Send "Converting…".
  2. Process the links (ticket 07).
  3. Convert them (`app/links/conversion.py`).
  4. Send the preview and then the review summary.
  5. Delete "Converting…".
- **Why the acknowledgement is deleted, not edited:** a text message can't be edited into a photo or an album, and the demo post has a photo. So the "Converting…" message makes way for the preview, and the summary still sits under the preview (CONTEXT.md).
- **Conversion:**
  - Links are converted one at a time, in reading order, from their clean URLs.
  - The operator's cache is checked first (`affiliate_link_cache`, one row per operator and product key, lifetime `AFFILIATE_LINK_CACHE_SECONDS`, 7 days by default). A cache hit doesn't call Daraz or even open the credentials.
  - Each result is committed as soon as it comes in, so a re-run of the job carries on where it stopped.
  - `MerchantPacer` spaces each operator's calls to a merchant by a random `MERCHANT_CALL_GAP_MIN/MAX_SECONDS` (1–2 s). It is shared by every job in the process, so the gap holds across drafts too.
- **Failures** (each link records its reason):
  - not connected;
  - credentials that can't be decrypted;
  - Daraz errors (`GenerationFailed`);
  - unexpected errors.
  - A login redirect marks the connection Expired and fails the merchant's remaining links fast with "connection expired". The alert is ticket 10's job.
  - A successful conversion records `last_verified_at`.
- **Rewriting:** `replace_urls` (`app/links/content.py`) works on entity offsets in UTF-16 code units, never by re-parsing the text.
  - A URL shown in the text is replaced, and the entities after it move to match.
  - A link behind text or a button gets the new URL.
  - Converted and cached links get the affiliate link. Failed links get the clean URL, in the preview too. Links that are unresolved (not a product page, or a short link that couldn't be expanded) stay as they were (ticket 07).
- **Storage:** migration 0010 adds `drafts.publishable_content` (what the preview shows and what is published) and `drafts.ack_message_id`.
- **Buttons:**
  - **Retry** sets the failed links back to pending and the draft back to `converting`. The summary is edited to "Converting…", without its buttons. Only those links are converted again. Then the preview is edited in place (caption on an album's first item) and the summary shows the new result.
  - **Retry** on a draft with no failed links answers "Nothing to retry."
  - **Publish anyway** publishes the draft as previewed.
- **Summary lines:**
  - `Daraz ×N ✓`, or `Daraz ×N` with `⚠ F of M links failed: <reason>` (M counts product links). When the failed links have different reasons, each one appears on its own line.
  - `ℹ No Daraz links found — publishing earns nothing`.
- **Tests:** `tests/test_affiliate_conversion.py`.
  - `FakeDaraz` now holds several affiliate accounts (`log_in(cookies, account=…)`, `made_for`, `attempts`, `expire_after`).
  - `FakeTelegram.posts()` leaves out messages the bot deleted.
  - The `@pytest.mark.settings` override moved into `conftest.py`.
  - Ticket 06's and 07's tests were updated: their operator has no Daraz connection, so Daraz links now fail and show clean URLs.
- **Cache and account changes:** saving new cookies, or Disconnect & wipe, clears the operator's cached links for that merchant. New cookies may belong to another affiliate account, so old links must not be reused.
- **Not done / follow-ups:**
  - A post whose only Daraz links are unresolved (not a product page) shows `Daraz ×N` with no "earns nothing" note.
  - Nothing re-checks Telegram's caption (1024) and text (4096) limits after longer affiliate URLs go in.
  - The pacer spaces calls per operator, not across operators.
  - The job worker runs one job at a time, so a post with many new products (1–2 s each) delays other jobs, publishing included, by that long.
