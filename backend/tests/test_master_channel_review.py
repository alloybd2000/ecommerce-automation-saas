"""Reviewing a draft in the operator's master channel: its post and review summary are
there, and anyone who can see it there decides (master channel tickets 03 and 09)."""

import pytest
from fastapi import FastAPI

from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    LogIn,
    RunJobs,
    Webhook,
)
from tests.fake_daraz import ACCOUNT, FakeDaraz
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.review_helpers import (
    CHANNELS,
    MASTER_CHANNEL,
    buttons,
    channel_posts,
    forward_and_review,
    messages_in,
    operator_with_channels,
    press,
    shown_in_the_operator_chat,
    summary_edits,
    with_master_channel,
)
from tests.test_affiliate_conversion import (
    EARBUDS,
    EARBUDS_CLEAN,
    SESSION,
    WATCH,
    WATCH_CLEAN,
    connect_daraz,
    link_post,
)
from tests.test_listened_posts import DEALS_BD, PRODUCT, daraz_post, deliver, listening
from tests.updates import forwarded_album, forwarded_post

OTHER_MASTER_CHANNEL = -1001555000002


async def reviewing_operator_id(log_in: LogIn, fake: FakeTelegram) -> int:
    """The Telegram ID of an operator with two destination channels and a master channel."""
    portal = await with_master_channel(await operator_with_channels(log_in, fake), fake)
    return portal.telegram_user_id


