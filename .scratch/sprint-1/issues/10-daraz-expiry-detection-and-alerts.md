# 10 — Detecting and alerting on Daraz expiry

**What to build:** When the operator's Daraz connection expires, they get one alert in the operator chat telling them to paste new cookies. This happens within 6 hours, or as soon as a conversion runs into it.

**Blocked by:** 09 — Affiliate link conversion.

**Status:** ready-for-agent

- [ ] `POST /tick` requires a shared secret and enqueues the session checks that are due (each active Daraz connection every 6 hours).
- [ ] The session check uses the request identified in ticket 02. An expired session sets the connection to Expired, records when it was found expired, and sends one alert.
- [ ] Only one alert per expiry. Pasting new cookies resets it.
- [ ] A login error during conversion marks the connection Expired, fails that draft's remaining Daraz links fast with reason "connection expired", and sends the same single alert.
- [ ] `/health` includes each operator's Daraz connection status.
- [ ] cron-job.org job configured to call `/tick` every 6 hours (setup steps noted in this ticket).
- [ ] Tests (seam 1): `/tick` without the secret → refused; expired session → one alert across two ticks; new cookies then expiry again → a second alert; expiry during conversion → links fail fast, one alert, Retry after new cookies succeeds.

## Comments

**2026-11-29 (from ticket 09):** conversion already handles a login error. It marks the connection Expired (`connections.record_expired`) and fails the draft's remaining Daraz links fast with reason "connection expired" (`app/links/conversion.py`). The single alert is not sent yet. Retry after new cookies works and is tested in `tests/test_affiliate_conversion.py`.
