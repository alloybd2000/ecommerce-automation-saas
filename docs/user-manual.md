# User manual: onboarding the Telegram bot

This manual covers what works so far in sprint 1. It has two parts:

- **Part A, for the system owner:** create the bot and connect it to the system.
- **Part B, for the operator:** log in to the portal and forward posts to the bot.

When one person does both, follow Part A and then Part B.

## What works today

| You can… | Status |
| --- | --- |
| Log in to the portal with your Telegram account, see your name, and log out | Works |
| Forward a post to the bot and get a **draft preview** back in the operator chat (text, formatting, links and a photo, video, animation, document or audio) | Works |
| Rely on the bot ignoring strangers: anyone who isn't an allowlisted operator gets no reply | Works |
| Convert Daraz links into your affiliate links | Works in tests; live conversion waits for ticket 02 to capture Daraz's real link generator request |
| Publish a draft to your destination channels with Publish / Reject buttons | Works |
| Get one alert in the operator chat when your Daraz connection expires | Works in tests; the live 6-hourly check waits for ticket 02 to capture a real Daraz request for it |
| Forward albums (several photos in one post) and posts with buttons | Works |

A preview shows the post exactly as it will be published, with your affiliate links in it.

---

## Part A: system owner setup

You need Docker Desktop, a Telegram account, and a free [ngrok](https://ngrok.com/)
account. Run every command below from the `backend/` folder of the repository.

### A1. Create the bot

1. In Telegram, open a chat with **@BotFather** and send `/newbot`.
2. Choose a display name, such as "Deals Helper", and a username ending in `bot`, such
   as `my_deals_bot`.
3. BotFather replies with a **bot token**, which looks like `7712345678:AAH…`.

The token gives full control of the bot. Keep it only in `backend/.env`. Never paste it
into chats, tickets or commits. The system never writes it to its logs.

### A2. Fill in the settings

Copy `backend/.env.example` to `backend/.env` and set:

| Setting | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | The token from A1 |
| `TELEGRAM_BOT_USERNAME` | The bot's username, without the `@` (e.g. `my_deals_bot`) |
| `TELEGRAM_WEBHOOK_SECRET` | Any long random string: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `NGROK_AUTHTOKEN` | From the ngrok dashboard → **Your Authtoken** |
| `TICK_SECRET` | Any long random string, made the same way as the webhook secret. The 6-hourly check (A6) sends it. |
| `CREDENTIALS_MASTER_KEY` | Encrypts operators' Daraz cookies: `python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"`. Changing it later means operators paste their cookies again. |

### A3. Start the system

```sh
docker compose --profile tunnel up -d
docker compose logs telegram-webhook | tail -1
```

The second command should print `Webhook set to https://<something>.ngrok-free.dev/telegram/webhook`.
That `https://…` address is the system's **public address**; the steps below call it
`<public address>`. You can also see it at <http://localhost:4040>.

### A4. Register the login domain

The portal's "Log in with Telegram" button only works on a domain registered for the bot.
Anywhere else, Telegram's login popup says "Bot domain invalid".

1. In **@BotFather**, send `/setdomain` and choose your bot.
2. Send the public address's host, without `https://`, e.g. `something.ngrok-free.dev`.

A bot has one login domain at a time. When the system moves to its real hosting
(ticket 12), you'll repeat this with the new domain.

### A5. Allow an operator

Only allowlisted Telegram accounts can log in or use the bot. A new operator asks for
access on the portal's login page: they get their numeric Telegram ID from
**@userinfobot**, paste it under **New here? Request access**, and the bot sends you a
message with the ID and **Approve** / **Decline** buttons. Only your account can press
them. For that, set `OWNER_TELEGRAM_ID` in
`backend/.env` to your own Telegram ID (and have started a chat with the bot). Without it,
`docker compose exec backend python -m app.cli access-requests` lists the requests.

The ID is typed by whoever filled in the form, not proven, so approve only IDs you can
match to the person. Then run:

```sh
docker compose exec backend python -m app.cli allowlist --telegram-id <their ID>
```

Allowlisting doesn't create the operator account yet: their first portal login does
(Part B). Until then, the bot ignores them too.

### A6. Schedule the 6-hourly Daraz check

Every 6 hours the system checks each operator's Daraz connection, so an expired one is
noticed before a forward needs it. A free [cron-job.org](https://cron-job.org/) job
starts the check by calling the system's `/tick` address.

1. Sign up at cron-job.org and click **Create cronjob**.
2. **URL:** `<public address>/tick`.
3. **Execution schedule:** every 6 hours (for example, custom: minute `0`, hours
   `0,6,12,18`).
4. Under **Advanced**:
   - **Request method:** `POST`.
   - **Headers:** add `X-Tick-Secret` with the `TICK_SECRET` value from `backend/.env`.
     While the system runs on ngrok, also add `ngrok-skip-browser-warning` with the
     value `1`.
5. Save, then click **Test run**. The response should be `200` with `{"ok":true}`. A
   `401` means the header doesn't match `TICK_SECRET`.

Treat the job like the settings file: the header holds a secret.

---

## Part B: operator guide

### B1. Log in to the portal

1. Open `<public address>` in your browser. ngrok's free plan first shows a "You are
   about to visit…" page; click **Visit Site**.
2. Click **Log in with Telegram** and confirm in the Telegram popup or app. Allow the bot
   to message you when asked: it sends your previews and alerts that way.
3. The portal shows **Logged in as \<your name\>**.

Your session lasts 30 days, and closing the browser doesn't end it. Click **Log out**
to end it, for example on a shared computer.

The switch at the top (sun, screen, moon) picks a light, system or dark theme. **System**
follows your device's setting, and the browser remembers your choice.

Your first login also **links you to the bot**. Until you've logged in once, the bot
ignores your messages.

### B2. Forward a post to the bot

1. In Telegram, open the bot and press **Start**. The bot doesn't reply to `/start`; it
   only reacts to forwarded posts.
2. In a channel or group (a **master channel**), long-press a post → **Forward** → choose
   the bot.
3. The bot answers **Converting…** at once. Within a few seconds that message makes way
   for the **draft preview**: the same text, formatting and media, with every Daraz link
   (shown in the text, behind text, or in a button) replaced by your affiliate link, at the
   same place, exactly as it would be published. Under it comes the **review summary**
   (B4).

What the bot does with other messages:

| You send | The bot |
| --- | --- |
| A forwarded text post, or one with a photo, video, animation, document or audio | Sends the draft preview back |
| A typed message or a command (not a forward) | Ignores it |
| A forwarded sticker, voice note, video note or poll | Ignores it (not supported yet) |
| A forward from a channel with "Restrict saving content" on | Telegram doesn't allow forwarding it |

Forwarding the same post again on purpose (a **re-forward**) creates a new draft.

### B3. Connect Daraz

The system makes affiliate links through your Daraz affiliate dashboard, logged in as
you. To give it that access:

1. Install the **Cookie-Editor** browser extension.
2. Log in to `adsense.daraz.com.bd`. With that tab open, click Cookie-Editor →
   **Export** → **JSON** (this copies the cookies).
3. In the portal, under **Daraz connection**, paste them and click **Save cookies**. The
   status becomes **Active**.
4. Click **Test connection**: the portal shows an affiliate link Daraz made for a test
   product.

The cookies are stored encrypted and are never shown again, not even to you.
**Disconnect & wipe** deletes them: the portal asks once more, and you click
**Disconnect & wipe** again to confirm.

When Daraz logs you out, the status turns **Expired** and the bot sends you **one alert**
in the operator chat: "⚠ Your Daraz connection has expired…". The system finds this out
through its 6-hourly check, or as soon as a forward or **Test connection** runs into it.
Until you paste fresh cookies, Daraz links fail with "connection expired" without asking
Daraz, and no further alerts come. Log in to `adsense.daraz.com.bd` again and paste fresh
cookies (steps 2–3): the status becomes **Active**, and a later expiry alerts you again.
The portal shows when the connection was last checked and when it was found expired.

Treat the exported cookies like your password: they let anyone holding them act as you in
the dashboard. Paste them only into the portal.

### B4. Review a draft

The review summary lists the post's Daraz links and says how converting them went:

| The summary says | Buttons | What happens |
| --- | --- | --- |
| `Daraz ×2 ✓` | **Publish now**, **Reject** | Every Daraz link is your affiliate link. |
| `⚠ 1 of 2 links failed: <reason>` | **Retry**, **Publish anyway**, **Reject** | Failed links show their clean URL (tracking and other affiliates' codes removed), which earns nothing. **Retry** converts only the failed links again, after you've fixed the cause (for example pasted fresh cookies, B3); the preview and summary update in place. **Publish anyway** publishes them with the clean URL. |
| `ℹ No Daraz links found — publishing earns nothing` | **Publish now**, **Reject** | The post is published as it is. |

Each product's affiliate link is kept for 7 days and reused, so forwarding the same
product again doesn't ask Daraz again. Calls to Daraz are spaced 1–2 seconds apart, so a
post with many new products takes a few seconds longer.

### B5. If the bot doesn't reply

| Symptom | Likely cause and fix |
| --- | --- |
| No preview at all | You haven't logged in to the portal yet (B1), or you aren't allowlisted (A5). |
| No preview, and you're logged in | The system may be stopped, or its public address may have changed. The system owner runs A3 again and checks `docker compose logs backend`. |
| The first preview after a while is slow | The system was waking up. Telegram keeps retrying, so the forward isn't lost. |
| The portal says "This Telegram account isn't allowed to use the portal yet" | Request access on the login page, then log in again once the system owner approves it (A5). |
| The Telegram login popup says "Bot domain invalid" | The login domain isn't registered, or doesn't match the address you opened. The system owner does A4. |
| The portal says "The Telegram login couldn't be verified" | Try again. Each login can only be used once and must be completed within an hour. |
| Every Daraz link fails with "connection expired" | Your Daraz connection expired. Paste fresh cookies (B3), then press **Retry**. |

---

## Looking after the bot (system owner)

**Removing an operator:**

```sh
docker compose exec backend python -m app.cli allowlist --telegram-id <their ID> --remove
```

Their portal sessions stop working immediately and the bot ignores them. Their data is
kept, so allowlisting them again restores access.

**If the bot token may have leaked**, for example if it appeared in a chat, a screenshot
or a log:

1. In **@BotFather**: `/revoke` → choose the bot. The old token stops working immediately.
2. Put the new token in `backend/.env` as `TELEGRAM_BOT_TOKEN`.
3. Run `docker compose --profile tunnel up -d`. This restarts the system with the new token
   and registers the webhook again.

**After changing `backend/.env`**, always run `docker compose --profile tunnel up -d`.
`docker compose restart` keeps the old settings.

**If the public address changes** (it stays the same on most ngrok accounts): run A3
again to register the webhook, then A4 with the new domain, and change the cron-job.org
job's URL (A6).

**Checking on the system:** open `<public address>/health`. It shows whether the database
is reachable and each operator's Daraz connection status (`active`, `expired` or
`not_connected`), with when it was last checked and found expired.

**Stopping the system:** `docker compose --profile tunnel down`. The database is kept.
Adding `-v` wipes it, after which every operator must be allowlisted again (A5) and log
in once (B1).

For developer details (tests, logs, architecture), see [`backend/README.md`](../backend/README.md).
