# C4: system context

Who uses the affiliate post automation system and which outside systems it depends on. Operators forward or listen to posts with merchant links; the system converts those links into the operator's own affiliate links and publishes the posts to the operator's Telegram channels.

```mermaid
C4Context
    title System context: Affiliate Post Automation

    Person(operator, "Operator", "Runs Telegram deal channels and earns affiliate commission")
    Person(owner, "System owner", "Decides who is allowed in")

    System(system, "Affiliate Post Automation", "Turns forwarded and listened posts into posts with the operator's affiliate links, and publishes them")

    System_Ext(telegram, "Telegram", "Bot API, user accounts (MTProto) and the Login Widget")
    System_Ext(daraz, "Daraz affiliate dashboard", "Makes affiliate links for a logged-in affiliate")
    System_Ext(web, "Link targets", "Shorteners and other sites that links in posts lead to")
    System_Ext(cron, "External cron", "Calls the system on a schedule")

    Rel(operator, system, "Sets up channels and connections in the portal", "HTTPS")
    Rel(operator, telegram, "Forwards posts to the bot, reviews drafts, logs in")
    Rel(owner, telegram, "Approves or declines access requests")
    Rel(telegram, system, "Delivers bot updates", "HTTPS webhook")
    Rel(system, telegram, "Posts drafts for review, publishes posts, reads listened channels", "HTTPS, MTProto")
    Rel(system, daraz, "Generates affiliate links and checks sessions as the operator", "HTTPS")
    Rel(system, web, "Follows redirects to see where a link leads", "HTTPS")
    Rel(cron, system, "Triggers timed work", "HTTPS POST /tick")

    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")
```

## Notes

- Source: `backend/app/main.py`, `backend/app/config.py`, `backend/app/links/daraz.py`, `backend/app/links/expander.py`, `backend/app/tick.py`, `docs/deployment-render.md`.
- Telegram is drawn as one system. The code reaches it three ways: the Bot API over HTTPS (`app/telegram/client.py`), operators' own accounts over MTProto with Telethon (`app/listener/`), and the Login Widget in the browser, whose signed data the backend verifies without calling Telegram. The container diagram splits these.
- The operator's main working surface is Telegram, not the portal: posts are forwarded to the bot, and drafts are reviewed with buttons in their private master channel. The portal is for setup.
- The system owner is one fixed Telegram account (`OWNER_TELEGRAM_ID`). They also run the operational CLI (`python -m app.cli`), which is not drawn.
- Daraz is the only merchant adapter in the code. There is no email, payment or object-storage integration.
- The cron is cron-job.org in the Render deployment and a small curl container in `backend/compose.prod.yml`.
