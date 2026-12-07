"""Listened posts reach the bot: a post with a merchant link in a listened channel is
forwarded by the operator's listener account to the bot and becomes a draft, as if they had
forwarded it themselves (sprint 2 ticket 04)."""

from typing import Any

import pytest

from app.listener.mtproto import ChatKind, LoginRefused, Refusal, TelegramUnreachable
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    Allowlist,
    LogIn,
    Portal,
    RunJobs,
    Webhook,
    master_channel_of,
)
from tests.fake_mtproto import FakeMtproto, FakePost
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.updates import forwarded_post

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")

PHONE = "+8801711000111"
OTHER_PHONE = "+8801711000222"
LISTENER_ID = 555_001
OTHER_LISTENER_ID = 555_002
DEALS_BD = -1001000000001
GADGET_DEALS = -1001000000002
DEAL_HUNTERS = -1001000000003

PRODUCT = "https://www.daraz.com.bd/products/air-fryer-i123456.html"


def daraz_post(message_id: int = 10, **fields: Any) -> FakePost:
    text = f"Air fryer deal {PRODUCT}"
    return FakePost(
        message_id,
        text=text,
        entities=[{"type": "url", "offset": 15, "length": len(PRODUCT)}],
        **fields,
    )


async def listening(
    log_in: LogIn,
    fake: FakeMtproto,
    *,
    operator: int = OPERATOR_TELEGRAM_ID,
    phone: str = PHONE,
    account_id: int = LISTENER_ID,
    channels: tuple[int, ...] = (DEALS_BD,),
) -> Portal:
    """An operator whose listener account is in Deals BD, Gadget Deals and the Deal
    Hunters group, listening to `channels`."""
    fake.add_account(phone, account_id, "Listener")
    fake.join(phone, DEALS_BD, "Deals BD", username="dealsbd")
    fake.join(phone, GADGET_DEALS, "Gadget Deals")
    fake.join(phone, DEAL_HUNTERS, "Deal Hunters", kind=ChatKind.GROUP)
    portal = await log_in(operator)
    await portal.listener_step("login", phone=phone)
    connected = await portal.listener_step("login/code", code=fake.code_for(phone))
    assert connected.json()["status"] == "active", connected.text
    for chat_id in channels:
        switched = await portal.set_listened_channel(chat_id, listening=True)
        assert switched.status_code == 200, switched.text
    await fake.wait_listening(phone)
    return portal


async def deliver(fake: FakeMtproto, send_update: Webhook, run_jobs: RunJobs) -> None:
    """Telegram delivers the listener's forwards to the bot, which works on them."""
    for forward in fake.undelivered():
        for update in fake.bot_updates(forward):
            response = await send_update(update)
            assert response.status_code == 200
    await run_jobs()


def summaries_to(fake: FakeTelegram, chat_id: int) -> list[SentRequest]:
    return [s for s in fake.review_summaries() if s.payload["chat_id"] == chat_id]


async def test_a_daraz_post_in_a_listened_channel_becomes_a_draft_from_that_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    operator = await listening(log_in, fake_mtproto)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    [forward] = fake_mtproto.forwards
    await deliver(fake_mtproto, send_update, run_jobs)

    assert forward.to == "helper_test_bot"
    [summary] = fake_telegram.review_summaries()
    # The post and review go to the operator's master channel.
    assert summary.payload["chat_id"] == master_channel_of(OPERATOR_TELEGRAM_ID)
    assert "From Deals BD" in summary.payload["text"]
    previews = [p for p in fake_telegram.posts("sendMessage") if PRODUCT in (p.get("text") or "")]
    assert previews and previews[0]["chat_id"] == master_channel_of(OPERATOR_TELEGRAM_ID)
    # The listener's forward is gone from its chat with the bot.
    assert fake_mtproto.deleted_own == [("helper_test_bot", forward.forwarded_ids[0])]
    assert (await operator.listener())["last_post_at"]


