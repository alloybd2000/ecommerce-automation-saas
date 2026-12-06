"""Held drafts: the master channel is required, so a draft that can't be posted there
(none set, or the bot can't post in it) is kept, the operator is alerted once, and when
the master channel works again recent drafts are posted and old ones dropped (master
channel ticket 05)."""

import pytest
from fastapi import FastAPI
from sqlalchemy import text

from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    TICK_SECRET,
    LogIn,
    Portal,
    RunJobs,
    Webhook,
    give_master_channel,
    master_channel_of,
)
from tests.fake_telegram import FakeTelegram
from tests.review_helpers import (
    CHANNELS,
    MASTER_CHANNEL,
    buttons,
    channel_posts,
    messages_in,
    operator_with_channels,
    press,
    with_master_channel,
)
from tests.test_auto_publish import DESTINATIONS, published_to
from tests.test_auto_publish_limit import auto_operator
from tests.updates import forwarded_post

NOT_A_MEMBER = "Forbidden: bot is not a member of the channel chat"


def alerts(fake: FakeTelegram, operator: int = OPERATOR_TELEGRAM_ID) -> list[str]:
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == operator and "Drafts are waiting" in p["text"]
    ]


def notes(fake: FakeTelegram, operator: int = OPERATOR_TELEGRAM_ID) -> list[str]:
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == operator and "skipped" in p["text"]
    ]


def posted_in(fake: FakeTelegram, chat_id: int) -> list[str]:
    """The texts of the drafts posted in a master channel, in order."""
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == chat_id and p["text"].startswith("Deal")
    ]


async def held(portal: Portal) -> int:
    response = await portal.http.get("/api/master-channel")
    response.raise_for_status()
    count: int = response.json()["held_drafts"]
    return count


async def forward(send_update: Webhook, run_jobs: RunJobs, *texts: str) -> None:
    for words in texts:
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=words))
    await run_jobs()


async def age_held_drafts(app: FastAPI, words: str, minutes: int) -> None:
    """Make a held draft as old as if it had been forwarded `minutes` ago (the catch-up
    window is at least a minute: too long for a test to wait)."""
    async with app.state.sessionmaker() as db:
        await db.execute(
            text(
                "UPDATE drafts SET created_at = now() - make_interval(mins => :minutes) "
                "WHERE status = 'held' AND forwarded_content->>'text' = :words"
            ),
            {"minutes": minutes, "words": words},
        )
        await db.commit()


async def refuse_the_post_after_its_acknowledgement(fake: FakeTelegram) -> None:
    """The master channel takes "Converting…", then refuses the post: the bot was removed
    in between."""

    async def after_the_acknowledgement() -> None:
        async def at_the_post() -> None:
            fake.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)

        fake.while_next("sendMessage", at_the_post)

    fake.while_next("sendMessage", after_the_acknowledgement)


@pytest.mark.without_master_channel
async def test_without_a_master_channel_drafts_are_held_with_one_alert(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)

    await forward(send_update, run_jobs, "Deal 1", "Deal 2", "Deal 3")

    [alert] = alerts(fake_telegram)
    assert "you have no master channel" in alert
    assert "portal" in alert
    # Nothing of the drafts is shown anywhere: the alert is all the bot sent.
    assert [r.method for r in messages_in(fake_telegram, OPERATOR_TELEGRAM_ID)] == ["sendMessage"]
    assert fake_telegram.review_summaries() == []
    assert channel_posts(fake_telegram, "sendMessage") == []
    assert await held(portal) == 3


