# 10 — Detecting and alerting on Daraz expiry

**What to build:** When the operator's Daraz connection expires, they get one alert in the operator chat telling them to paste new cookies. This happens within 6 hours, or as soon as a conversion runs into it.

**Blocked by:** 09 — Affiliate link conversion.

**Status:** done (live session check waits for ticket 02)

- [x] `POST /tick` requires a shared secret and enqueues the session checks that are due (each active Daraz connection every 6 hours).
- [x] The session check uses the request identified in ticket 02. An expired session sets the connection to Expired, records when it was found expired, and sends one alert.
- [x] Only one alert per expiry. Pasting new cookies resets it.
- [x] A login error during conversion marks the connection Expired, fails that draft's remaining Daraz links fast with reason "connection expired", and sends the same single alert.
- [x] `/health` includes each operator's Daraz connection status.
- [x] cron-job.org job configured to call `/tick` every 6 hours (setup steps noted in this ticket).
- [x] Tests (seam 1): `/tick` without the secret → refused; expired session → one alert across two ticks; new cookies then expiry again → a second alert; expiry during conversion → links fail fast, one alert, Retry after new cookies succeeds.

## Comments

**2026-11-29 (from ticket 09):** conversion already handles a login error. It marks the connection Expired (`connections.record_expired`) and fails the draft's remaining Daraz links fast with reason "connection expired" (`app/links/conversion.py`). The single alert is not sent yet. Retry after new cookies works and is tested in `tests/test_affiliate_conversion.py`.

**2026-11-29 (implemented, branch `ticket/10-daraz-expiry-detection-and-alerts`):**

- `/tick` (`app/tick.py`) queues, through `app/expiry.py`, a `check_connection` job for each active connection with no proof that it works (saved, checked, or a link made) for `CONNECTION_CHECK_DUE_AFTER_SECONDS` (default 5 h 45 min, so a cron that fires a little early doesn't skip a check). It also requeues any alert that was never sent.
- Expiry is one atomic Active → Expired step (`connections.record_expired`). Only the caller that makes it sets `expired_at`, adds a row to `connection_expiries` (how long connections last), and queues the `expiry_alert` job. That job sends the alert unless `alerted_at` is already set, then sets it. Saving new cookies, or the merchant accepting the same cookies again, clears both, so the next expiry alerts again. Accepting them again only counts if the request was made after the expiry was found: a link that a conversion asked for before the expiry, and that came back after it, leaves the connection Expired. The check, a conversion and Test connection all go through this step.
- Conversion now fails fast with "connection expired" for a connection already marked Expired, without asking Daraz, so a second draft doesn't call Daraz either.
- `/health` lists each operator's connection to each enabled merchant: status, last verified, last checked, found expired.
- **Ticket 02 is still open.** The session check calls a placeholder `GET https://adsense.daraz.com.bd/api/user/info` (`_SESSION_CHECK_URL` in `app/links/daraz.py`, mirrored in `tests/fake_daraz.py`). A login redirect or 401/403 means expired; any other error leaves the connection as it was. Replace it with the request ticket 02 identifies.

**2026-11-29 (review fixes, branch `ticket/10-fix-expiry-race`):**

- Fixed a race: a conversion that asked Daraz for a link just before another call found the connection expired used to set the connection back to Active when the link came back. That cancelled the alert and stopped checks for about 6 hours. `record_verified` now takes `asked_at` and leaves the connection Expired if the expiry was found after the request was made.
- An Expired connection keeps the reason it expired. A later error (from Test connection) no longer overwrites `last_error`, which the alert and the portal use to tell the operator to paste fresh cookies.
- If queueing the alert fails, the conversion still finishes; the next `/tick` queues the alert.
- **Decision: alerts are sent at least once.** The alert is sent, then `alerted_at` is recorded. A crash between the two sends a second alert. We accept that rather than risk an expiry that is never alerted. The alert job holds the connection's row lock while it messages Telegram (a few seconds at most), so saving new cookies at that moment waits for it.
- ADR-0002 says `/tick` runs every minute. Sprint 1 runs it every 6 hours, and the ADR now has a note on this.

### Setting up cron-job.org

1. Sign up at https://cron-job.org/ and click **Create cronjob**.
2. URL: `<public address>/tick` (the ngrok URL now; the Render URL after ticket 12). The portal dev server now proxies `/tick` to the backend.
3. Schedule: every 6 hours (custom: minute `0`, hours `0,6,12,18`).
4. Advanced → Request method `POST`; Headers: `X-Tick-Secret: <TICK_SECRET from backend/.env>`. On ngrok, also `ngrok-skip-browser-warning: 1`.
5. Save → **Test run**: expect `200 {"ok":true}`. `401` means the secret doesn't match.

The same steps are in `docs/user-manual.md` (A6).