async def test_a_draft_is_posted_with_its_buttons_in_the_master_channel_only(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert buttons(summary) == ["Publish now", "Reject"]
    assert {"chat_id": MASTER_CHANNEL, "text": "Deal!"} in fake_telegram.posts("sendMessage")
    # Nothing in the operator chat, and nothing published yet.
    assert messages_in(fake_telegram, operator) == []
    assert channel_posts(fake_telegram, "sendMessage") == []


async def test_publish_now_sends_to_every_destination_channel_and_reports_in_the_master_channel(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    before = len(messages_in(fake_telegram, MASTER_CHANNEL))

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Deal!"} for chat_id in CHANNELS
    ]
    assert summary_edits(fake_telegram, summary) == [
        "Publishing to 2 channels…",
        "Published to 2 channels ✓\n✓ Deals One (@deals_one)\n✓ Deals Two (@deals_two)",
    ]
    # The master channel got the two summary edits and no copy of the published post.
    after = messages_in(fake_telegram, MASTER_CHANNEL)[before:]
    assert [r.method for r in after] == ["editMessageText", "editMessageText"]
    assert messages_in(fake_telegram, operator) == []
    # The post stays in the master channel as the record.
    assert (MASTER_CHANNEL, summary.message_id) not in fake_telegram.deleted


async def test_reject_is_shown_under_the_post_and_nothing_is_published(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Reject", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary) == ["Rejected. The draft was deleted."]
    assert channel_posts(fake_telegram, "sendMessage") == []
    assert messages_in(fake_telegram, operator) == []


async def test_a_draft_with_a_failed_link_is_posted_with_its_choices(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)

    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, link_post(operator, WATCH)
    )

    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert buttons(summary) == ["Retry", "Publish anyway", "Reject"]
    [post] = fake_telegram.posts("sendMessage")
    assert (post["chat_id"], post["text"]) == (MASTER_CHANNEL, "Deal: " + WATCH_CLEAN)


async def test_publish_anyway_from_the_master_channel_publishes_the_clean_url(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    failed = await forward_and_review(
        send_update, run_jobs, fake_telegram, link_post(operator, WATCH)
    )

    await press(send_update, failed, "Publish anyway", presser=operator)
    await run_jobs()

    assert [(p["chat_id"], p["text"]) for p in channel_posts(fake_telegram, "sendMessage")] == [
        (chat_id, "Deal: " + WATCH_CLEAN) for chat_id in CHANNELS
    ]
    assert summary_edits(fake_telegram, failed)[-1].startswith("Published to 2 channels ✓")


async def test_retrying_a_failed_link_updates_the_post_and_its_buttons_in_the_master_channel(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    await connect_daraz(portal, fake_daraz, SESSION, ACCOUNT)
    operator = portal.telegram_user_id
    fake_daraz.fail_next(503)
    failed = await forward_and_review(
        send_update, run_jobs, fake_telegram, link_post(operator, EARBUDS)
    )
    [post] = [
        r
        for r in fake_telegram.requests
        if r.method == "sendMessage" and EARBUDS_CLEAN in r.payload.get("text", "")
    ]
    assert buttons(failed) == ["Retry", "Publish anyway", "Reject"]

    await press(send_update, failed, "Retry", presser=operator)
    await run_jobs()

    affiliate_link = fake_daraz.made_for(ACCOUNT, EARBUDS_CLEAN)
    [post_edit] = [
        p for p in fake_telegram.calls("editMessageText") if p["message_id"] == post.message_id
    ]
    assert (post_edit["chat_id"], post_edit["text"]) == (MASTER_CHANNEL, f"Deal: {affiliate_link}")
    retried = fake_telegram.review_summaries()[-1]
    assert (retried.payload["chat_id"], retried.message_id) == (MASTER_CHANNEL, failed.message_id)
    assert buttons(retried) == ["Publish now", "Reject"]
    assert "Converting…" in summary_edits(fake_telegram, failed)
    assert messages_in(fake_telegram, operator) == []


async def test_an_album_is_posted_as_one_media_group_in_the_master_channel(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)

    for update in forwarded_album(operator, ["a", "b"], captions={0: "Two deals"}):
        await send_update(update)
    await run_jobs()

    [album] = fake_telegram.calls("sendMediaGroup")
    assert album["chat_id"] == MASTER_CHANNEL
    assert [item["media"] for item in album["media"]] == ["a", "b"]
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    published = [a["chat_id"] for a in fake_telegram.calls("sendMediaGroup")[1:]]
    assert published == list(CHANNELS)


@pytest.mark.parametrize(
    "presser",
    [OTHER_OPERATOR_TELEGRAM_ID, STRANGER_TELEGRAM_ID],
    ids=["another operator", "a member who isn't an operator"],
)
async def test_anyone_in_the_master_channel_can_publish_for_the_operator(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    presser: int,
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    await log_in(OTHER_OPERATOR_TELEGRAM_ID)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Publish now", presser=presser)
    await run_jobs()

    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == ["Publishing…"]
    # To the operator's destination channels: the draft is still theirs.
    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Deal!"} for chat_id in CHANNELS
    ]
    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


async def test_anyone_in_the_master_channel_can_reject(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Reject", presser=STRANGER_TELEGRAM_ID)
    await run_jobs()

    assert summary_edits(fake_telegram, summary) == ["Rejected. The draft was deleted."]
    assert channel_posts(fake_telegram, "sendMessage") == []


@pytest.mark.without_master_channel
async def test_a_preview_already_in_the_operator_chat_keeps_working_once_a_master_channel_is_set(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    operator = portal.telegram_user_id
    old = await shown_in_the_operator_chat(
        app, send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Old deal")
    )
    assert old.payload["chat_id"] == operator

    await with_master_channel(portal, fake_telegram)
    await press(send_update, old, "Publish now", presser=operator)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Old deal"} for chat_id in CHANNELS
    ]
    assert summary_edits(fake_telegram, old)[-1].startswith("Published to 2 channels ✓")
    # Nothing was moved or posted again in the master channel.
    assert messages_in(fake_telegram, MASTER_CHANNEL) == []


@pytest.mark.without_master_channel
async def test_a_preview_already_in_the_operator_chat_can_still_be_rejected(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    operator = portal.telegram_user_id
    old = await shown_in_the_operator_chat(
        app, send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Old deal")
    )

    await with_master_channel(portal, fake_telegram)
    await press(send_update, old, "Reject", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, old) == ["Rejected. The draft was deleted."]
    assert channel_posts(fake_telegram, "sendMessage") == []
    assert messages_in(fake_telegram, MASTER_CHANNEL) == []


async def test_a_draft_recorded_before_the_master_channel_was_removed_stays_there(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram), fake_telegram
    )
    operator = portal.telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await portal.remove_master_channel()
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


@pytest.mark.settings(telegram_bot_username="helper_test_bot")
async def test_a_listened_post_is_reviewed_in_the_master_channel_and_names_its_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await with_master_channel(portal, fake_telegram)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert "From Deals BD" in summary.payload["text"]
    posts = [p for p in fake_telegram.posts("sendMessage") if PRODUCT in (p.get("text") or "")]
    assert posts and posts[0]["chat_id"] == MASTER_CHANNEL
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_operators_drafts_go_to_their_own_master_channels(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = await reviewing_operator_id(log_in, fake_telegram)
    other = await with_master_channel(
        await operator_with_channels(log_in, fake_telegram, OTHER_OPERATOR_TELEGRAM_ID),
        fake_telegram,
        OTHER_MASTER_CHANNEL,
    )

    await send_update(forwarded_post(operator, text="Mine"))
    await send_update(forwarded_post(other.telegram_user_id, text="Theirs"))
    await run_jobs()

    where = {s.payload["chat_id"] for s in fake_telegram.review_summaries()}
    assert where == {MASTER_CHANNEL, OTHER_MASTER_CHANNEL}
    assert {"chat_id": OTHER_MASTER_CHANNEL, "text": "Theirs"} in fake_telegram.posts("sendMessage")
    assert {"chat_id": MASTER_CHANNEL, "text": "Theirs"} not in fake_telegram.posts("sendMessage")
