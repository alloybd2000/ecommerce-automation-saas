"""Destination channels in the portal: register, list, re-verify, remove (ticket 04)."""

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.identity import allowlist_telegram_user
from tests.conftest import BOT_TOKEN, OPERATOR_TELEGRAM_ID
from tests.fake_telegram import FakeTelegram
from tests.telegram_login import signed_login

OTHER_OPERATOR_TELEGRAM_ID = 222_222
DEALS_CHANNEL = -1001234567890


@dataclass
class Portal:
    """One operator's logged-in browser."""

    http: httpx.AsyncClient
    csrf_token: str

    async def register(self, channel: str) -> httpx.Response:
        return await self.http.post(
            "/api/channels", json={"channel": channel}, headers={"X-CSRF-Token": self.csrf_token}
        )

    async def channels(self) -> list[dict[str, Any]]:
        response = await self.http.get("/api/channels")
        response.raise_for_status()
        channels: list[dict[str, Any]] = response.json()
        return channels

    async def reverify(self, channel_id: str) -> httpx.Response:
        return await self.http.post(
            f"/api/channels/{channel_id}/verify", headers={"X-CSRF-Token": self.csrf_token}
        )

    async def remove(self, channel_id: str) -> httpx.Response:
        return await self.http.delete(
            f"/api/channels/{channel_id}", headers={"X-CSRF-Token": self.csrf_token}
        )


LogIn = Callable[[int], Awaitable[Portal]]


@pytest.fixture
async def log_in(app: FastAPI) -> AsyncIterator[LogIn]:
    """Allowlist a Telegram user and log them in to the portal in their own browser."""
    async with AsyncExitStack() as stack:

        async def _log_in(telegram_user_id: int) -> Portal:
            async with app.state.sessionmaker() as db:
                await allowlist_telegram_user(db, telegram_user_id)
            http = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="https://app.test"
                )
            )
            login = await http.post(
                "/api/auth/telegram",
                json=signed_login(
                    telegram_user_id, bot_token=BOT_TOKEN, auth_date=int(time.time())
                ),
            )
            login.raise_for_status()
            return Portal(http, login.json()["csrf_token"])

        yield _log_in


def deals_channel_administered_by(fake: FakeTelegram, *admins: int) -> None:
    """@deals, where the bot and `admins` are administrators who can post."""
    fake.add_channel(DEALS_CHANNEL, title="Daily Deals", username="deals")
    fake.set_member(DEALS_CHANNEL, fake.bot_id, "administrator")
    for admin in admins:
        fake.set_member(DEALS_CHANNEL, admin, "administrator")


