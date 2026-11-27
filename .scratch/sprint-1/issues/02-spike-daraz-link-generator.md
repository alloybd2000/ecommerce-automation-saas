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

## Comments

**2026-11-27 — partial progress (agent), paused until the operator can log in to the Daraz affiliate dashboard.**

*Official API (item 1), web research only, not yet conclusive.* No public Daraz affiliate or link-generation API was found. Every source describes generating links in the dashboard ("Generate Link": paste a product URL), not through an API. Lazada (Daraz's parent) has an Open Platform, but it is seller-oriented, and no affiliate link endpoint could be confirmed. No source covers Bangladesh specifically. Sources: [DCMNetwork](https://www.dcmnetwork.com/affiliate-marketing/daraz-affiliate-program/), [Daraz Nepal blog](https://blog.daraz.com.np/2021/03/15/daraz-launches-affiliate-marketing-program/), [TechSanchar guide](https://techsanchar.com/sign-up-for-daraz-affiliate-marketing-program/), [Profit (Pakistan)](https://profit.pakistantoday.com.pk/2023/08/27/creating-a-creators-ecosystem-can-daraz-make-its-affiliate-program-work), [Involve Asia on Lazada links](https://helpcentre.involve.asia/portal/en/kb/articles/lazada-product-link-generation), [Lazada Open Platform SDK](https://unpkg.com/shipxanh-oalazada@1.0.5/README.md).
To close item 1: the operator asks Daraz affiliate support (from the dashboard) "Do you offer an API for generating affiliate links?" and records the written answer here. That answer also serves the spec's compliance note.

*Plan for items 2–4 (proposed: DevTools HAR; alternative: the agent drives the operator's logged-in Chrome tab via Claude in Chrome. Not chosen yet. Either way the operator logs in; credentials are never shared).*
1. Before capturing, add `.scratch/sprint-1/daraz.har` to `.gitignore`.
2. The operator logs in to `adsense.daraz.com.bd`, opens DevTools → Network (Preserve log on), generates one affiliate link, then saves the traffic as a HAR to `.scratch/sprint-1/daraz.har`.
3. The agent reads the HAR and writes up the link-generator request and a session-check request in redacted form: cookie *names* only, no values.
4. The operator deletes the HAR. Cookie-Editor's export format (item 4) is recorded the same way: structure only, no values.

*Item 5:* the operator collects about 20 Daraz URLs from master channels (short `s.`/`c.daraz.com.bd`, long, with tracking or someone else's affiliate code, with and without SKU, plus campaign/store pages). These can be pasted in chat; URLs are not secret.
