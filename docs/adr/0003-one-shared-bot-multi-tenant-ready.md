# One shared bot for all operators; data scoped per operator from day one

The product is meant to become a SaaS, but the first sprint is built for a single operator. Every operator-owned table carries `user_id` from the start. All operators use **one bot owned by the system**, not one bot token per operator. An operator links their Telegram account with a one-time `/start <code>` from the portal, and the bot routes every forward and button press by the sender's Telegram user ID. We chose the shared bot to keep sign-up short (no BotFather step). Changing to per-operator bots later would mean every customer re-adding a new bot as admin in their destination channels.

## Consequences

- The brief's "bot token" field in Profile (§3.3) is removed. The bot token is server configuration.
- Each operator brings their own merchant credentials and their own destination channels, and adds the shared bot as an admin in each.
- The shared bot is an admin in many operators' channels, so registering a destination channel must check that the *operator* is an admin of it with post rights (`getChatMember`), not only that the bot is. Otherwise one operator could publish into another's channel. Every review button press must also check that the draft belongs to the presser.
- Affiliate-link caching is per operator, because the same product gives a different affiliate link per operator.
- Telegram's global per-bot send limit (about 30 messages/s) is shared across all operators. Publishing needs a global rate limiter as well as the per-channel one.
- Billing, quotas, and KMS-backed secrets (brief §8) stay deferred until a second operator is onboarded.