@pytest.mark.without_master_channel
async def test_setting_the_master_channel_posts_the_held_drafts_there_in_order(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    await forward(send_update, run_jobs, "Deal 1", "Deal 2", "Deal 3")

    await with_master_channel(portal, fake_telegram)
    await run_jobs()

    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1", "Deal 2", "Deal 3"]
    summaries = fake_telegram.review_summaries()
    assert [s.payload["chat_id"] for s in summaries] == [MASTER_CHANNEL] * 3
    assert buttons(summaries[0]) == ["Publish now", "Reject"]
    assert await held(portal) == 0
    assert len(alerts(fake_telegram)) == 1
    assert notes(fake_telegram) == []


@pytest.mark.without_master_channel
async def test_held_drafts_older_than_the_catch_up_window_are_dropped_with_one_note(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    await forward(send_update, run_jobs, "Deal old 1", "Deal old 2", "Deal fresh")
    await age_held_drafts(app, "Deal old 1", minutes=45)
    await age_held_drafts(app, "Deal old 2", minutes=31)

    await with_master_channel(portal, fake_telegram)
    await run_jobs()

    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal fresh"]
    assert notes(fake_telegram) == [
        "Your master channel is working again; skipped 2 drafts held longer than 30 min."
    ]
    assert await held(portal) == 0


@pytest.mark.without_master_channel
async def test_the_next_time_there_is_no_master_channel_the_operator_is_alerted_again(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    await forward(send_update, run_jobs, "Deal 1")
    await with_master_channel(portal, fake_telegram)
    await run_jobs()

    (await portal.remove_master_channel()).raise_for_status()
    await forward(send_update, run_jobs, "Deal 2", "Deal 3")

    assert len(alerts(fake_telegram)) == 2
    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1"]
    assert await held(portal) == 2


async def test_a_master_channel_the_bot_was_removed_from_holds_the_draft_and_says_so(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    fake_telegram.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)

    await forward(send_update, run_jobs, "Deal 1", "Deal 2")

    [alert] = alerts(fake_telegram)
    assert "the bot can't post in your master channel Deals Staging" in alert
    assert "Re-verify" in alert
    master = await portal.master_channel()
    assert master is not None
    assert master["status"] == "unreachable"
    assert await held(portal) == 2
    assert fake_telegram.review_summaries() == []
    # The second draft was not even tried on a channel known not to work.
    assert fake_telegram.attempts("sendMessage") == 2


@pytest.mark.parametrize(
    "description",
    [NOT_A_MEMBER, "Bad Request: not enough rights to send text messages to the chat"],
    ids=["removed", "rights lost"],
)
async def test_a_post_the_master_channel_refuses_is_held_not_lost(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    description: str,
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    status = 403 if description == NOT_A_MEMBER else 400

    async def after_the_acknowledgement() -> None:
        async def at_the_post() -> None:
            fake_telegram.fail_next("sendMessage", status=status, description=description)

        fake_telegram.while_next("sendMessage", at_the_post)

    fake_telegram.while_next("sendMessage", after_the_acknowledgement)

    await forward(send_update, run_jobs, "Deal 1")

    assert await held(portal) == 1
    assert len(alerts(fake_telegram)) == 1
    assert fake_telegram.review_summaries() == []


async def test_a_master_channel_made_public_holds_drafts_until_it_is_private_again(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    fake_telegram.channels[MASTER_CHANNEL].username = "dealsstaging"
    (await portal.reverify_master_channel()).raise_for_status()

    await forward(send_update, run_jobs, "Deal 1", "Deal 2")
    held_while_public = await held(portal)
    posted_while_public = posted_in(fake_telegram, MASTER_CHANNEL)
    fake_telegram.channels[MASTER_CHANNEL].username = None
    (await portal.reverify_master_channel()).raise_for_status()
    await run_jobs()

    [alert] = alerts(fake_telegram)
    assert "your master channel Deals Staging is public" in alert
    assert "Private" in alert and "Re-verify" in alert
    assert held_while_public == 2
    assert posted_while_public == []
    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1", "Deal 2"]
    assert await held(portal) == 0


async def test_reverifying_a_master_channel_that_works_again_posts_the_held_drafts(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    fake_telegram.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)
    await forward(send_update, run_jobs, "Deal 1", "Deal 2")

    # Still out: re-verifying finds the bot gone, and nothing is released.
    fake_telegram.set_member(MASTER_CHANNEL, fake_telegram.bot_id, "member")
    still_out = await portal.reverify_master_channel()
    await run_jobs()
    held_while_out = await held(portal)
    # The operator makes the bot an admin again.
    fake_telegram.set_member(MASTER_CHANNEL, fake_telegram.bot_id, "administrator")
    back = await portal.reverify_master_channel()
    await run_jobs()

    assert still_out.json()["master_channel"]["status"] == "bot_not_admin"
    assert held_while_out == 2
    assert back.json()["master_channel"]["status"] == "ok"
    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1", "Deal 2"]
    assert await held(portal) == 0
    assert len(alerts(fake_telegram)) == 1


async def test_the_tick_notices_a_master_channel_that_works_again(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    fake_telegram.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)
    await forward(send_update, run_jobs, "Deal 1")

    ticked = await portal.http.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})
    await run_jobs()

    assert ticked.status_code == 200
    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1"]
    assert await held(portal) == 0


async def test_a_released_draft_is_reviewed_and_published_as_usual(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    await refuse_the_post_after_its_acknowledgement(fake_telegram)
    await forward(send_update, run_jobs, "Deal 1")
    (await portal.reverify_master_channel()).raise_for_status()
    await run_jobs()
    [summary] = fake_telegram.review_summaries()

    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Deal 1"} for chat_id in CHANNELS
    ]


@pytest.mark.without_master_channel
async def test_held_auto_drafts_publish_once_released_and_take_their_slots_only_then(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await auto_operator(log_in, fake_telegram, auto_publish_limit=1)
    await forward(send_update, run_jobs, "Deal 1", "Deal 2")
    assert published_to(fake_telegram) == []

    await with_master_channel(portal, fake_telegram)
    await run_jobs()

    # One auto-publishes; the other is over the limit of one an hour and waits for review.
    assert len(published_to(fake_telegram)) == len(DESTINATIONS)
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert "Auto-publish limit reached (1/h)" in summary.payload["text"]


@pytest.mark.without_master_channel
async def test_one_operators_missing_master_channel_holds_only_their_drafts(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    without = await operator_with_channels(log_in, fake_telegram)
    other = await operator_with_channels(log_in, fake_telegram, OTHER_OPERATOR_TELEGRAM_ID)
    await give_master_channel(app, OTHER_OPERATOR_TELEGRAM_ID)

    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal mine"))
    await send_update(forwarded_post(OTHER_OPERATOR_TELEGRAM_ID, text="Deal theirs"))
    await run_jobs()

    assert posted_in(fake_telegram, master_channel_of(OTHER_OPERATOR_TELEGRAM_ID)) == [
        "Deal theirs"
    ]
    assert len(alerts(fake_telegram)) == 1
    assert alerts(fake_telegram, OTHER_OPERATOR_TELEGRAM_ID) == []
    assert (await held(without), await held(other)) == (1, 0)


OTHER_MASTER_CHANNEL = MASTER_CHANNEL - 1


async def test_a_draft_refused_by_a_replaced_master_channel_goes_to_the_one_in_use(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )

    async def after_the_acknowledgement() -> None:
        async def at_the_post() -> None:
            # The operator moved to another master channel and took the bot out of the
            # old one, where this draft was acknowledged.
            await with_master_channel(portal, fake_telegram, OTHER_MASTER_CHANNEL)
            fake_telegram.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)

        fake_telegram.while_next("sendMessage", at_the_post)

    fake_telegram.while_next("sendMessage", after_the_acknowledgement)

    await forward(send_update, run_jobs, "Deal 1")

    assert posted_in(fake_telegram, OTHER_MASTER_CHANNEL) == ["Deal 1"]
    assert await held(portal) == 0
    assert alerts(fake_telegram) == []
    # No alert was counted for it either: a real outage still says so.
    fake_telegram.fail_next("sendMessage", status=403, description=NOT_A_MEMBER)
    await forward(send_update, run_jobs, "Deal 2")
    assert len(alerts(fake_telegram)) == 1


@pytest.mark.without_master_channel
async def test_the_tick_releases_drafts_held_for_a_master_channel_that_works(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    await forward(send_update, run_jobs, "Deal 1")
    # A draft held at the very moment the master channel was set: the release that
    # setting it does came too early for it.
    await give_master_channel(app, OPERATOR_TELEGRAM_ID)

    ticked = await portal.http.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})
    await run_jobs()

    assert ticked.status_code == 200
    assert posted_in(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID)) == ["Deal 1"]
    assert await held(portal) == 0


async def test_a_draft_still_converting_is_left_alone_when_held_drafts_are_released(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    # A draft whose conversion is taking long: acknowledged, and nothing posted yet.
    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal 1"))
    async with app.state.sessionmaker() as db:
        await db.execute(
            text(
                "UPDATE drafts SET review_chat_id = :master, ack_message_id = 4242, "
                "updated_at = now() - interval '20 minutes'"
            ),
            {"master": MASTER_CHANNEL},
        )
        await db.commit()

    (await portal.reverify_master_channel()).raise_for_status()
    await run_jobs()

    # Not acknowledged a second time, and posted once.
    assert [r.payload["text"] for r in fake_telegram.requests if r.method == "sendMessage"].count(
        "Converting…"
    ) == 0
    assert posted_in(fake_telegram, MASTER_CHANNEL) == ["Deal 1"]
