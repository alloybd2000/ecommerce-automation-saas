"""Approval modes and auto-publish when clean (sprint 2 ticket 08): a listened channel's
approval mode, and the manual-forward mode in publishing settings, decide whether a clean
draft publishes at once (a result line only) or goes to review as today."""

from typing import Any

import pytest

from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    LogIn,
    Portal,
    RunJobs,
    Webhook,
    master_channel_of,
)
from tests.fake_daraz import FakeDaraz
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.review_helpers import buttons
from tests.test_daraz_expiry import SESSION, connect
from tests.test_listened_posts import DEALS_BD, PRODUCT, daraz_post, deliver, listening
from tests.updates import entity, forwarded_post

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")

# The operator's destination channels (not the listened ones).
DESTINATIONS = {
    -1002000000001: "outlet_one",
    -1002000000002: "outlet_two",
    -1002000000003: "outlet_three",
}


async def with_destinations(portal: Portal, fake: FakeTelegram) -> None:
    for chat_id, username in DESTINATIONS.items():
        fake.add_channel(chat_id, title=username.replace("_", " ").title(), username=username)
        fake.set_member(chat_id, fake.bot_id, "administrator")
        fake.set_member(chat_id, portal.telegram_user_id, "administrator")
        (await portal.register(f"@{username}")).raise_for_status()


async def auto_listening(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, fake_daraz: FakeDaraz
) -> Portal:
    """Listening to Deals BD in auto mode, with Daraz connected and three destinations."""
    portal = await listening(log_in, fake_mtproto)
    await with_destinations(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)
    changed = await portal.set_listened_channel(DEALS_BD, approval_mode="auto_when_clean")
    assert changed.status_code == 200, changed.text
    return portal


async def set_manual_forward_mode(portal: Portal, mode: str) -> None:
    response = await portal.http.put(
        "/api/publishing-settings",
        json={"manual_forward_approval_mode": mode},
        headers={"X-CSRF-Token": portal.csrf_token},
    )
    assert response.status_code == 200, response.text


def published_to(fake: FakeTelegram) -> list[int]:
    return [p["chat_id"] for p in fake.posts("sendMessage") if p["chat_id"] in DESTINATIONS]


def in_master_channel(fake: FakeTelegram) -> list[dict[str, Any]]:
    """What the bot posted in the operator's master channel and left there."""
    master = master_channel_of(OPERATOR_TELEGRAM_ID)
    return [p for p in fake.posts("sendMessage") if p["chat_id"] == master]


def results(fake: FakeTelegram) -> list[str]:
    """What the line under an auto-published post was changed to."""
    master = master_channel_of(OPERATOR_TELEGRAM_ID)
    return [p["text"] for p in fake.calls("editMessageText") if p["chat_id"] == master]


async def test_a_clean_draft_from_an_auto_channel_publishes_with_a_result_line_and_no_buttons(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    assert fake_telegram.review_summaries() == []
    [line] = results(fake_telegram)
    assert line.startswith("✅ Auto-published Air fryer deal ")
    assert line.endswith(" from Deals BD → 3/3 channels")
    first_line = line.removeprefix("✅ Auto-published ").removesuffix(
        " from Deals BD → 3/3 channels"
    )
    assert len(first_line) <= 60


async def test_an_auto_draft_with_a_failed_link_goes_to_review(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening(log_in, fake_mtproto, fake_telegram, fake_daraz)
    fake_daraz.refuse_next("Product not found")

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert published_to(fake_telegram) == []
    [summary] = fake_telegram.review_summaries()
    assert buttons(summary) == ["Retry", "Publish anyway", "Reject"]


async def test_an_auto_draft_one_channel_refuses_shows_the_full_result(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await auto_listening(log_in, fake_mtproto, fake_telegram, fake_daraz)
    fake_telegram.set_member(-1002000000001, fake_telegram.bot_id, "left")

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert len(published_to(fake_telegram)) == 2
    assert fake_telegram.review_summaries() == []
    post, _ = in_master_channel(fake_telegram)
    assert post["text"].startswith("Air fryer deal ")
    [result] = results(fake_telegram)
    assert result.startswith("Published to 2 of 3 channels\n✗ Outlet One (@outlet_one)")


async def test_a_manual_channel_still_goes_to_review(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    await with_destinations(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert published_to(fake_telegram) == []
    [summary] = fake_telegram.review_summaries()
    assert buttons(summary) == ["Publish now", "Reject"]


def hand_forward() -> dict[str, Any]:
    text = f"Air fryer {PRODUCT}"
    return forwarded_post(OPERATOR_TELEGRAM_ID, text=text, entities=[entity("url", text, PRODUCT)])


async def test_with_the_manual_forward_mode_on_auto_a_hand_forward_publishes(
    log_in: LogIn,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    await with_destinations(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)
    await set_manual_forward_mode(portal, "auto_when_clean")

    await send_update(hand_forward())
    await run_jobs()

    assert sorted(published_to(fake_telegram)) == sorted(DESTINATIONS)
    [line] = results(fake_telegram)
    assert line.endswith(" from your forward → 3/3 channels")


async def test_a_draft_keeps_the_mode_it_was_recorded_with(
    log_in: LogIn,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    await with_destinations(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)

    await send_update(hand_forward())
    await set_manual_forward_mode(portal, "auto_when_clean")
    await run_jobs()

    assert published_to(fake_telegram) == []
    assert len(fake_telegram.review_summaries()) == 1


async def test_publishing_settings_default_to_manual_and_a_30_minute_catch_up(
    log_in: LogIn,
) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)

    response = await portal.http.get("/api/publishing-settings")

    assert response.json() == {
        "manual_forward_approval_mode": "manual",
        "catch_up_minutes": 30,
        "auto_publish_limit": 200,
        "duplicate_window_hours": 24,
    }


async def test_an_auto_draft_too_long_for_telegram_goes_to_review(
    log_in: LogIn,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    await with_destinations(portal, fake_telegram)
    await set_manual_forward_mode(portal, "auto_when_clean")

    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal! " * 700))
    await run_jobs()

    assert published_to(fake_telegram) == []
    assert len(fake_telegram.review_summaries()) == 1


async def test_one_operators_settings_leave_anothers_alone(log_in: LogIn) -> None:
    first = await log_in(OPERATOR_TELEGRAM_ID)
    second = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    await set_manual_forward_mode(first, "auto_when_clean")

    settings = (await second.http.get("/api/publishing-settings")).json()
    assert settings["manual_forward_approval_mode"] == "manual"
