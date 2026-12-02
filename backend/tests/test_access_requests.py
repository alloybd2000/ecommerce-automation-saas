"""Access requests from the portal's login page: the bot tells the system owner."""

import time

import httpx
import pytest
from fastapi import FastAPI

from app.access_requests import pending
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    Allowlist,
    PortalLogin,
    RunJobs,
    Webhook,
)
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.review_helpers import buttons, press

OWNER_TELEGRAM_ID = 555_555


def owner_alerts(fake: FakeTelegram) -> list[str]:
    return [p["text"] for p in fake.calls("sendMessage") if p["chat_id"] == OWNER_TELEGRAM_ID]


async def ask(client: httpx.AsyncClient, telegram_id: object) -> httpx.Response:
    return await client.post("/api/access-requests", json={"telegram_id": telegram_id})


def owner_alert(fake: FakeTelegram) -> SentRequest:
    [alert] = [
        r
        for r in fake.requests
        if r.method == "sendMessage" and r.payload["chat_id"] == OWNER_TELEGRAM_ID
    ]
    return alert


def edits(fake: FakeTelegram) -> list[str]:
    return [p["text"] for p in fake.calls("editMessageText")]


def notices(fake: FakeTelegram) -> list[str]:
    return [p.get("text", "") for p in fake.calls("answerCallbackQuery")]


async def pending_ids(app: FastAPI) -> list[int]:
    async with app.state.sessionmaker() as db:
        return [row.telegram_user_id for row in await pending(db)]


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_a_request_tells_the_owner_the_id_with_approve_and_decline_buttons(
    client: httpx.AsyncClient, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    response = await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    assert response.status_code == 202
    alert = owner_alert(fake_telegram)
    assert f"Telegram ID: {STRANGER_TELEGRAM_ID}" in alert.payload["text"]
    assert buttons(alert) == ["✅ Approve", "❌ Decline"]


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_the_owner_approves_with_the_button_and_they_can_log_in(
    client: httpx.AsyncClient,
    run_jobs: RunJobs,
    send_update: Webhook,
    portal_login: PortalLogin,
    fake_telegram: FakeTelegram,
    app: FastAPI,
) -> None:
    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    await press(send_update, owner_alert(fake_telegram), "✅ Approve", presser=OWNER_TELEGRAM_ID)
    await run_jobs()
    login = await portal_login(STRANGER_TELEGRAM_ID)

    assert login.status_code == 200
    assert await pending_ids(app) == []
    assert notices(fake_telegram) == ["Approved."]
    [edited] = edits(fake_telegram)
    assert edited.startswith(f"✅ Approved Telegram ID {STRANGER_TELEGRAM_ID}")
    # The decided alert loses its buttons.
    assert "reply_markup" not in fake_telegram.calls("editMessageText")[0]


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_the_owner_declines_with_the_button_and_they_stay_out(
    client: httpx.AsyncClient,
    run_jobs: RunJobs,
    send_update: Webhook,
    portal_login: PortalLogin,
    fake_telegram: FakeTelegram,
    app: FastAPI,
) -> None:
    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()
    alert = owner_alert(fake_telegram)

    await press(send_update, alert, "❌ Decline", presser=OWNER_TELEGRAM_ID)
    await run_jobs()
    again = await press(send_update, alert, "❌ Decline", presser=OWNER_TELEGRAM_ID)
    await run_jobs()
    login = await portal_login(STRANGER_TELEGRAM_ID)

    assert again.status_code == 200
    assert login.status_code == 403
    assert await pending_ids(app) == []
    assert notices(fake_telegram) == ["Declined.", "This request was already handled."]
    [edited] = edits(fake_telegram)
    assert edited.startswith(f"❌ Declined Telegram ID {STRANGER_TELEGRAM_ID}")


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_only_the_owner_can_approve(
    client: httpx.AsyncClient,
    run_jobs: RunJobs,
    send_update: Webhook,
    portal_login: PortalLogin,
    fake_telegram: FakeTelegram,
    app: FastAPI,
) -> None:
    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    # Someone else sends the same button press (a crafted update).
    await press(send_update, owner_alert(fake_telegram), "✅ Approve", presser=STRANGER_TELEGRAM_ID)
    await run_jobs()
    login = await portal_login(STRANGER_TELEGRAM_ID)

    assert login.status_code == 403
    assert await pending_ids(app) == [STRANGER_TELEGRAM_ID]
    assert notices(fake_telegram) == ["Only the system owner can do this."]
    assert edits(fake_telegram) == []


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_asking_again_alerts_the_owner_once(
    client: httpx.AsyncClient, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()
    again = await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    assert again.status_code == 202
    assert len(owner_alerts(fake_telegram)) == 1


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_an_allowlisted_id_is_not_requested_again(
    allowlist: Allowlist,
    client: httpx.AsyncClient,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    app: FastAPI,
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    response = await ask(client, OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert response.status_code == 202
    assert owner_alerts(fake_telegram) == []
    assert await pending_ids(app) == []


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_allowlisting_answers_the_request_and_they_can_log_in(
    allowlist: Allowlist,
    client: httpx.AsyncClient,
    run_jobs: RunJobs,
    portal_login: PortalLogin,
    app: FastAPI,
) -> None:
    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()
    refused = await portal_login(STRANGER_TELEGRAM_ID)

    await allowlist(STRANGER_TELEGRAM_ID)
    # A fresh Telegram login: the refused one's data is single-use.
    login = await portal_login(STRANGER_TELEGRAM_ID, auth_date=int(time.time()) - 1)

    assert refused.status_code == 403
    assert login.status_code == 200
    assert await pending_ids(app) == []


async def test_without_an_owner_configured_the_request_is_kept_for_the_cli(
    client: httpx.AsyncClient, run_jobs: RunJobs, fake_telegram: FakeTelegram, app: FastAPI
) -> None:
    response = await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    assert response.status_code == 202
    assert fake_telegram.calls("sendMessage") == []
    assert await pending_ids(app) == [STRANGER_TELEGRAM_ID]


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID)
async def test_an_alert_telegram_fails_to_deliver_at_first_is_retried(
    client: httpx.AsyncClient, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    fake_telegram.fail_next("sendMessage", status=502, description="Bad Gateway")

    await ask(client, STRANGER_TELEGRAM_ID)
    await run_jobs()

    assert len(owner_alerts(fake_telegram)) == 1


@pytest.mark.parametrize("telegram_id", ["abc", 0, -5, 2**60, None, 1.5])
async def test_an_id_that_is_not_a_telegram_id_is_refused(
    client: httpx.AsyncClient, app: FastAPI, telegram_id: object
) -> None:
    response = await ask(client, telegram_id)

    assert response.status_code == 422
    assert await pending_ids(app) == []


async def test_a_request_must_be_json(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/access-requests",
        content=f"telegram_id={STRANGER_TELEGRAM_ID}",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 415


@pytest.mark.settings(owner_telegram_id=OWNER_TELEGRAM_ID, access_requests_max_per_hour=2)
async def test_new_requests_are_capped_per_hour(
    client: httpx.AsyncClient, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    first = await ask(client, 1001)
    second = await ask(client, 1002)
    third = await ask(client, 1003)
    await run_jobs()

    assert [first.status_code, second.status_code, third.status_code] == [202, 202, 429]
    assert len(owner_alerts(fake_telegram)) == 2