async def test_operator_registers_a_channel_they_and_the_bot_administer(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")
    listed = await operator.channels()

    assert registered.status_code == 201
    assert [{k: c[k] for k in ("chat_id", "title", "username", "status")} for c in listed] == [
        {"chat_id": DEALS_CHANNEL, "title": "Daily Deals", "username": "deals", "status": "ok"}
    ]
    assert listed[0]["last_checked_at"]


@pytest.mark.parametrize(
    "bot_membership",
    [
        {"status": "left"},
        {"status": "member"},
        {"status": "administrator", "can_post_messages": False},
    ],
    ids=["not in the channel", "plain member", "admin without post rights"],
)
async def test_registration_is_refused_when_the_bot_cannot_post(
    log_in: LogIn, fake_telegram: FakeTelegram, bot_membership: dict[str, Any]
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.set_member(
        DEALS_CHANNEL,
        fake_telegram.bot_id,
        bot_membership["status"],
        can_post_messages=bot_membership.get("can_post_messages", True),
    )
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")

    assert registered.status_code == 422
    assert "bot" in registered.json()["detail"].lower()
    assert "admin" in registered.json()["detail"].lower()
    assert await operator.channels() == []


async def test_an_operator_cannot_register_a_channel_they_do_not_administer(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    # Operator 1's channel; the bot is an admin there because operator 1 added it.
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.set_member(DEALS_CHANNEL, OTHER_OPERATOR_TELEGRAM_ID, "member")
    await (await log_in(OPERATOR_TELEGRAM_ID)).register("@deals")
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    registered = await other.register("@deals")

    assert registered.status_code == 422
    assert "you" in registered.json()["detail"].lower()
    assert await other.channels() == []


async def test_an_admin_without_post_rights_cannot_register_the_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram)
    fake_telegram.set_member(
        DEALS_CHANNEL, OPERATOR_TELEGRAM_ID, "administrator", can_post_messages=False
    )
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")

    assert registered.status_code == 422
    assert await operator.channels() == []


async def test_the_channel_creator_can_register_it(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram)
    fake_telegram.set_member(DEALS_CHANNEL, OPERATOR_TELEGRAM_ID, "creator")
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register(str(DEALS_CHANNEL))

    assert registered.status_code == 201
    assert registered.json()["chat_id"] == DEALS_CHANNEL


async def test_registration_is_refused_when_the_channel_is_unreachable(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@no_such_channel")

    assert registered.status_code == 422
    assert "can't reach" in registered.json()["detail"].lower()
    assert await operator.channels() == []


async def test_registration_is_refused_when_the_bot_was_removed_from_the_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.set_member(DEALS_CHANNEL, fake_telegram.bot_id, "kicked")
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")

    assert registered.status_code == 422
    assert "can't reach" in registered.json()["detail"].lower()


async def test_when_telegram_does_not_answer_registration_asks_to_try_again(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.drop_next_connection("getChat")
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")

    assert registered.status_code == 502
    assert "try again" in registered.json()["detail"].lower()
    assert await operator.channels() == []


@pytest.mark.parametrize("typed", ["", "   ", "@", "deals channel", "@a/b", "12ab"])
async def test_something_that_is_not_a_username_or_chat_id_is_refused(
    log_in: LogIn, fake_telegram: FakeTelegram, typed: str
) -> None:
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register(typed)

    assert registered.status_code == 422
    assert "@username or chat id" in registered.json()["detail"].lower()
    assert fake_telegram.attempts("getChat") == 0


async def test_a_username_without_the_at_sign_is_accepted(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register(" deals ")

    assert registered.status_code == 201
    assert registered.json()["username"] == "deals"


async def test_registering_the_same_channel_twice_keeps_one(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.register("@deals")

    again = await operator.register(str(DEALS_CHANNEL))

    assert again.status_code == 409
    assert len(await operator.channels()) == 1


async def test_two_operators_who_both_administer_a_channel_can_each_register_it(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID, OTHER_OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    first = await operator.register("@deals")
    second = await other.register("@deals")

    assert (first.status_code, second.status_code) == (201, 201)


async def test_reverifying_shows_when_the_bot_lost_its_rights_and_when_they_are_back(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    fake_telegram.set_member(DEALS_CHANNEL, fake_telegram.bot_id, "member")
    demoted = await operator.reverify(registered["id"])
    listed_after_demotion = await operator.channels()
    fake_telegram.set_member(DEALS_CHANNEL, fake_telegram.bot_id, "administrator")
    restored = await operator.reverify(registered["id"])

    assert demoted.status_code == 200
    assert demoted.json()["status"] == "bot_not_admin"
    assert demoted.json()["last_checked_at"] > registered["last_checked_at"]
    assert [c["status"] for c in listed_after_demotion] == ["bot_not_admin"]
    assert restored.json()["status"] == "ok"


@pytest.mark.parametrize("what_happened", ["bot removed", "channel deleted"])
async def test_reverifying_a_channel_the_bot_can_no_longer_reach_marks_it_unreachable(
    log_in: LogIn, fake_telegram: FakeTelegram, what_happened: str
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    if what_happened == "bot removed":
        fake_telegram.set_member(DEALS_CHANNEL, fake_telegram.bot_id, "kicked")
    else:
        fake_telegram.delete_channel(DEALS_CHANNEL)
    reverified = await operator.reverify(registered["id"])

    assert reverified.json()["status"] == "unreachable"
    assert [c["status"] for c in await operator.channels()] == ["unreachable"]


async def test_reverifying_picks_up_a_new_title_and_username(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    fake_telegram.channels[DEALS_CHANNEL].title = "Mega Deals"
    fake_telegram.channels[DEALS_CHANNEL].username = "megadeals"
    reverified = (await operator.reverify(registered["id"])).json()

    assert (reverified["title"], reverified["username"]) == ("Mega Deals", "megadeals")


async def test_when_telegram_does_not_answer_reverifying_keeps_the_last_status(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    fake_telegram.fail_next("getChat", status=502, description="Bad Gateway")
    reverified = await operator.reverify(registered["id"])

    assert reverified.status_code == 502
    assert await operator.channels() == [registered]


async def test_operator_removes_a_channel(log_in: LogIn, fake_telegram: FakeTelegram) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    removed = await operator.remove(registered["id"])
    removed_again = await operator.remove(registered["id"])

    assert removed.status_code == 204
    assert removed_again.status_code == 404
    assert await operator.channels() == []


async def test_operators_cannot_see_reverify_or_remove_each_others_channels(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    others_list = await other.channels()
    reverified = await other.reverify(registered["id"])
    removed = await other.remove(registered["id"])

    assert others_list == []
    assert reverified.status_code == 404
    assert removed.status_code == 404
    assert await operator.channels() == [registered]


async def test_channel_changes_need_the_csrf_token(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    deals_channel_administered_by(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    registered = (await operator.register("@deals")).json()

    forged_register = await operator.http.post("/api/channels", json={"channel": "@deals"})
    forged_verify = await operator.http.post(f"/api/channels/{registered['id']}/verify")
    forged_remove = await operator.http.delete(f"/api/channels/{registered['id']}")

    assert [r.status_code for r in (forged_register, forged_verify, forged_remove)] == [403] * 3
    assert await operator.channels() == [registered]


async def test_channels_need_a_logged_in_operator(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/channels")

    assert response.status_code == 401


async def test_a_private_channel_the_bot_is_not_in_is_unreachable(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    fake_telegram.add_channel(DEALS_CHANNEL, title="Private Deals")
    fake_telegram.set_member(DEALS_CHANNEL, OPERATOR_TELEGRAM_ID, "creator")
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register(str(DEALS_CHANNEL))

    assert registered.status_code == 422
    assert "can't reach" in registered.json()["detail"].lower()


@pytest.mark.parametrize("chat_type", ["group", "supergroup", "private"])
async def test_only_channels_can_be_registered(
    log_in: LogIn, fake_telegram: FakeTelegram, chat_type: str
) -> None:
    fake_telegram.add_channel(DEALS_CHANNEL, title="Deals chat", username="deals", type=chat_type)
    fake_telegram.set_member(DEALS_CHANNEL, fake_telegram.bot_id, "administrator")
    fake_telegram.set_member(DEALS_CHANNEL, OPERATOR_TELEGRAM_ID, "creator")
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.register("@deals")

    assert registered.status_code == 422
    assert "not a channel" in registered.json()["detail"].lower()
