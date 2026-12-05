"""Auto-published drafts in the master channel: the post appears there as publishing
starts, and the result line goes under it, not to the operator chat (master channel
ticket 04)."""

from typing import Any

import pytest

from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, Portal, RunJobs, Webhook
from tests.fake_daraz import FakeDaraz
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.review_helpers import MASTER_CHANNEL, buttons, messages_in, with_master_channel
from tests.test_auto_publish import (
    DESTINATIONS,
    auto_listening,
    hand_forward,
    published_to,
    set_manual_forward_mode,
    with_destinations,
)
from tests.test_auto_publish_limit import auto_operator
from tests.test_daraz_expiry import SESSION, connect
from tests.test_listened_posts import DEALS_BD, daraz_post, deliver
from tests.updates import forwarded_post

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")


async def auto_listening_with_master_channel(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, fake_daraz: FakeDaraz
) -> Portal:
    portal = await auto_listening(log_in, fake_mtproto, fake_telegram, fake_daraz)
    return await with_master_channel(portal, fake_telegram)


def in_master_channel(fake: FakeTelegram) -> list[dict[str, Any]]:
    """What the bot sent to the master channel and left there, oldest first."""
    return [p for p in fake.posts("sendMessage") if p["chat_id"] == MASTER_CHANNEL]


def edits_in_master_channel(fake: FakeTelegram) -> list[str]:
    return [p["text"] for p in fake.calls("editMessageText") if p["chat_id"] == MASTER_CHANNEL]


async def test_a_clean_auto_draft_is_posted_in_the_master_channel_with_its_result_under_it(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    post, under_it = in_master_channel(fake_telegram)
    assert post["text"].startswith("Air fryer deal ")
    assert under_it["text"] == "Publishing to 3 channels…"
    [result] = edits_in_master_channel(fake_telegram)
    assert result.startswith("✅ Auto-published Air fryer deal ")
    assert result.endswith(" from Deals BD → 3/3 channels")
    # No buttons anywhere, and the operator chat stays quiet.
    assert fake_telegram.review_summaries() == []
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_the_post_is_in_the_master_channel_before_anything_is_published(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    order = [
        r.payload["chat_id"]
        for r in fake_telegram.requests
        if r.method == "sendMessage" and "Air fryer deal" in r.payload.get("text", "")
    ]
    assert order[0] == MASTER_CHANNEL
    assert sorted(order[1:]) == sorted(DESTINATIONS)


async def test_an_auto_draft_one_channel_refuses_shows_the_full_result_under_the_post(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)
    fake_telegram.set_member(-1002000000001, fake_telegram.bot_id, "left")

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert len(published_to(fake_telegram)) == 2
    # One post in the master channel, not a second copy with the result.
    assert len(in_master_channel(fake_telegram)) == 2
    [result] = edits_in_master_channel(fake_telegram)
    assert result.startswith("Published to 2 of 3 channels\n✗ Outlet One (@outlet_one)")
    assert fake_telegram.review_summaries() == []
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_an_auto_draft_with_a_failed_link_gets_its_buttons_in_the_master_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)
    fake_daraz.refuse_next("Product not found")

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert published_to(fake_telegram) == []
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert buttons(summary) == ["Retry", "Publish anyway", "Reject"]


async def test_a_draft_over_the_auto_publish_limit_waits_in_the_master_channel_with_a_note(
    log_in: LogIn, fake_telegram: FakeTelegram, send_update: Webhook, run_jobs: RunJobs
) -> None:
    portal = await auto_operator(log_in, fake_telegram, auto_publish_limit=1)
    await with_master_channel(portal, fake_telegram)

    for i in range(2):
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}"))
    await run_jobs()

    assert len(published_to(fake_telegram)) == len(DESTINATIONS)
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == MASTER_CHANNEL
    assert "Auto-publish limit reached (1/h)" in summary.payload["text"]
    assert buttons(summary) == ["Publish now", "Reject"]
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_a_hand_forward_in_auto_mode_is_reported_in_the_master_channel(
    log_in: LogIn,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    await with_destinations(portal, fake_telegram)
    await with_master_channel(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)
    await set_manual_forward_mode(portal, "auto_when_clean")

    await send_update(hand_forward())
    await run_jobs()

    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    [result] = edits_in_master_channel(fake_telegram)
    assert result.endswith(" from your forward → 3/3 channels")
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_a_retried_publish_job_does_not_post_in_the_master_channel_again(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)

    # The post and "Publishing…" go to the master channel; then the first destination's
    # send fails for a moment, and the job runs again.
    async def after_the_post() -> None:
        async def after_publishing_note() -> None:
            fake_telegram.fail_next("sendMessage", status=502, description="Bad Gateway")

        fake_telegram.while_next("sendMessage", after_publishing_note)

    async def once_publishing_starts() -> None:
        fake_telegram.while_next("sendMessage", after_the_post)

    # "Converting…" is deleted as auto-publishing starts.
    fake_telegram.while_next("deleteMessage", once_publishing_starts)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert fake_telegram.attempts("sendMessage") > len(published_to(fake_telegram)) + 3
    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    assert len(in_master_channel(fake_telegram)) == 2
    [result] = edits_in_master_channel(fake_telegram)
    assert result.endswith(" from Deals BD → 3/3 channels")


async def test_when_the_master_channel_refuses_the_post_publishing_goes_on_and_the_result_follows(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening_with_master_channel(log_in, fake_mtproto, fake_telegram, fake_daraz)

    async def refuse_the_post() -> None:
        fake_telegram.fail_next(
            "sendMessage", status=400, description="Bad Request: message is too long"
        )

    fake_telegram.while_next("deleteMessage", refuse_the_post)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    # Sent once publishing was done: the post, then its result line.
    post, result = in_master_channel(fake_telegram)
    assert post["text"].startswith("Air fryer deal ")
    assert result["text"].endswith(" from Deals BD → 3/3 channels")
    assert edits_in_master_channel(fake_telegram) == []
    assert messages_in(fake_telegram, OPERATOR_TELEGRAM_ID) == []


async def test_without_a_master_channel_the_result_line_still_goes_to_the_operator_chat(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    # Until drafts are held instead (master channel ticket 05).
    await auto_listening(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    [line] = [
        p["text"]
        for p in fake_telegram.posts("sendMessage")
        if p["chat_id"] == OPERATOR_TELEGRAM_ID
    ]
    assert line.endswith(" from Deals BD → 3/3 channels")
