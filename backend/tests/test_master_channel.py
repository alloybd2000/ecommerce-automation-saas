"""The operator's master channel in the portal: register, replace, re-verify, remove, and
kept apart from destination and listened channels (master channel ticket 02)."""

import httpx
import pytest

from tests.conftest import OPERATOR_TELEGRAM_ID, OTHER_OPERATOR_TELEGRAM_ID, LogIn
from tests.fake_mtproto import FakeMtproto
from tests.fake_telegram import FakeTelegram
from tests.test_listened_channels import PHONE, by_id, connected, listed, source_channels

pytestmark = pytest.mark.without_master_channel

STAGING = -1001555000001
OTHER_STAGING = -1001555000002
DEALS_CHANNEL = -1001234567890


def a_channel(
    fake: FakeTelegram,
    chat_id: int,
    title: str,
    username: str | None,
    *admins: int,
) -> None:
    """A channel where the bot and `admins` are administrators who can post."""
    fake.add_channel(chat_id, title=title, username=username)
    fake.set_member(chat_id, fake.bot_id, "administrator")
    for admin in admins:
        fake.set_member(chat_id, admin, "administrator")


def staging_channel(fake: FakeTelegram, *admins: int) -> None:
    """A private channel (no username), as a master channel should be."""
    a_channel(fake, STAGING, "Deals Staging", None, *admins)


async def test_without_one_the_operator_has_no_master_channel(log_in: LogIn) -> None:
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    assert await operator.master_channel() is None


async def test_operator_registers_a_private_channel_as_their_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.set_master_channel(str(STAGING))
    master = await operator.master_channel()

    assert registered.status_code == 200, registered.text
    assert registered.json()["master_channel"] == master
    assert master is not None
    assert {k: master[k] for k in ("chat_id", "title", "username", "status")} == {
        "chat_id": STAGING,
        "title": "Deals Staging",
        "username": None,
        "status": "ok",
    }
    assert master["last_checked_at"]


async def test_registration_is_refused_when_the_bot_cannot_post(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.set_member(
        STAGING, fake_telegram.bot_id, "administrator", can_post_messages=False
    )
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.set_master_channel(str(STAGING))

    assert registered.status_code == 422
    assert "bot" in registered.json()["detail"].lower()
    assert await operator.master_channel() is None


@pytest.mark.parametrize("typed", ["@dealsstaging", str(STAGING)])
async def test_a_public_channel_cannot_be_the_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram, typed: str
) -> None:
    a_channel(fake_telegram, STAGING, "Deals Staging", "dealsstaging", OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)

    registered = await operator.set_master_channel(typed)

    assert registered.status_code == 422
    assert "private" in registered.json()["detail"]
    assert await operator.master_channel() is None


async def test_an_operator_cannot_register_a_channel_they_do_not_administer(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    fake_telegram.set_member(STAGING, OTHER_OPERATOR_TELEGRAM_ID, "member")
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    registered = await other.set_master_channel(str(STAGING))

    assert registered.status_code == 422
    assert "you" in registered.json()["detail"].lower()
    assert await other.master_channel() is None


async def test_a_destination_channel_cannot_be_the_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    a_channel(fake_telegram, DEALS_CHANNEL, "Daily Deals", "deals", OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    assert (await operator.register("@deals")).status_code == 201

    registered = await operator.set_master_channel("@deals")

    assert registered.status_code == 422
    assert "destination" in registered.json()["detail"]
    assert await operator.master_channel() is None


async def test_the_master_channel_cannot_be_a_destination_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    registered = await operator.register(str(STAGING))

    assert registered.status_code == 422
    assert "master channel" in registered.json()["detail"]
    assert await operator.channels() == []


async def test_another_operators_master_channel_can_be_my_destination_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID, OTHER_OPERATOR_TELEGRAM_ID)
    await (await log_in(OPERATOR_TELEGRAM_ID)).set_master_channel(str(STAGING))
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)

    registered = await other.register(str(STAGING))

    assert registered.status_code == 201


