# 07 — Daraz link detection and cleaning

**What to build:** When the operator forwards a post, the preview summary lists every Daraz link the system found (with product keys) and every other link. Short links are expanded and links back to the master channel are removed. Nothing is converted yet.

**Blocked by:** 01 — Walking skeleton; 02 — Spike: Daraz link generator (for the real URL samples); 12 — Deploy to Render + Supabase.

**Status:** ready-for-agent

- [ ] Merchant adapter interface (`matches`, `extract`, `generate`, `check_session`, credential description) with the Daraz adapter's `matches` and `extract` implemented: hosts, `-i<itemId>[-s<skuId>].html` → `daraz:<itemId>[:<skuId>]`, clean URL with all query parameters removed.
- [ ] The link pipeline finds links in visible text, text-link entities, and URL buttons, recording each location.
- [ ] Short links and unknown hosts are expanded: at most 10 redirects, 10 s timeout, and meta/JS refresh parsed.
- [ ] Links that match no enabled merchant are other links and are kept. `t.me` links and `@mentions` pointing back to the forwarded post's master channel are removed.
- [ ] Per-link results are stored with the draft. The preview summary shows "Daraz ×N" and "Other links: N".
- [ ] Seam 2 test: the 20 real URLs from ticket 02 give the expected match, product key, and clean URL.
- [ ] Seam 1 tests: links behind text and in buttons are detected; a short link is expanded to its product (fake redirects); a master-channel `t.me` link is removed; another shop's link is kept and listed.
