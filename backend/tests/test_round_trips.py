"""Database round trips per post (campaign-burst ticket 08): a post costs the database a
set number of statements, commits and connection checks, from the webhook to the last
destination channel. The budgets here keep that from creeping back up."""

import contextlib
from collections import Counter
from collections.abc import Iterator
from typing import Any

import httpx
import psycopg
import pytest
from fastapi import FastAPI
from sqlalchemy import event

from app.config import Settings
from tests.conftest import OPERATOR_TELEGRAM_ID, TICK_SECRET, LogIn, RunJobs, Webhook
from tests.fake_daraz import FakeDaraz
from tests.fake_telegram import FakeTelegram, ProcessCrash
from tests.review_helpers import (
    forward_and_review,
    operator_with_channels,
    press,
    summary_edits,
)
from tests.test_affiliate_conversion import (
    EARBUDS,
    EARBUDS_CLEAN,
    FAN,
    daraz_operator,
    lines,
)
from tests.updates import entity, forwarded_post


@pytest.fixture
def round_trips(app: FastAPI) -> Iterator[Counter[str]]:
    """Counts what the app asks of its database from now on, each a round trip to it:
    statements, commits, rollbacks (a session that only read ends with one), and checks
    that a pooled connection still works."""
    engine = app.state.engine.sync_engine
    counted: Counter[str] = Counter()

    def statement(*_: Any) -> None:
        counted["statements"] += 1

    def commit(*_: Any) -> None:
        counted["commits"] += 1

    def rollback(*_: Any) -> None:
        counted["rollbacks"] += 1

    dialect: Any = engine.dialect
    ping = dialect.do_ping

    def counting_ping(dbapi_connection: Any) -> Any:
        counted["pings"] += 1
        return ping(dbapi_connection)

    event.listen(engine, "before_cursor_execute", statement)
    event.listen(engine, "commit", commit)
    event.listen(engine, "rollback", rollback)
    dialect.do_ping = counting_ping
    yield counted
    event.remove(engine, "before_cursor_execute", statement)
    event.remove(engine, "commit", commit)
    event.remove(engine, "rollback", rollback)
    dialect.do_ping = ping


# What the post below may cost. It costs 74: statements, commits, rollbacks, and no
# connection checks. With a check before every use and a lookup per link it was 117.
BUDGET = 78
# What a post whose two links are both known may cost, up to its review summary. It costs
# 42; with a lookup and a write per link it was 46.
KNOWN_LINKS_BUDGET = 43
REUSE_CHECKS = pytest.mark.settings(publishing_rights_check_reuse_seconds=300)


@REUSE_CHECKS
async def test_a_post_with_two_new_links_published_to_two_channels_stays_within_its_budget(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    round_trips: Counter[str],
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    text = f"{EARBUDS}\n{FAN}"
    links = [entity("url", text, EARBUDS), entity("url", text, FAN)]
    round_trips.clear()

    await send_update(forwarded_post(operator, text=text, entities=links))
    await run_jobs()
    [summary] = fake_telegram.review_summaries()
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")
    assert sum(round_trips.values()) <= BUDGET, dict(round_trips)
    # A connection used a moment ago is not checked before it is used again.
    assert round_trips["pings"] == 0


async def test_a_post_whose_links_are_all_known_asks_the_cache_once(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
    round_trips: Counter[str],
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    text = f"{EARBUDS}\n{FAN}"
    links = [entity("url", text, EARBUDS), entity("url", text, FAN)]
    await send_update(forwarded_post(operator, text=text, entities=links))
    await run_jobs()
    round_trips.clear()

    await send_update(forwarded_post(operator, text=text, entities=links))
    await run_jobs()

    assert len(fake_daraz.calls) == 2
    assert [lines(s)[0] for s in fake_telegram.review_summaries()] == ["Daraz ×2 ✓"] * 2
    assert sum(round_trips.values()) <= KNOWN_LINKS_BUDGET, dict(round_trips)


@pytest.mark.settings(database_ping_after_idle_seconds=0)
async def test_a_pooled_connection_that_died_while_idle_is_replaced_unnoticed(
    settings: Settings,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    round_trips: Counter[str],
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    # Every connection the app holds is closed from outside, as when the pooler restarts.
    with psycopg.connect(settings.libpq_url, autocommit=True) as outside:
        outside.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )
    round_trips.clear()

    response = await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal!"))
    await run_jobs()

    assert response.status_code == 200
    assert len(fake_telegram.review_summaries()) == 1
    assert round_trips["pings"] > 0


@REUSE_CHECKS
async def test_a_channel_found_fine_a_moment_ago_is_not_asked_about_again_before_a_delivery(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    checks_before = fake_telegram.attempts("getChatMember")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")
    assert fake_telegram.attempts("getChatMember") == checks_before


@REUSE_CHECKS
@pytest.mark.parametrize(
    "status, description, problem",
    [
        (403, "Forbidden: bot is not a member of the channel chat", "unreachable"),
        (400, "Bad Request: not enough rights to send text messages to the chat", "bot not admin"),
    ],
)
async def test_a_channel_that_lost_the_bot_since_it_was_last_checked_still_fails_as_before(
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    status: int,
    description: str,
    problem: str,
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    operator = portal.telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    # Something changed for the bot in the first channel, and nothing has asked since:
    # Telegram refuses the post itself.
    fake_telegram.fail_next("sendMessage", status=status, description=description)

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n"
        f"✗ Deals One (@deals_one): {problem}\n"
        "✓ Deals Two (@deals_two)"
    )
    statuses = {c["username"]: c["status"] for c in await portal.channels()}
    assert statuses == {"deals_one": problem.replace(" ", "_"), "deals_two": "ok"}


@pytest.mark.settings(converting_stuck_after_seconds=0)
async def test_a_draft_interrupted_between_two_links_does_not_ask_daraz_again_for_the_first(
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    fake_daraz: FakeDaraz,
) -> None:
    operator = await daraz_operator(log_in, fake_telegram, fake_daraz)
    text = f"{EARBUDS}\n{FAN}"
    links = [entity("url", text, EARBUDS), entity("url", text, FAN)]

    async def die() -> None:
        raise ProcessCrash("while Daraz makes the second link")

    async def then_die_on_the_next() -> None:
        fake_daraz.while_making_next_link(die)

    fake_daraz.while_making_next_link(then_die_on_the_next)
    await send_update(forwarded_post(operator, text=text, entities=links))
    with contextlib.suppress(ProcessCrash):
        await run_jobs()
    made_before = [call.product_url for call in fake_daraz.calls]

    (await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})).raise_for_status()
    await run_jobs()

    # Each link's result is recorded as it comes, so the rerun picks up at the second.
    assert len(made_before) == 1
    assert sorted(call.product_url for call in fake_daraz.calls) == sorted([EARBUDS_CLEAN, FAN])
    [summary] = fake_telegram.review_summaries()
    assert lines(summary)[0] == "Daraz ×2 ✓"
