# 08 — Daraz connection in the portal

**What to build:** On the portal's Profile page the operator pastes their Daraz affiliate dashboard cookies, sees the connection status, presses **Test connection** to convert a known product link, and can disconnect and wipe. The cookies are never shown again.

**Blocked by:** 03 — Portal login with Telegram; 02 — Spike: Daraz link generator.

**Status:** ready-for-agent

- [x] Cookie JSON (Cookie-Editor export format from ticket 02) is validated: malformed or not for the Daraz affiliate domain → clear error.
- [x] Secrets are encrypted with AES-256-GCM and a master key from an environment variable. They are decrypted only where used and never returned by the API.
- [x] Merchant connection per operator per merchant: status (Active / Expired / Not connected), last verified, last error.
- [ ] The Daraz adapter's `generate` calls the link generator request captured in 02. Test connection uses it on a known product and shows the affiliate link.
- [x] Disconnect & wipe deletes the secret and sets Not connected.
- [x] Tests (seam 1, fake Daraz): save valid cookies → Active; Test → affiliate link shown; Daraz login redirect on Test → Expired; malformed input → refused; API responses never contain the secret; operator 2 cannot read or change operator 1's connection.

## Comments

**2026-11-29: implemented (agent). The real link generator request is still waiting on ticket 02.**

- **Waiting on ticket 02 (one item still open).** `generate` sends a PLACEHOLDER request: a JSON POST of the clean URL to `adsense.daraz.com.bd/api/link/generate`, with the answer read from `data.link`. It lives in `backend/app/links/daraz.py` (`_GENERATOR_URL`, `generate`, `_affiliate_link_from`), and `tests/fake_daraz.py` mirrors it. When ticket 02 captures the real request, update both. The Test connection product (`_TEST_PRODUCT`) is a placeholder too. A live Test fails until then.
- **Cookie input** (`app/links/cookies.py`): Cookie-Editor's Export → JSON (a list of `{name, value, domain, hostOnly, expirationDate, …}`).
  - Only cookies a browser would send to `adsense.daraz.com.bd`, set for `daraz.com.bd` or a subdomain of it, are kept. Expired cookies are dropped.
  - Refused with a reason: empty, not JSON, not a list, no cookies, entries without name/value/domain, bad characters, nothing for the dashboard, all expired, over 64 KB or 300 cookies.
- **Vault** (`app/vault.py`):
  - AES-256-GCM with `CREDENTIALS_MASTER_KEY` (32 bytes, base64). A random nonce, a version byte, and associated data that binds each secret to its operator and merchant.
  - A malformed key stops the service at start. With no key set, saving answers 503.
  - Secrets saved under another key ask to be pasted again (409).
  - The key goes into `.env` locally and into the Render dashboard (`render.yaml` lists it, `sync: false`).
- **Storage:** `merchant_connections` (migration 0009), one row per operator and merchant, holding `active`/`expired`, `connected_at`, `last_verified_at` and `last_error`.
  - No row means Not connected. Disconnect deletes the row, so nothing is left behind.
  - The spec's `error` state and expired-at history are not stored; ticket 10 can add them.
- **API:** `GET` / `PUT` / `DELETE /api/connections/{merchant}` and `POST /api/connections/{merchant}/test`.
  - Every call is scoped to the session's operator. Changes need the CSRF token.
  - Test always answers 200 with `{connection, affiliate_url, error}`. A login redirect or 401/403 sets Expired. Any other Daraz error keeps the status and records `last_error`.
  - The pasted body is parsed by hand, because FastAPI's own validation errors would echo the cookies back.
  - Decryption happens in the Test request, the only place the secret is used for now. Ticket 09 decrypts inside the conversion job.
- **Merchant calls** go through their own HTTP client that never keeps cookies, so one operator's session can't leak into another's calls.
- **Portal:** a "Daraz connection" section on the logged-in page (the portal has no separate Profile page yet). It has the status badge, a paste box, Save/Replace, Test connection (which shows the affiliate link or the error) and Disconnect & wipe. The user manual gained B3 "Connect Daraz".
- **Docker:** `cryptography` is a new dependency, so run `docker compose build backend`.
