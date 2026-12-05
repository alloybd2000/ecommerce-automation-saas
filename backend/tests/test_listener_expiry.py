"""The listener when Telegram ends its session, or the network drops (sprint 2 ticket 05)."""

import asyncio

import pytest

from app.listener.mtproto import LoginRefused, Refusal
from tests.conftest import OPERATOR_TELEGRAM_ID, TICK_SECRET, LogIn, Portal, RunJobs
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.test_listened_posts import DEALS_BD, PHONE, daraz_post, listening

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")


async def status_becomes(portal: Portal, status: str) -> dict[str, object]:
    """The listener as the portal shows it, once it reaches `status` (the listener runs
    in the background)."""
    async with asyncio.timeout(2):
        # Polled: the portal is the only view of it.
        while (listener := await portal.listener())["status"] != status:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    return listener


def alerts(fake: FakeTelegram) -> list[str]:
    return [
        p["text"]
        for p in fake.posts("sendMessage")
        if p["chat_id"] == OPERATOR_TELEGRAM_ID and "stopped working" in p["text"]
    ]


async def reconnect(portal: Portal, fake: FakeMtproto) -> None:
    await portal.listener_step("login", phone=PHONE)
    connected = await portal.listener_step("login/code", code=fake.code_for(PHONE))
    assert connected.json()["status"] == "active", connected.text
    await fake.wait_listening(PHONE)


async def test_a_session_telegram_ended_expires_the_connection_with_one_alert(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)

    fake_mtproto.end_sessions()
    listener = await status_becomes(portal, "expired")
    await run_jobs()

    assert listener["last_error"]
    [alert] = alerts(fake_telegram)
    assert alert == (
        "Your listener connection (Listener) stopped working: "
        f"{listener['last_error']}\nReconnect it in the portal → Listener."
    )
    assert not fake_mtproto.listening(PHONE)
    await fake_mtproto.post(DEALS_BD, daraz_post())
    assert fake_mtproto.forwards == []


async def test_finding_it_ended_again_does_not_alert_again(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    run_jobs: RunJobs,
) -> None:
    portal = await listening(log_in, fake_mtproto)
    fake_mtproto.end_sessions()
    await status_becomes(portal, "expired")
    await run_jobs()

    # Listing channels meets the ended session again; /tick looks for unsent alerts.
    assert (await portal.listened_channels()).status_code == 409
    ticked = await portal.http.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})
    assert ticked.status_code == 200
    await run_jobs()

    assert len(alerts(fake_telegram)) == 1


async def test_reconnecting_resumes_listening_and_a_later_expiry_alerts_again(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)
    fake_mtproto.end_sessions()
    await status_becomes(portal, "expired")
    await run_jobs()

    await reconnect(portal, fake_mtproto)
    await fake_mtproto.post(DEALS_BD, daraz_post())
    # The listened channels were kept.
    assert len(fake_mtproto.forwards) == 1

    fake_mtproto.end_sessions()
    await status_becomes(portal, "expired")
    await run_jobs()
    assert len(alerts(fake_telegram)) == 2


async def test_a_network_drop_reconnects_without_an_alert(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)

    await fake_mtproto.drop_connection(PHONE)
    await fake_mtproto.wait_listening(PHONE)
    await fake_mtproto.post(DEALS_BD, daraz_post())
    await run_jobs()

    assert len(fake_mtproto.forwards) == 1
    assert (await portal.listener())["status"] == "active"
    assert alerts(fake_telegram) == []


@pytest.mark.settings(telegram_bot_username="helper_test_bot", listener_check_seconds=0.02)
async def test_a_client_telegram_no_longer_answers_is_replaced_without_an_alert(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)

    fake_mtproto.go_deaf(PHONE)
    async with asyncio.timeout(2):
        while fake_mtproto.deaf(PHONE):  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    await fake_mtproto.wait_listening(PHONE)
    await fake_mtproto.post(DEALS_BD, daraz_post())
    await run_jobs()

    assert len(fake_mtproto.forwards) == 1
    assert (await portal.listener())["status"] == "active"
    assert alerts(fake_telegram) == []


async def test_listing_channels_through_a_client_telegram_no_longer_answers_fails_readably(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    portal = await listening(log_in, fake_mtproto)

    fake_mtproto.go_deaf(PHONE)
    listed = await portal.listened_channels()

    assert listed.status_code == 502
    assert listed.json()["detail"] == "Telegram couldn't be reached. Please try again."


async def test_a_session_found_ended_while_forwarding_expires_and_stops_listening(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.SESSION_ENDED))

    await fake_mtproto.post(DEALS_BD, daraz_post(1))
    await status_becomes(portal, "expired")
    await run_jobs()

    assert len(alerts(fake_telegram)) == 1
    async with asyncio.timeout(2):
        while fake_mtproto.listening(PHONE):  # noqa: ASYNC110
            await asyncio.sleep(0.01)
    await fake_mtproto.post(DEALS_BD, daraz_post(2))
    assert fake_mtproto.forwards == []


async def test_a_session_found_ended_while_listing_channels_stops_listening(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, run_jobs: RunJobs
) -> None:
    portal = await listening(log_in, fake_mtproto)
    # Telegram refuses the next call made as the account: here, reading its chats.
    fake_mtproto.next_refusals.append(LoginRefused(Refusal.SESSION_ENDED))

    assert (await portal.listened_channels()).status_code == 409
    await run_jobs()

    assert (await portal.listener())["status"] == "expired"
    assert len(alerts(fake_telegram)) == 1
    async with asyncio.timeout(2):
        while fake_mtproto.listening(PHONE):  # noqa: ASYNC110
            await asyncio.sleep(0.01)
