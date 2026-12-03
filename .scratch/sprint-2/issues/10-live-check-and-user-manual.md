# 10 — Live check and user manual

**What to build:** The whole of sprint 2 is checked against real Telegram and Daraz on the paid Render service, and `docs/user-manual.md` explains listening and auto-publish.

**Blocked by:** 01, 05, 06, 07, 09.

**Status:** ready-for-human

- [ ] `docs/user-manual.md`: connecting a listener account (and why a spare account is better), choosing listened channels, approval modes, the auto-publish limit, the catch-up window, what the result line and the skip lines mean.
- [ ] Live, on Render: connect a Telegram account; switch on two master channels (one Manual, one Auto) and leave a third off.
- [ ] A real Daraz deal in the Manual channel → a review draft naming the channel, and the listener's forward gone from the chat. In the Auto channel → a result line, and the post in every destination channel with affiliate links. In the third channel → nothing.
- [ ] Redeploy while a deal is posted → it is picked up after the restart.
- [ ] Log the listener account out from Telegram's Devices list → one alert; Reconnect in the portal → listening resumes.
- [ ] Notes on anything that behaved differently from the fake (Telethon events, album forwards, FloodWait) are added under Comments.
