# 06 — Find what Daraz's link generator allows

**What to build:** Nothing shipped: answers, from the real affiliate dashboard, that ticket 07 needs. Today one operator's calls to Daraz are spaced 1 to 2 seconds apart (`merchant_call_gap_min_seconds`, `merchant_call_gap_max_seconds`), about 40 new links a minute. The gap is our own caution: the generator is the dashboard's internal endpoint and publishes no limit. Use a test affiliate account, not a client's.

**Blocked by:** nothing.

**Status:** ready-for-human

- [ ] Bulk conversion: does the dashboard at `adsense.daraz.com.bd` have a page that converts many links in one request? If so, capture the request and answer, as was done for `link-convert-v2.json` (see the comment above `_GENERATOR_URL` in `backend/app/links/daraz.py`), and note the most links one request takes.
- [ ] An official route: does the Daraz Bangladesh affiliate programme offer an API or an app key for link generation? Ask the affiliate manager if the dashboard does not say. Record the answer and its limits.
- [ ] What a refusal looks like: convert 100 distinct products at a 0.5 s gap, then at 0.2 s, then with none. Record the first sign of throttling exactly: status code, body, a `Retry-After` header, a captcha page, or a logged-out session.
- [ ] After each run: is the session still logged in, and does the dashboard show any warning on the account?
- [ ] Do links made quickly still track? Click one and check it appears in the dashboard's report.
- [ ] Write the answers here and say which gap looks safe, with the evidence.

## Comments
