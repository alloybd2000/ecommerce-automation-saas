"""Duplicates (ADR-0008, `.scratch/duplicates/` tickets 01 and 02): a post picked up from
a listened channel with the same set of product keys as a post from within the operator's
duplicate window (24 hours unless they change it) is posted in the master channel but
never auto-publishes, and its review summary names the earlier post and what happened to
it. Posts forwarded by hand are never Duplicates."""

import asyncio
import re

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text

from app import duplicates
from app.links.content import Location, LocationKind
from app.links.pipeline import LinkResult, LinkStatus
from app.models import Draft, RememberedPost
from tests.conftest import OPERATOR_TELEGRAM_ID, TICK_SECRET, LogIn, Portal, RunJobs, Webhook
from tests.fake_daraz import FakeDaraz
from tests.fake_mtproto import FakeMtproto, FakePost
from tests.fake_telegram import FakeTelegram
from tests.review_helpers import buttons, press
from tests.test_auto_publish import DESTINATIONS, published_to, with_destinations
from tests.test_daraz_expiry import SESSION, connect
from tests.test_listened_posts import DEALS_BD, GADGET_DEALS, deliver, listening
from tests.updates import entity, forwarded_post

pytestmark = pytest.mark.settings(telegram_bot_username="helper_test_bot")

AIR_FRYER = "https://www.daraz.com.bd/products/air-fryer-i123456.html"
KETTLE = "https://www.daraz.com.bd/products/kettle-i222333.html"
PAN = "https://www.daraz.com.bd/products/pan-i333444.html"
LAMP = "https://www.daraz.com.bd/products/lamp-i444555.html"
# A Daraz page that is not a product: its link stays unresolved, with no product key.
STORE = "https://www.daraz.com.bd/shop/walton-official-store/"


def deal(message_id: int, text: str, *urls: str) -> FakePost:
    """A post in a channel: `text`, then its links."""
    full = " ".join([text, *urls])
    return FakePost(message_id, text=full, entities=[entity("url", full, url) for url in urls])


def hand_forward(text: str, *urls: str) -> dict[str, object]:
    full = " ".join([text, *urls])
    return forwarded_post(
        OPERATOR_TELEGRAM_ID, text=full, entities=[entity("url", full, url) for url in urls]
    )


async def two_channels(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    *,
    deals_bd: str = "auto_when_clean",
    gadget_deals: str = "auto_when_clean",
) -> Portal:
    """Listening to Deals BD and Gadget Deals, each in its approval mode, with Daraz
    connected and three destinations."""
    portal = await listening(log_in, fake_mtproto, channels=(DEALS_BD, GADGET_DEALS))
    await with_destinations(portal, fake_telegram)
    await connect(portal, fake_daraz, SESSION)
    for chat_id, mode in ((DEALS_BD, deals_bd), (GADGET_DEALS, gadget_deals)):
        changed = await portal.set_listened_channel(chat_id, approval_mode=mode)
        assert changed.status_code == 200, changed.text
    return portal


def auto_published(fake: FakeTelegram) -> int:
    return len(published_to(fake)) // len(DESTINATIONS)


async def set_window(portal: Portal, hours: int | None) -> httpx.Response:
    return await portal.http.put(
        "/api/publishing-settings",
        json={"duplicate_window_hours": hours},
        headers={"X-CSRF-Token": portal.csrf_token},
    )


async def hours_pass(app: FastAPI, hours: int) -> None:
    """Every remembered post arrived (and was decided) `hours` earlier than it did."""
    async with app.state.sessionmaker() as db:
        await db.execute(
            text(
                "UPDATE remembered_posts SET arrived_at = arrived_at - make_interval(hours => :h),"
                " decided_at = decided_at - make_interval(hours => :h)"
            ),
            {"h": hours},
        )
        await db.commit()


def notes(fake: FakeTelegram) -> list[str]:
    """The duplicate note of each review summary that has one (its first line)."""
    firsts = [s.payload["text"].split("\n")[0] for s in fake.review_summaries()]
    return [line for line in firsts if line.startswith("Same products as")]


async def test_the_same_product_from_a_second_channel_waits_with_a_note(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)

    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    # Other words, and another affiliate's tracking on the link.
    await fake_mtproto.post(
        GADGET_DEALS, deal(20, "🔥 Fryer, today only!", f"{AIR_FRYER}?laz_trackid=2:mm_1&spm=x")
    )
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 1
    [summary] = fake_telegram.review_summaries()
    lines = summary.payload["text"].split("\n")
    assert re.fullmatch(r"Same products as a post from Deals BD, published at \d\d:\d\d", lines[0])
    assert lines[1] == "From Gadget Deals"
    assert buttons(summary) == ["Publish now", "Reject"]


