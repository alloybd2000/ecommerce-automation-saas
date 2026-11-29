# 07 — Daraz link detection and cleaning

**What to build:** When the operator forwards a post, the preview summary lists every Daraz link the system found (with product keys) and every other link. Short links are expanded and links back to the master channel are removed. Nothing is converted yet.

**Blocked by:** 01 — Walking skeleton; 02 — Spike: Daraz link generator (for the real URL samples); 12 — Deploy to Render + Supabase.

**Status:** ready-for-agent

- [x] Merchant adapter interface (`matches`, `extract`, `generate`, `check_session`, credential description) with the Daraz adapter's `matches` and `extract` implemented: hosts, `-i<itemId>[-s<skuId>].html` → `daraz:<itemId>[:<skuId>]`, clean URL with all query parameters removed.
- [x] The link pipeline finds links in visible text, text-link entities, and URL buttons, recording each location.
- [x] Short links and unknown hosts are expanded: at most 10 redirects, 10 s timeout, and meta/JS refresh parsed.
- [x] Links that match no enabled merchant are other links and are kept. `t.me` links and `@mentions` pointing back to the forwarded post's master channel are removed.
- [x] Per-link results are stored with the draft. The preview summary shows "Daraz ×N" and "Other links: N".
- [ ] Seam 2 test: the 20 real URLs from ticket 02 give the expected match, product key, and clean URL.
- [x] Seam 1 tests: links behind text and in buttons are detected; a short link is expanded to its product (fake redirects); a master-channel `t.me` link is removed; another shop's link is kept and listed.

## Comments

**2026-11-29 — implemented (agent), except real seam 2 samples.**

- **Seam 2 is still waiting on ticket 02.** Ticket 02 has not collected its 20 real URLs. `backend/tests/test_daraz_links.py` runs the spec's rules over 20 stand-in URLs in Daraz's known shapes, and its docstring says so. Swap in the real samples when ticket 02 records them; until then, that checklist item stays open.
- **Adapter** (`app/links/merchants.py`, `app/links/daraz.py`):
  - `matches`, `extract` (returns a product key and clean URL, or None for Daraz pages that are not products), and an added `is_short_link`. The pipeline needs it to tell `s.`/`c.daraz.com.bd` from product pages.
  - Clean URL: `https://www.daraz.com.bd` + the path; the query and fragment are dropped.
  - `generate`/`check_session` are stubs for tickets 09/10.
  - Only Daraz is enabled until publishing settings (ticket 11).
- **Pipeline** (`app/links/pipeline.py`):
  - Links come from `url`, `text_link` and `mention` entities and from URL buttons, each with its location (UTF-16 offset and length, or button row and column).
  - Any link that is not a merchant page or a Telegram link is expanded (`app/links/expander.py`): at most 10 redirects (meta refresh and `<script>` location redirects count), one 10 s budget for all of them, and fetching stops once a URL names a merchant page.
  - A Daraz link that cannot be expanded is listed under Daraz with the reason. Any other link is kept, with the reason recorded.
  - Expansion refuses non-http(s) links and private addresses written as IPs. A public hostname that resolves to a private address is not caught.
- **Master channel:** taken from `forward_origin` (channel, or a group's `sender_chat`).
  - Removed: `t.me`/`telegram.me` links to it (`/<name>`, `/s/<name>`, `/c/<id>`), `tg://resolve`, and `@mentions`, case-insensitively.
  - A URL or mention in the text is deleted along with the spacing it leaves, or its whole line when nothing else is on it. A link behind text keeps its text but loses the link. A button is dropped.
  - This is always on until ticket 11's setting.
- **Storage:** `drafts.processed_content` (the post as it will be published, which both the preview and publishing use) and `link_results` (one row per link). Like `deliveries`, `link_results` hangs off the draft without its own `user_id`.
- **Summary:**
  - "Daraz ×N" counts every Daraz link. Product links show their key; the rest show their URL and the reason.
  - Then "Other links: N" with the URLs, and "Removed N links to the master channel." when any were removed.
  - Lists are capped at 10, and link previews are off on the summary.
- Not yet verified against the real bot.
