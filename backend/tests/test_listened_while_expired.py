"""Listened posts while the operator's Daraz connection is expired (sprint 2 ticket 07):
skipped and counted, not failed-link drafts; one line once Daraz works again."""

import pytest

from app.review import FAILED_SUMMARY
from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, Portal, RunJobs, Webhook, master_channel_of
from tests.fake_daraz import FakeDaraz
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.test_daraz_expiry import FRESH_SESSION, SESSION, connect
from tests.test_listened_posts import (
    DEALS_BD,
    PRODUCT,
    daraz_post,
    deliver,
    listening,
    summaries_to,
)
from tests.updates import entity, forwarded_post

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")


def skipped_lines(fake: FakeTelegram) -> list[str]:
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == OPERATOR_TELEGRAM_ID and p["text"].startswith("Skipped")
    ]


async def daraz_expired(portal: Portal, fake_daraz: FakeDaraz) -> None:
    await connect(portal, fake_daraz, SESSION)
    fake_daraz.end_session()
    tested = await portal.test_daraz()
    assert tested.json()["connection"]["status"] == "expired", tested.text


async def test_listened_daraz_posts_are_skipped_while_daraz_is_expired_then_counted_once(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_daraz: FakeDaraz,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await daraz_expired(portal, fake_daraz)

    for message_id in (1, 2, 3):
        await fake_mtproto.post(DEALS_BD, daraz_post(message_id))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert fake_mtproto.forwards == []
    assert summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID)) == []

    await connect(portal, fake_daraz, FRESH_SESSION)
    await run_jobs()
    assert skipped_lines(fake_telegram) == [
        "Skipped 3 Daraz posts from listened channels while your Daraz connection was expired."
    ]

    # Expired again later: counting starts from 0.
    await daraz_expired(portal, fake_daraz)
    await fake_mtproto.post(DEALS_BD, daraz_post(4))
    await connect(portal, fake_daraz, SESSION)
    await run_jobs()
    assert skipped_lines(fake_telegram)[1:] == [
        "Skipped 1 Daraz post from listened channels while your Daraz connection was expired."
    ]


async def test_working_again_with_nothing_skipped_says_nothing(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_daraz: FakeDaraz,
    fake_telegram: FakeTelegram,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await daraz_expired(portal, fake_daraz)

    await connect(portal, fake_daraz, FRESH_SESSION)
    await run_jobs()

    assert skipped_lines(fake_telegram) == []


async def test_a_manual_forward_while_expired_is_still_a_failed_link_draft(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_daraz: FakeDaraz,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await daraz_expired(portal, fake_daraz)

    text = f"Air fryer {PRODUCT}"
    await send_update(
        forwarded_post(OPERATOR_TELEGRAM_ID, text=text, entities=[entity("url", text, PRODUCT)])
    )
    await run_jobs()

    [summary] = summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))
    assert FAILED_SUMMARY in summary.payload["text"]


async def test_a_post_heard_twice_while_expired_counts_once(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_daraz: FakeDaraz,
    fake_telegram: FakeTelegram,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await daraz_expired(portal, fake_daraz)

    # Heard live, and again (as catch-up would after a restart).
    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    await connect(portal, fake_daraz, FRESH_SESSION)
    await run_jobs()

    assert skipped_lines(fake_telegram) == [
        "Skipped 1 Daraz post from listened channels while your Daraz connection was expired."
    ]


async def test_a_skipped_post_forwarded_by_hand_is_a_manual_forward(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_daraz: FakeDaraz,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    # Their own account listens; the listener skipped the post, then they forward it.
    portal = await listening(log_in, fake_mtproto, account_id=OPERATOR_TELEGRAM_ID)
    await daraz_expired(portal, fake_daraz)
    await fake_mtproto.post(DEALS_BD, daraz_post(40))
    assert fake_mtproto.forwards == []

    await send_update(
        forwarded_post(
            OPERATOR_TELEGRAM_ID,
            text=(text := f"By hand {PRODUCT}"),
            entities=[entity("url", text, PRODUCT)],
            forward_origin={
                "type": "channel",
                "chat": {"id": DEALS_BD, "type": "channel", "title": "Deals BD"},
                "message_id": 40,
                "date": 1764300000,
            },
        )
    )
    await run_jobs()

    [by_hand] = summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))
    assert "From " not in by_hand.payload["text"]
