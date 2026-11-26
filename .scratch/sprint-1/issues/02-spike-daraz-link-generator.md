# 02 — Spike: Daraz link generator

**What to build:** The facts needed to convert Daraz links automatically, gathered with the operator's own Daraz affiliate account and written up for tickets 07 and 08.

**Blocked by:** None — can start immediately.

**Status:** ready-for-human

- [ ] Check whether Daraz offers an official affiliate or link-generation API (docs, affiliate support). If yes, record an ADR and adjust 08/09.
- [ ] Capture the request the `adsense.daraz.com.bd` link generator makes: method, URL, headers, body, the cookies that matter, and response shape. Remove secrets before writing it down.
- [ ] Identify one cheap logged-in request usable as a session check, and what it returns when the session has expired (redirect, 401/403, body).
- [ ] Record the cookie export format from Cookie-Editor that the portal will accept.
- [ ] Collect 20 real Daraz URLs from master channels: short (`s.`/`c.daraz.com.bd`), long, with tracking, with someone else's affiliate code, with and without SKU, plus a few non-product pages (campaign, store). For each, record the expected product key and clean URL.
- [ ] Write-up saved next to this ticket under `## Answer`.