async def test_posts_in_channels_not_listened_to_are_left_alone(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(GADGET_DEALS, daraz_post())

    assert fake_mtproto.forwards == []


async def test_posts_without_a_merchant_link_are_left_alone(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    other_shop = "https://example.com/deal"

    await fake_mtproto.post(
        DEALS_BD,
        FakePost(11, text="Good morning!"),
    )
    await fake_mtproto.post(
        DEALS_BD,
        FakePost(
            12,
            text="Sale",
            entities=[{"type": "text_link", "offset": 0, "length": 4, "url": other_shop}],
        ),
    )

    assert fake_mtproto.forwards == []


@pytest.mark.parametrize("by", ["sender", "via"])
async def test_the_bots_own_posts_are_left_alone(
    log_in: LogIn, fake_mtproto: FakeMtproto, fake_telegram: FakeTelegram, by: str
) -> None:
    await listening(log_in, fake_mtproto, channels=(DEAL_HUNTERS,))
    bot = fake_telegram.bot_id

    post = daraz_post(sender_id=bot) if by == "sender" else daraz_post(via_bot_id=bot)
    await fake_mtproto.post(DEAL_HUNTERS, post)

    assert fake_mtproto.forwards == []


async def test_links_in_buttons_and_behind_text_count(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(
        DEALS_BD, FakePost(13, text="Deal", buttons=[[{"text": "Buy", "url": PRODUCT}]])
    )
    await fake_mtproto.post(
        DEALS_BD,
        FakePost(
            14,
            text="Deal",
            entities=[{"type": "text_link", "offset": 0, "length": 4, "url": PRODUCT}],
        ),
    )

    assert len(fake_mtproto.forwards) == 2


async def test_an_album_with_a_daraz_link_in_one_part_becomes_one_draft(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(
        DEALS_BD,
        daraz_post(20, photo="photo-a"),
        FakePost(21, photo="photo-b"),
        FakePost(22, photo="photo-c"),
    )
    [forward] = fake_mtproto.forwards
    await deliver(fake_mtproto, send_update, run_jobs)

    assert [p.message_id for p in forward.posts] == [20, 21, 22]
    [summary] = fake_telegram.review_summaries()
    assert "From Deals BD" in summary.payload["text"]
    [album] = fake_telegram.calls("sendMediaGroup")
    assert len(album["media"]) == 3
    assert sorted(m for _, m in fake_mtproto.deleted_own) == sorted(forward.forwarded_ids)


async def test_a_group_post_is_matched_to_its_listened_group(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto, channels=(DEAL_HUNTERS,))

    await fake_mtproto.post(DEAL_HUNTERS, daraz_post(30, sender_id=4242))
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert "From Deal Hunters" in summary.payload["text"]


async def test_with_their_own_account_listening_a_hand_forward_is_still_manual(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    # The operator connected their personal account: forwards come from the same user.
    await listening(log_in, fake_mtproto, account_id=OPERATOR_TELEGRAM_ID)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)
    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"By hand {PRODUCT}"))
    await run_jobs()

    listened, by_hand = summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))
    assert "From Deals BD" in listened.payload["text"]
    assert "From " not in by_hand.payload["text"]


async def test_another_operators_listener_never_makes_drafts_for_this_operator(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    await listening(
        log_in,
        fake_mtproto,
        operator=OTHER_OPERATOR_TELEGRAM_ID,
        phone=OTHER_PHONE,
        account_id=OTHER_LISTENER_ID,
    )

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID)) == []
    assert len(summaries_to(fake_telegram, master_channel_of(OTHER_OPERATOR_TELEGRAM_ID))) == 1


async def test_two_operators_listening_to_one_channel_each_get_a_draft(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    await listening(
        log_in,
        fake_mtproto,
        operator=OTHER_OPERATOR_TELEGRAM_ID,
        phone=OTHER_PHONE,
        account_id=OTHER_LISTENER_ID,
    )

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await deliver(fake_mtproto, send_update, run_jobs)

    assert len(fake_mtproto.forwards) == 2
    assert len(summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))) == 1
    assert len(summaries_to(fake_telegram, master_channel_of(OTHER_OPERATOR_TELEGRAM_ID))) == 1


async def test_switching_a_channel_off_stops_its_posts(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    operator = await listening(log_in, fake_mtproto)

    await operator.set_listened_channel(DEALS_BD, listening=False)
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert fake_mtproto.forwards == []


async def test_a_short_flood_wait_is_waited_out(log_in: LogIn, fake_mtproto: FakeMtproto) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=0))

    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert len(fake_mtproto.forwards) == 1


@pytest.mark.settings(listener_flood_wait_max_seconds=60)
async def test_during_a_long_flood_wait_the_post_is_not_forwarded(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.FLOOD_WAIT, wait_seconds=61))

    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert fake_mtproto.forwards == []


