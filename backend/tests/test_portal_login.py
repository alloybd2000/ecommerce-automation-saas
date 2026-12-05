import json
import time

import httpx
from fastapi import FastAPI

from app.config import Settings
from app.identity import allowlist_telegram_user
from app.main import create_app
from tests.conftest import (
    BOT_TOKEN,
    OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    Allowlist,
    PortalLogin,
    RunJobs,
    Webhook,
    give_master_channel,
)
from tests.fake_telegram import FakeTelegram
from tests.telegram_login import signed_login
from tests.updates import forwarded_post


async def test_allowlisted_operator_logs_in_and_sees_their_name(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    login = await portal_login(OPERATOR_TELEGRAM_ID, first_name="Rahim", last_name="Uddin")
    me = await client.get("/api/me")

    assert login.status_code == 200
    assert me.status_code == 200
    assert me.json()["display_name"] == "Rahim Uddin"


async def test_without_logging_in_the_portal_api_is_unauthorised(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/api/me")

    assert response.status_code == 401


async def test_tampered_login_data_is_refused(
    allowlist: Allowlist, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    # Someone edits the signed data to claim the operator's Telegram ID.
    data = signed_login(STRANGER_TELEGRAM_ID, bot_token=BOT_TOKEN)
    data["id"] = OPERATOR_TELEGRAM_ID

    login = await client.post("/api/auth/telegram", json=data)
    me = await client.get("/api/me")

    assert login.status_code == 401
    assert me.status_code == 401


async def test_login_data_signed_for_another_bot_is_refused(
    allowlist: Allowlist, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    login = await client.post(
        "/api/auth/telegram",
        json=signed_login(OPERATOR_TELEGRAM_ID, bot_token="999:SOMEONE-ELSES-BOT"),
    )

    assert login.status_code == 401


async def test_stale_login_data_is_refused(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    two_hours_ago = int(time.time()) - 2 * 60 * 60

    login = await portal_login(OPERATOR_TELEGRAM_ID, auth_date=two_hours_ago)
    me = await client.get("/api/me")

    assert login.status_code == 401
    assert me.status_code == 401


async def test_telegram_account_not_on_the_allowlist_is_refused(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    login = await portal_login(STRANGER_TELEGRAM_ID)
    me = await client.get("/api/me")

    assert login.status_code == 403
    assert me.status_code == 401


async def test_logging_in_again_returns_the_same_operator(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    first = await portal_login(OPERATOR_TELEGRAM_ID)
    # A separate login a moment later: Telegram signs it with a later auth_date.
    second = await portal_login(OPERATOR_TELEGRAM_ID, auth_date=int(time.time()) + 1)

    assert first.json()["id"] == second.json()["id"]


async def test_after_logout_the_session_no_longer_works(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    login = await portal_login(OPERATOR_TELEGRAM_ID)
    old_cookie = client.cookies["session"]

    logout = await client.post(
        "/api/auth/logout", headers={"X-CSRF-Token": login.json()["csrf_token"]}
    )
    me = await client.get("/api/me")
    client.cookies.set("session", old_cookie)
    replayed = await client.get("/api/me")

    assert logout.status_code == 204
    assert me.status_code == 401
    assert replayed.status_code == 401


async def test_logout_without_the_csrf_token_is_refused(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    await portal_login(OPERATOR_TELEGRAM_ID)

    missing = await client.post("/api/auth/logout")
    wrong = await client.post("/api/auth/logout", headers={"X-CSRF-Token": "guess"})
    me = await client.get("/api/me")

    assert missing.status_code == 403
    assert wrong.status_code == 403
    assert me.status_code == 200


async def test_session_cookie_is_http_only_secure_and_outlives_the_browser(
    allowlist: Allowlist, portal_login: PortalLogin
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    login = await portal_login(OPERATOR_TELEGRAM_ID)

    cookie = login.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=2592000" in cookie  # 30 days


async def test_login_sent_as_a_plain_form_is_refused(
    allowlist: Allowlist, client: httpx.AsyncClient
) -> None:
    # A cross-site <form> can post text/plain without a CORS preflight; JSON cannot.
    await allowlist(OPERATOR_TELEGRAM_ID)
    body = json.dumps(signed_login(OPERATOR_TELEGRAM_ID, bot_token=BOT_TOKEN))

    login = await client.post(
        "/api/auth/telegram", content=body, headers={"Content-Type": "text/plain"}
    )
    me = await client.get("/api/me")

    assert login.status_code == 415
    assert me.status_code == 401


async def test_portal_login_links_the_operator_to_the_bot(
    app: FastAPI,
    allowlist: Allowlist,
    portal_login: PortalLogin,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Before login"))
    await run_jobs()
    await portal_login(OPERATOR_TELEGRAM_ID)
    await give_master_channel(app, OPERATOR_TELEGRAM_ID)
    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="After login"))
    await run_jobs()

    assert [c["text"] for c in fake_telegram.posts("sendMessage")] == ["After login"]


async def test_portal_learns_which_bot_to_log_in_with(
    settings: Settings, fake_telegram: FakeTelegram
) -> None:
    app = create_app(settings.model_copy(update={"telegram_bot_username": "deals_test_bot"}))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://app.test") as client:
            response = await client.get("/api/auth/config")

    assert response.json() == {
        "telegram_bot_username": "deals_test_bot",
        "telegram_bot_id": 123456,  # the part of BOT_TOKEN before the colon
    }


async def test_login_signed_exactly_as_telegram_signs_it_is_accepted(
    settings: Settings, fake_telegram: FakeTelegram
) -> None:
    # Signed independently with openssl (not this codebase), for bot token
    # "123456:TEST-TOKEN" and the check string
    # "auth_date=1700000000\nfirst_name=Rahim\nid=111111\nusername=rahim_deals".
    # auth_date is old, so this app accepts old logins.
    app = create_app(settings.model_copy(update={"telegram_login_max_age_seconds": 10**10}))
    async with app.router.lifespan_context(app):
        async with app.state.sessionmaker() as session:
            await allowlist_telegram_user(session, OPERATOR_TELEGRAM_ID)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://app.test") as client:
            login = await client.post(
                "/api/auth/telegram",
                json={
                    "id": 111111,
                    "first_name": "Rahim",
                    "username": "rahim_deals",
                    "auth_date": 1700000000,
                    "hash": "02821e396663ec639787a5375cae26ae4a67bcb10809e0d9146c3a4111b073c0",
                },
            )

    assert login.status_code == 200
    assert login.json()["display_name"] == "Rahim"


async def test_login_data_with_values_telegram_never_sends_is_refused(
    allowlist: Allowlist, portal_login: PortalLogin
) -> None:
    # Telegram's fields are strings and integers; anything else cannot be checked
    # against Telegram's own text form of the data.
    await allowlist(OPERATOR_TELEGRAM_ID)

    login = await portal_login(OPERATOR_TELEGRAM_ID, extra={"is_premium": True})

    assert login.status_code == 401


async def test_taking_an_operator_off_the_allowlist_ends_their_portal_session(
    allowlist: Allowlist,
    remove_allowlisted: Allowlist,
    portal_login: PortalLogin,
    client: httpx.AsyncClient,
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    await portal_login(OPERATOR_TELEGRAM_ID)

    await remove_allowlisted(OPERATOR_TELEGRAM_ID)
    me = await client.get("/api/me")

    assert me.status_code == 401


async def test_logout_with_a_session_that_has_already_ended_still_clears_the_cookie(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    login = await portal_login(OPERATOR_TELEGRAM_ID)
    old_cookie = client.cookies["session"]
    csrf = login.json()["csrf_token"]
    await client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})

    client.cookies.set("session", old_cookie)
    again = await client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})

    assert again.status_code == 204
    assert "session=" in again.headers["set-cookie"]
    assert "max-age=0" in again.headers["set-cookie"].lower()


async def test_a_new_telegram_name_shows_up_on_the_next_login(
    allowlist: Allowlist, portal_login: PortalLogin, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)

    await portal_login(OPERATOR_TELEGRAM_ID, first_name="Rahim")
    await portal_login(OPERATOR_TELEGRAM_ID, first_name="Rahim", last_name="Deals")
    me = await client.get("/api/me")

    assert me.json()["display_name"] == "Rahim Deals"


async def test_the_same_login_data_cannot_be_used_twice(
    app: FastAPI, allowlist: Allowlist, client: httpx.AsyncClient
) -> None:
    await allowlist(OPERATOR_TELEGRAM_ID)
    data = signed_login(OPERATOR_TELEGRAM_ID, bot_token=BOT_TOKEN)
    await client.post("/api/auth/telegram", json=data)

    # Someone who captured the data replays it from another browser.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://app.test") as attacker:
        replay = await attacker.post("/api/auth/telegram", json=data)
        attacker_me = await attacker.get("/api/me")

    assert replay.status_code == 401
    assert attacker_me.status_code == 401
