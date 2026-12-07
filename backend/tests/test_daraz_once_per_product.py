"""Daraz is asked once for a product, however many drafts wait for it (campaign-burst
ticket 05): in a campaign many sources post the same products within seconds, and their
drafts are converted side by side."""

import asyncio

import pytest

from tests.conftest import LogIn, LogLines, RunJobs, Webhook
from tests.fake_daraz import ACCOUNT, FakeDaraz
from tests.fake_telegram import FakeTelegram
from tests.test_affiliate_conversion import (
    EARBUDS,
    EARBUDS_CLEAN,
    FAN,
    WATCH,
    WATCH_CLEAN,
    daraz_operator,
    lines,
    link_post,
)
from tests.updates import entity, forwarded_post


async def daraz_takes_its_time() -> None:
    """Long enough for the drafts converting beside the one calling Daraz to find the
    product unknown too, and to wait for their turn with Daraz."""
    await asyncio.sleep(0.3)


@pytest.mark.settings(jobs_conversion_concurrency=5)
async def test_drafts_with_the_same_new_product_converted_together_ask_daraz_once(
    log_in: LogIn,
    send_update: Webhook,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    log_lines: LogLines,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    for i in range(5):
        await send_update(link_post(operator, WATCH, text=f"Deal {i}: "))

    fake_daraz.while_making_next_link(daraz_takes_its_time)

    await run_workers()

    assert len(fake_daraz.calls) == 1
    affiliate = fake_daraz.made_for(ACCOUNT, WATCH_CLEAN)
    previews = [
        p["text"] for p in fake_telegram.posts("sendMessage") if p["text"].startswith("Deal ")
    ]
    assert sorted(previews) == [f"Deal {i}: {affiliate}" for i in range(5)]
    first_lines = sorted(lines(s)[0] for s in fake_telegram.review_summaries())
    assert first_lines == ["Daraz ×1 ✓"] * 5
    # One draft asked Daraz; the other four found the link once their turn came.
    converted = [line for line in log_lines() if line["message"] == "links converted"]
    assert sorted((line["generated"], line["from_cache"]) for line in converted) == [
        ("0", "1"),
        ("0", "1"),
        ("0", "1"),
        ("0", "1"),
        ("1", "0"),
    ]


@pytest.mark.settings(
    jobs_conversion_concurrency=2,
    merchant_call_gap_min_seconds=0.8,
    merchant_call_gap_max_seconds=0.8,
)
async def test_a_draft_whose_link_is_known_does_not_wait_behind_drafts_asking_daraz(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    await send_update(link_post(operator, WATCH, text="Known: "))
    await run_jobs()
    # Two drafts with new products, whose calls to Daraz are 0.8 s apart from the last
    # and from each other, and behind them one whose product is known.
    await send_update(link_post(operator, EARBUDS, text="New 1: "))
    await send_update(link_post(operator, FAN, text="New 2: "))
    await send_update(link_post(operator, WATCH, text="Known again: "))

    await run_workers()

    shown_at = {
        r.payload["text"].split(":")[0]: r.at
        for r in fake_telegram.requests
        if r.method == "sendMessage" and ": " in r.payload.get("text", "")
    }
    # Whichever of the two new drafts asked Daraz second, the known one did not wait for it.
    assert shown_at["Known again"] < max(shown_at["New 1"], shown_at["New 2"])
    assert len(fake_daraz.calls) == 3


async def test_a_product_linked_twice_in_one_draft_is_asked_for_once(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    text = f"{WATCH}\nagain: {WATCH}"
    first = entity("url", text, WATCH)
    second = {**first, "offset": text.rindex(WATCH)}
    await send_update(forwarded_post(operator, text=text, entities=[first, second]))

    await run_jobs()

    assert len(fake_daraz.calls) == 1
    affiliate = fake_daraz.made_for(ACCOUNT, WATCH_CLEAN)
    [preview] = [p for p in fake_telegram.posts("sendMessage") if "again" in p["text"]]
    assert preview["text"] == f"{affiliate}\nagain: {affiliate}"


@pytest.mark.settings(jobs_conversion_concurrency=2)
async def test_a_link_daraz_failed_to_make_is_asked_for_again_by_the_next_draft(
    log_in: LogIn,
    send_update: Webhook,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    fake_daraz.refuse_next("Try again later")
    for i in range(2):
        await send_update(link_post(operator, WATCH, text=f"Deal {i}: "))

    await run_workers()

    # The refusal is not remembered as the product's link: one draft fails, one converts.
    assert len(fake_daraz.calls) == 1
    first_lines = sorted(lines(s)[0] for s in fake_telegram.review_summaries())
    assert len(first_lines) == 2
    assert sum("✓" in line for line in first_lines) == 1


@pytest.mark.settings(merchant_call_gap_min_seconds=0.3, merchant_call_gap_max_seconds=0.3)
async def test_each_draft_logs_where_its_links_came_from_and_how_long_it_waited(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    log_lines: LogLines,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    await send_update(link_post(operator, WATCH))
    await run_jobs()
    text = f"{WATCH}\n{EARBUDS}\n{FAN}"
    links = [entity("url", text, url) for url in (WATCH, EARBUDS, FAN)]

    await send_update(forwarded_post(operator, text=text, entities=links))
    await run_jobs()

    line = [line for line in log_lines() if line["message"] == "links converted"][-1]
    assert (line["from_cache"], line["generated"], line["failed"]) == ("1", "2", "0")
    # Two calls, each 0.3 s after the one before; the first may have had less left to wait.
    assert 0.25 <= float(line["waited_seconds"]) <= 1.5


@pytest.mark.settings(jobs_conversion_concurrency=2)
async def test_a_draft_with_two_products_finds_the_one_another_draft_had_made_meanwhile(
    log_in: LogIn,
    send_update: Webhook,
    run_workers: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    # One draft links the fan; beside it, one links the earbuds and then the fan. While
    # Daraz makes the first of these links, both drafts have found all three unknown.
    await send_update(link_post(operator, FAN, text="Fan: "))
    text = f"{EARBUDS}\n{FAN}"
    both = [entity("url", text, EARBUDS), entity("url", text, FAN)]
    await send_update(forwarded_post(operator, text=text, entities=both))
    fake_daraz.while_making_next_link(daraz_takes_its_time)

    await run_workers()

    # The fan's link is made once, whichever draft's turn came first.
    assert sorted(call.product_url for call in fake_daraz.calls) == sorted([EARBUDS_CLEAN, FAN])
    assert len(fake_telegram.review_summaries()) == 2