async def test_the_same_post_heard_twice_is_forwarded_once(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert len(fake_mtproto.forwards) == 1


async def test_disconnecting_stops_listening(log_in: LogIn, fake_mtproto: FakeMtproto) -> None:
    operator = await listening(log_in, fake_mtproto)

    await operator.disconnect_listener()
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert fake_mtproto.forwards == []
    assert not fake_mtproto.listening(PHONE)


async def test_forwarding_the_same_post_by_hand_later_is_still_manual(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    # Their own account listens, and they forward the very post it picked up.
    await listening(log_in, fake_mtproto, account_id=OPERATOR_TELEGRAM_ID)
    await fake_mtproto.post(DEALS_BD, daraz_post(40))
    await deliver(fake_mtproto, send_update, run_jobs)

    await send_update(
        forwarded_post(
            OPERATOR_TELEGRAM_ID,
            text=f"Again {PRODUCT}",
            forward_origin={
                "type": "channel",
                "chat": {"id": DEALS_BD, "type": "channel", "title": "Deals BD"},
                "message_id": 40,
                "date": 1764300000,
            },
        )
    )
    await run_jobs()

    listened, by_hand = summaries_to(fake_telegram, master_channel_of(OPERATOR_TELEGRAM_ID))
    assert "From Deals BD" in listened.payload["text"]
    assert "From " not in by_hand.payload["text"]


async def test_the_copy_is_deleted_even_when_the_bot_hears_of_it_first(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)

    async def telegram_is_quick() -> None:
        # The bot stores the forward, and its jobs run, before the listener hears back.
        await deliver(fake_mtproto, send_update, run_jobs)

    fake_mtproto.during_forward = telegram_is_quick
    await fake_mtproto.post(DEALS_BD, daraz_post())
    fake_mtproto.during_forward = None
    await run_jobs()

    [forward] = fake_mtproto.forwards
    assert fake_mtproto.deleted_own == [("helper_test_bot", forward.forwarded_ids[0])]


async def test_a_post_that_failed_to_forward_is_forwarded_when_heard_again(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(LoginRefused(Refusal.OTHER, detail="CHAT_WRITE"))

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert len(fake_mtproto.forwards) == 1


async def test_a_post_whose_forward_could_not_reach_telegram_is_forwarded_when_heard_again(
    log_in: LogIn, fake_mtproto: FakeMtproto
) -> None:
    await listening(log_in, fake_mtproto)
    fake_mtproto.next_forward_refusals.append(TelegramUnreachable("connection lost"))

    await fake_mtproto.post(DEALS_BD, daraz_post())
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert len(fake_mtproto.forwards) == 1


async def test_an_operator_no_longer_allowed_is_not_listened_for(
    log_in: LogIn, fake_mtproto: FakeMtproto, remove_allowlisted: Allowlist
) -> None:
    await listening(log_in, fake_mtproto)

    await remove_allowlisted(OPERATOR_TELEGRAM_ID)
    await fake_mtproto.post(DEALS_BD, daraz_post())

    assert fake_mtproto.forwards == []


# Posts that are themselves forwards: the bot sees the first origin, not the listened chat.
DARAZ_OFFERS = -1009000000001


def from_daraz_offers(message_id: int) -> dict[str, Any]:
    return {
        "type": "channel",
        "chat": {"id": DARAZ_OFFERS, "type": "channel", "title": "Daraz Offers"},
        "message_id": message_id,
        "date": 1764200000 + message_id,
    }


async def test_a_listened_channels_repost_of_another_channel_is_from_the_listened_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(DEALS_BD, daraz_post(40, forward_origin=from_daraz_offers(7)))
    [forward] = fake_mtproto.forwards
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert "From Deals BD" in summary.payload["text"]
    assert fake_mtproto.deleted_own == [("helper_test_bot", forward.forwarded_ids[0])]


async def test_a_reposted_album_is_from_the_listened_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)

    await fake_mtproto.post(
        DEALS_BD,
        daraz_post(50, photo="photo-a", forward_origin=from_daraz_offers(8)),
        FakePost(51, photo="photo-b", forward_origin=from_daraz_offers(9)),
    )
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert "From Deals BD" in summary.payload["text"]


async def test_a_repost_of_a_person_is_from_the_listened_channel(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto)
    origin = {"type": "hidden_user", "sender_user_name": "Deal Bot", "date": 1764100000}

    await fake_mtproto.post(DEALS_BD, daraz_post(60, forward_origin=origin))
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert "From Deals BD" in summary.payload["text"]


async def test_a_groups_repost_of_a_channel_is_from_the_listened_group(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await listening(log_in, fake_mtproto, channels=(DEAL_HUNTERS,))

    await fake_mtproto.post(
        DEAL_HUNTERS, daraz_post(70, sender_id=4242, forward_origin=from_daraz_offers(11))
    )
    await deliver(fake_mtproto, send_update, run_jobs)

    [summary] = fake_telegram.review_summaries()
    assert "From Deal Hunters" in summary.payload["text"]


async def test_a_listener_forward_matching_no_pickup_is_logged(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    send_update: Webhook,
    run_jobs: RunJobs,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await listening(log_in, fake_mtproto)

    await send_update(forwarded_post(LISTENER_ID, text=f"Unknown {PRODUCT}"))
    await run_jobs()

    assert "listener forward matched no pickup" in caplog.text
