# 09 — Affiliate link conversion

**What to build:** Every Daraz link in a forwarded post becomes the operator's own affiliate link, at exactly the same place, before the preview arrives. If some links fail, the operator can retry or publish anyway with clean URLs. This is sprint 1's "done when" demo.

**Blocked by:** 05 — Publish now / Reject; 07 — Daraz link detection and cleaning; 08 — Daraz connection in the portal.

**Status:** ready-for-agent

- [ ] Each Daraz link is converted through the operator's Daraz connection, using the clean URL (another affiliate's code is never passed on).
- [ ] Per-operator cache of affiliate links by product key, kept 7 days. A cache hit makes no Daraz call.
- [ ] Calls to Daraz are spaced by a random 1–2 s.
- [ ] Converted links are rewritten at their exact location (visible text, text-link entity, button) without re-parsing the text.
- [ ] The bot acknowledges the forward ("Converting…") and then edits it into the preview with a summary such as "Daraz ×2 ✓" or "⚠ 1 of 2 links failed: <reason>".
- [ ] Clean drafts show Publish now / Reject. Drafts with failed links show Retry / Publish anyway / Reject. Publish anyway uses each failed link's clean URL. Retry re-runs conversion for failed links only.
- [ ] Posts with no Daraz links become drafts with "ℹ No Daraz links found — publishing earns nothing" and can be published.
- [ ] A re-forward of an already published post makes a new draft.
- [ ] Tests (seam 1): links in text + behind text + button → all converted at their positions and published; same product forwarded twice → one Daraz call; operator 1 and 2 forwarding the same product get their own affiliate links; Daraz error on one link → Publish anyway publishes the clean URL; Retry after fix → converted; no-Daraz post → note and publishable.
- [ ] Manual demo: a real post with two Daraz links and a photo is forwarded, published to two channels, and both links credit the operator.
