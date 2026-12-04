# Affiliate Post Automation

Turns deal posts that the operator finds on Telegram, or that their listener connection picks up, into posts carrying the operator's own affiliate links, reviewed by the operator or published automatically, to the operator's own Telegram channels.

## Language

### Getting posts in

**Operator**:
A person who uses the system with their own affiliate accounts and destination channels: they forward posts, choose listened channels, and review drafts. There is one operator today; later there will be many, each seeing only their own data.
_Avoid_: User, admin, customer, tenant

**Forwarded post**:
A Telegram post forwarded to the bot, by the operator or by their **Listener connection**; the only way content enters the system.
_Avoid_: Ingested message, source post, scraped post

**Album**:
Several photos or videos posted together, which Telegram delivers as one message per item sharing a media group ID. A forwarded album becomes one draft once its parts stop arriving, and is published as one media group.
_Avoid_: Gallery, media group (that is Telegram's name for how it is sent)

**Operator chat**:
The private Telegram chat between the operator and the bot. Posts are forwarded into it, draft previews and review buttons come back in it, and alerts arrive in it.
_Avoid_: Notification chat, DM

**Master channel**:
Any third-party Telegram channel or group the operator finds deals in. The system reads it only when the operator has made it a **Listened channel**.
_Avoid_: Source channel

**Listener connection**:
An operator's own Telegram account, connected in the portal, that the system uses to read **Listened channels** and forward their posts to the bot. It can expire, like a **Merchant connection**.
_Avoid_: User session, Telethon session, userbot

**Listened channel**:
A **Master channel** the operator has switched listening on for. Posts in it with a link of an enabled **Merchant** are forwarded to the bot automatically. It has its own **Approval mode**. The portal marks each chat the **Listener connection** is in as *Owner* (its account created the chat) or *Guest* (any other member, admins included).
_Avoid_: Source, rule, subscription

### Links

**Merchant**:
An e-commerce platform with an affiliate program whose links the system converts: Daraz or Cartup.
_Avoid_: Shop, store, platform

**Merchant adapter**:
The part of the system that knows how to recognize, clean, and convert one merchant's links.

**Product key**:
A merchant-qualified product identifier, e.g. `daraz:123456:789` or `cartup:8841`.

**Affiliate link**:
A merchant link that credits the operator for purchases.

**Clean URL**:
A merchant product URL with every tracking and affiliate parameter removed, so that it credits nobody.

**Other link**:
Any link in a forwarded post that does not belong to a merchant enabled for the operator, such as other shops or Telegram invites.

**Failed link**:
A merchant link the system could not turn into an affiliate link. The operator can retry it, publish with its clean URL, or reject the draft.

**Link generator**:
The tool in a merchant's affiliate dashboard that turns a product URL into an affiliate link (the merchants call it "deep link generation").
_Avoid_: Deep link (also means links that open the merchant's mobile app)

**Merchant connection**:
An operator's logged-in access to one merchant's affiliate dashboard, which the system uses to call the link generator. It can expire.
_Avoid_: Session, cookies, credentials (those are how it is stored, not what it is)

### Review and publishing

**Draft**:
A forwarded post after link conversion and formatting, waiting for the operator's decision or for automatic publishing. It exists only until it is published or rejected.
_Avoid_: Post (ambiguous), pending item

**Clean draft**:
A **Draft** with no **Failed links** whose text fits Telegram's length limit (shorter for a post with media). Only clean drafts auto-publish.

**Approval mode**:
How a **Draft** gets published: *Manual* (the operator presses Publish now or Reject) or *Auto-publish when clean* (a **Clean draft** publishes without waiting; anything else falls back to Manual). Set on each **Listened channel**, and once in **Publishing settings** for posts the operator forwards by hand.
_Avoid_: Approval rule, automation

**Auto-publish limit**:
The operator's cap on drafts auto-published per rolling hour (default 200). Over it, drafts fall back to Manual with a note.
_Avoid_: Quota, rate limit (that is Telegram's)

**Review summary**:
The bot's message under a draft's preview in the operator chat. It carries the review buttons (Publish now, Reject) and is edited to show progress and then the result for each destination channel.
_Avoid_: Status message, control message

**Result line**:
The single message a **Clean draft** that auto-published leaves in the operator chat instead of a preview and **Review summary**: what went out, from which **Listened channel**, to how many destination channels.

**Destination channel**:
A Telegram channel the operator owns, where the bot publishes.
_Avoid_: Target, output channel

**Delivery**:
One attempt to publish one draft to one destination channel. A draft is never delivered twice to the same destination channel.

**Publishing settings**:
The single set of defaults that every draft starts from: destination channels, enabled merchants, link policies, text to strip, footer, the **Approval mode** for posts forwarded by hand, the catch-up window, and the **Auto-publish limit**. Its **Approval mode** covers only posts forwarded by hand: a draft from a **Listened channel** takes that channel's own mode, and a newly listed channel starts at *Manual*, whatever this one is.
_Avoid_: Rule, automation rule, preset

**Re-forward**:
The operator forwarding a post that was already published. It is a deliberate repost and becomes a new draft; it is not treated as a duplicate. The same deal picked up again from another **Listened channel** is not checked for duplicates either (for now).
_Avoid_: Duplicate