async def test_registering_another_channel_replaces_the_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    a_channel(fake_telegram, OTHER_STAGING, "New Staging", None, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    replaced = await operator.set_master_channel(str(OTHER_STAGING))
    master = await operator.master_channel()

    assert replaced.status_code == 200
    assert master is not None
    assert (master["chat_id"], master["title"]) == (OTHER_STAGING, "New Staging")


async def test_a_refused_replacement_keeps_the_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    replaced = await operator.set_master_channel("@nosuchchannel")
    master = await operator.master_channel()

    assert replaced.status_code == 422
    assert master is not None
    assert master["chat_id"] == STAGING


async def test_reverifying_shows_when_the_bot_lost_its_rights_and_when_they_are_back(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    fake_telegram.set_member(STAGING, fake_telegram.bot_id, "member")
    demoted = await operator.reverify_master_channel()
    fake_telegram.set_member(STAGING, fake_telegram.bot_id, "kicked")
    removed = await operator.reverify_master_channel()
    fake_telegram.set_member(STAGING, fake_telegram.bot_id, "administrator")
    fake_telegram.channels[STAGING].title = "Staging 2"
    restored = await operator.reverify_master_channel()

    assert demoted.json()["master_channel"]["status"] == "bot_not_admin"
    assert removed.json()["master_channel"]["status"] == "unreachable"
    assert restored.json()["master_channel"]["status"] == "ok"
    assert restored.json()["master_channel"]["title"] == "Staging 2"


async def test_reverifying_shows_when_the_master_channel_was_made_public_and_private_again(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    fake_telegram.channels[STAGING].username = "dealsstaging"
    made_public = await operator.reverify_master_channel()
    fake_telegram.channels[STAGING].username = None
    private_again = await operator.reverify_master_channel()

    assert made_public.json()["master_channel"]["status"] == "public"
    assert made_public.json()["master_channel"]["username"] == "dealsstaging"
    assert private_again.json()["master_channel"]["status"] == "ok"
    assert private_again.json()["master_channel"]["username"] is None


async def test_when_telegram_does_not_answer_nothing_changes(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    fake_telegram.fail_next("getChat", status=502, description="Bad Gateway")
    unanswered = await operator.set_master_channel(str(STAGING))
    await operator.set_master_channel(str(STAGING))
    before = await operator.master_channel()

    fake_telegram.fail_next("getChat", status=502, description="Bad Gateway")
    reverified = await operator.reverify_master_channel()

    assert unanswered.status_code == 502
    assert reverified.status_code == 502
    assert await operator.master_channel() == before


async def test_operator_removes_their_master_channel(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    removed = await operator.remove_master_channel()
    removed_again = await operator.remove_master_channel()
    reverified = await operator.reverify_master_channel()

    assert removed.status_code == 204
    assert removed_again.status_code == 404
    assert reverified.status_code == 404
    assert await operator.master_channel() is None


async def test_operators_have_their_own_master_channels(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    a_channel(fake_telegram, OTHER_STAGING, "Other Staging", None, OTHER_OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    other = await log_in(OTHER_OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    others_before = await other.master_channel()
    removed = await other.remove_master_channel()
    await other.set_master_channel(str(OTHER_STAGING))
    mine, theirs = await operator.master_channel(), await other.master_channel()

    assert others_before is None
    assert removed.status_code == 404
    assert mine is not None and theirs is not None
    assert (mine["chat_id"], theirs["chat_id"]) == (STAGING, OTHER_STAGING)


async def test_master_channel_changes_need_the_csrf_token(
    log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))

    registered = await operator.http.put("/api/master-channel", json={"channel": str(STAGING)})
    reverified = await operator.http.post("/api/master-channel/verify")
    removed = await operator.http.delete("/api/master-channel")

    assert {registered.status_code, reverified.status_code, removed.status_code} == {403}
    assert await operator.master_channel() is not None


async def test_the_master_channel_needs_a_logged_in_operator(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/master-channel")).status_code == 401


async def test_the_master_channel_is_not_offered_for_listening(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram
) -> None:
    operator = await connected(log_in, fake_mtproto)
    source_channels(fake_mtproto)
    fake_mtproto.join(PHONE, STAGING, "Deals Staging")
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    registered = await operator.set_master_channel(str(STAGING))
    assert registered.status_code == 200, registered.text

    channels = by_id(await listed(operator))
    switched = await operator.set_listened_channel(STAGING, listening=True)

    assert STAGING not in channels
    assert switched.status_code == 409
    assert "master channel" in switched.json()["detail"]


async def test_a_listened_channel_cannot_become_the_master_channel_until_listening_is_off(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram
) -> None:
    operator = await connected(log_in, fake_mtproto)
    fake_mtproto.join(PHONE, STAGING, "Deals Staging")
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    await operator.set_listened_channel(STAGING, listening=True)

    while_listened = await operator.set_master_channel(str(STAGING))
    await operator.set_listened_channel(STAGING, listening=False)
    once_off = await operator.set_master_channel(str(STAGING))

    assert while_listened.status_code == 422
    assert "listening" in while_listened.json()["detail"].lower()
    assert once_off.status_code == 200


async def test_health_lists_each_operators_master_channel(
    client: httpx.AsyncClient, log_in: LogIn, fake_telegram: FakeTelegram
) -> None:
    staging_channel(fake_telegram, OPERATOR_TELEGRAM_ID)
    operator = await log_in(OPERATOR_TELEGRAM_ID)
    await log_in(OTHER_OPERATOR_TELEGRAM_ID)
    await operator.set_master_channel(str(STAGING))
    fake_telegram.set_member(STAGING, fake_telegram.bot_id, "member")
    await operator.reverify_master_channel()

    health = (await client.get("/health")).json()

    assert [m["status"] for m in health["master_channels"]] == ["bot_not_admin"]
    assert health["master_channels"][0]["last_checked_at"]
