# 08 — Daraz connection in the portal

**What to build:** On the portal's Profile page the operator pastes their Daraz affiliate dashboard cookies, sees the connection status, presses **Test connection** to convert a known product link, and can disconnect and wipe. The cookies are never shown again.

**Blocked by:** 03 — Portal login with Telegram; 02 — Spike: Daraz link generator.

**Status:** ready-for-agent

- [ ] Cookie JSON (Cookie-Editor export format from ticket 02) is validated: malformed or not for the Daraz affiliate domain → clear error.
- [ ] Secrets are encrypted with AES-256-GCM and a master key from an environment variable. They are decrypted only where used and never returned by the API.
- [ ] Merchant connection per operator per merchant: status (Active / Expired / Not connected), last verified, last error.
- [ ] The Daraz adapter's `generate` calls the link generator request captured in 02. Test connection uses it on a known product and shows the affiliate link.
- [ ] Disconnect & wipe deletes the secret and sets Not connected.
- [ ] Tests (seam 1, fake Daraz): save valid cookies → Active; Test → affiliate link shown; Daraz login redirect on Test → Expired; malformed input → refused; API responses never contain the secret; operator 2 cannot read or change operator 1's connection.
