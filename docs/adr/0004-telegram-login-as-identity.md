# Portal login is "Log in with Telegram"; login identities are separate from users

Instead of the brief's email and password login (§8), operators sign in with Telegram's Login Widget, verified with the shared bot's token. Every operator must use Telegram anyway, because the product publishes to their channels, and the same login also links them to the bot, so no `/start <code>` step is needed. Users have their own uuid. A separate login-identities table maps `(provider, provider_user_id)` to a user, so email or Google login can be added later without migrating data.

## Consequences

- There are no passwords, reset emails, or email service. Until sign-up opens, an allowlist of Telegram IDs controls who can log in.
- An email address, when needed for billing or receipts, is collected as a profile field, not as a login.
- Losing a Telegram account means losing portal access. Recovery is handled manually by support.
- The Login Widget is tied to one domain per bot, so there are no per-customer custom domains.
- The portal draws its own "Log in with Telegram" button instead of the widget's iframe, so the button matches the portal's look and themes. It opens the widget's popup through the widget script's `Telegram.Login.auth`, with the bot's numeric ID from `/api/auth/config`, so the signed login data and its verification are unchanged. `Telegram.Login.auth` isn't in Telegram's documentation: if Telegram changes it, fall back to the iframe widget.
