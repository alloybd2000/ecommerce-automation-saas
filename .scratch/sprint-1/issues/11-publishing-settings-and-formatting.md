# 11 — Publishing settings and formatting

**What to build:** On the portal, the operator sets their default destination channels, a footer, and text patterns to strip. Every draft starts from these settings, and a draft whose caption ends up too long cannot be published until it is fixed at the source.

**Blocked by:** 05 — Publish now / Reject.

**Status:** ready-for-agent

- [ ] One publishing settings record per operator: default destination channels, enabled merchants (Daraz only for now), strip patterns, and footer (Telegram formatting).
- [ ] Portal settings page to read and update them.
- [ ] Publishing goes to the default destination channels instead of every registered channel.
- [ ] The formatter works on Telegram entities: removes text matching strip patterns, appends the footer, and keeps all other formatting and links intact.
- [ ] Caption length is validated after formatting (1024 with media, 4096 without). If it is too long, a warning is shown and Publish is hidden; Reject still works.
- [ ] Tests (seam 1): footer appended with formatting; strip pattern removes a signature line without breaking surrounding entities; only default channels receive the post; long caption → warning and no Publish button.