async def test_products_are_compared_as_a_set(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Kitchen picks", AIR_FRYER, KETTLE, PAN))
    await deliver(fake_mtproto, send_update, run_jobs)

    # One of its products alone, and the same with one more: other posts.
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer", AIR_FRYER))
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Picks", AIR_FRYER, KETTLE, PAN, LAMP))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 3
    assert notes(fake_telegram) == []

    # In another order, with one linked twice: the same set.
    await fake_mtproto.post(GADGET_DEALS, deal(22, "Top three", PAN, AIR_FRYER, KETTLE, PAN))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 3
    assert len(notes(fake_telegram)) == 1


async def test_a_channel_repeating_its_own_post_is_a_duplicate_in_manual_mode_too(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz, deals_bd="manual")

    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(DEALS_BD, deal(11, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    first, second = fake_telegram.review_summaries()
    assert not first.payload["text"].startswith("Same products")
    [note] = notes(fake_telegram)
    assert re.fullmatch(r"Same products as a post from Deals BD, waiting since \d\d:\d\d", note)
    assert second.payload["text"].startswith(note)


async def test_a_listened_copy_of_a_hand_forward_is_a_duplicate_but_not_the_reverse(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)

    # Forwarded by hand (Manual, the default), then picked up.
    await send_update(hand_forward("My pick", AIR_FRYER))
    await run_jobs()
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 0
    [note] = notes(fake_telegram)
    assert re.fullmatch(r"Same products as your forward, waiting since \d\d:\d\d", note)

    # Picked up, then forwarded by hand: a deliberate repost.
    await fake_mtproto.post(DEALS_BD, deal(11, "Kettle deal", KETTLE))
    await deliver(fake_mtproto, send_update, run_jobs)
    await send_update(hand_forward("Kettle again", KETTLE))
    await run_jobs()

    assert auto_published(fake_telegram) == 1
    assert len(notes(fake_telegram)) == 1


async def test_a_rejected_post_still_counts_and_the_note_says_so(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz, deals_bd="manual")
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    [summary] = fake_telegram.review_summaries()
    await press(send_update, summary, "Reject", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 0
    [note] = notes(fake_telegram)
    assert re.fullmatch(r"Same products as a post from Deals BD, rejected at \d\d:\d\d", note)


def break_destinations(fake: FakeTelegram, *, broken: bool) -> None:
    for chat_id in DESTINATIONS:
        fake.set_member(chat_id, fake.bot_id, "left" if broken else "administrator")


async def test_a_post_whose_publishing_failed_does_not_count(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    break_destinations(fake_telegram, broken=True)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 0

    break_destinations(fake_telegram, broken=False)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 1
    assert notes(fake_telegram) == []


async def test_after_a_failed_copy_the_published_post_before_it_still_counts(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    # The copy waits; the operator publishes it, and every channel refuses.
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    [copy] = fake_telegram.review_summaries()
    break_destinations(fake_telegram, broken=True)
    await press(send_update, copy, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()
    break_destinations(fake_telegram, broken=False)

    await fake_mtproto.post(GADGET_DEALS, deal(21, "Fryer, again", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 1
    assert len(notes(fake_telegram)) == 2
    assert re.fullmatch(
        r"Same products as a post from Deals BD, published at \d\d:\d\d", notes(fake_telegram)[1]
    )


async def test_posts_without_a_product_are_never_duplicates_and_unresolved_links_are_ignored(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
    app: FastAPI,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)

    # A store page names no product: nothing to compare, nothing remembered.
    await fake_mtproto.post(DEALS_BD, deal(10, "Walton week", STORE))
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Walton week!", STORE))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 2
    async with app.state.sessionmaker() as db:
        assert await db.scalar(select(func.count()).select_from(RememberedPost)) == 0

    # A product beside the store page is compared on the product.
    await fake_mtproto.post(DEALS_BD, deal(11, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Fryer, in Walton week", AIR_FRYER, STORE))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 3
    assert len(notes(fake_telegram)) == 1


async def test_of_two_copies_arriving_together_exactly_one_is_the_first(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    app: FastAPI,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    # Both are drafts, and no job has worked on either.
    for forward in fake_mtproto.undelivered():
        for update in fake_mtproto.bot_updates(forward):
            await send_update(update)
    links = [
        LinkResult(Location(LocationKind.TEXT), AIR_FRYER, LinkStatus.PENDING, product_key="p:1")
    ]
    sessionmaker = app.state.sessionmaker

    async with sessionmaker() as one, sessionmaker() as other:
        first_id, second_id = await one.scalars(select(Draft.id).order_by(Draft.created_at))
        first = await one.get(Draft, first_id, with_for_update=True)
        await duplicates.spot(one, first, links)

        async def the_other_draft() -> bool:
            second = await other.get(Draft, second_id, with_for_update=True)
            await duplicates.spot(other, second, links)
            duplicate = bool(second.duplicate)
            await other.commit()
            return duplicate

        # The first has remembered its products, not yet committed: the second waits.
        meanwhile = asyncio.ensure_future(the_other_draft())
        await asyncio.sleep(0.3)
        assert not meanwhile.done()
        assert not first.duplicate
        await one.commit()
        assert await meanwhile


async def test_past_the_window_a_copy_is_not_a_duplicate(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
    app: FastAPI,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    await hours_pass(app, 23)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Kettle deal", KETTLE))
    await fake_mtproto.post(DEALS_BD, deal(11, "Kettle deal", KETTLE))
    await deliver(fake_mtproto, send_update, run_jobs)
    await hours_pass(app, 2)
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    # The fryer came back after 25 hours; the kettle's copy came at once.
    assert auto_published(fake_telegram) == 3
    [note] = notes(fake_telegram)
    assert "from Gadget Deals" in note


async def test_each_copy_starts_the_window_again(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
    app: FastAPI,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await hours_pass(app, 20)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    # 30 hours after the first post, 10 after its copy.
    await hours_pass(app, 10)
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Fryer, last call", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 1
    first_copy, second_copy = notes(fake_telegram)
    # Decided the day before, or today, depending on when the test runs: the time alone,
    # or with its date.
    assert re.fullmatch(
        r"Same products as a post from Deals BD, published at (\d+ \w{3}, )?\d\d:\d\d", first_copy
    )
    assert "from Gadget Deals, waiting since" in second_copy


async def test_the_operator_sets_the_window_in_hours(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
    app: FastAPI,
) -> None:
    portal = await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    assert (await set_window(portal, 1)).json()["duplicate_window_hours"] == 1
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    await hours_pass(app, 2)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 2
    assert notes(fake_telegram) == []


async def test_with_the_window_off_nothing_is_checked_but_posts_are_still_remembered(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    assert (await set_window(portal, None)).json()["duplicate_window_hours"] is None
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 2
    assert notes(fake_telegram) == []

    # Switched on: a copy of a post that arrived while it was off is a Duplicate.
    await set_window(portal, 24)
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Fryer, again", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    assert auto_published(fake_telegram) == 2
    assert len(notes(fake_telegram)) == 1


async def test_changing_the_window_leaves_a_waiting_duplicate_as_it_is(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)

    await set_window(portal, None)
    await run_jobs()

    assert auto_published(fake_telegram) == 1
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["text"].startswith("Same products as")
    assert buttons(summary) == ["Publish now", "Reject"]


async def test_the_window_defaults_to_24_hours_and_takes_1_to_168_or_off(log_in: LogIn) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)

    settings = (await portal.http.get("/api/publishing-settings")).json()
    assert settings["duplicate_window_hours"] == 24

    assert (await set_window(portal, 0)).status_code == 422
    assert (await set_window(portal, 169)).status_code == 422
    assert (await set_window(portal, 168)).json()["duplicate_window_hours"] == 168
    # Another setting saved without it: the window is unchanged.
    other = await portal.http.put(
        "/api/publishing-settings",
        json={"catch_up_minutes": 45},
        headers={"X-CSRF-Token": portal.csrf_token},
    )
    assert other.json()["duplicate_window_hours"] == 168


async def test_a_duplicate_takes_no_slot_of_the_auto_publish_limit(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
) -> None:
    portal = await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    limited = await portal.http.put(
        "/api/publishing-settings",
        json={"auto_publish_limit": 2},
        headers={"X-CSRF-Token": portal.csrf_token},
    )
    assert limited.status_code == 200, limited.text

    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(GADGET_DEALS, deal(20, "Fryer!", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await fake_mtproto.post(GADGET_DEALS, deal(21, "Kettle deal", KETTLE))
    await deliver(fake_mtproto, send_update, run_jobs)

    assert auto_published(fake_telegram) == 2
    [summary] = fake_telegram.review_summaries()
    assert summary.payload["text"].startswith("Same products as")


@pytest.mark.settings(telegram_bot_username="helper_test_bot", duplicate_memory_keep_seconds=1)
async def test_the_tick_forgets_posts_older_than_any_window(
    log_in: LogIn,
    fake_mtproto: FakeMtproto,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    send_update: Webhook,
    run_jobs: RunJobs,
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    await two_channels(log_in, fake_mtproto, fake_telegram, fake_daraz)
    await fake_mtproto.post(DEALS_BD, deal(10, "Air fryer deal", AIR_FRYER))
    await deliver(fake_mtproto, send_update, run_jobs)
    await asyncio.sleep(1.1)
    await fake_mtproto.post(DEALS_BD, deal(11, "Kettle deal", KETTLE))
    await deliver(fake_mtproto, send_update, run_jobs)

    ticked = await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})

    assert ticked.status_code == 200
    async with app.state.sessionmaker() as db:
        assert await db.scalar(select(func.count()).select_from(RememberedPost)) == 1
