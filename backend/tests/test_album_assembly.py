"""When the parts of a forwarded album become one draft (ticket 06): 2 s after the last
part, and at most 10 s after the first. The windows are shortened here."""

import asyncio

import pytest
from fastapi import FastAPI

from app.config import Settings
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    Allowlist,
    PortalLogin,
    RunJobs,
    Webhook,
    give_master_channel,
)
from tests.fake_telegram import FakeTelegram
from tests.updates import forwarded_post

QUIET = 0.3
MAX_WAIT = 0.7


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"album_quiet_seconds": QUIET, "album_max_wait_seconds": MAX_WAIT}
    )


@pytest.fixture
async def operator(app: FastAPI, allowlist: Allowlist, portal_login: PortalLogin) -> int:
    await allowlist(OPERATOR_TELEGRAM_ID)
    (await portal_login(OPERATOR_TELEGRAM_ID)).raise_for_status()
    await give_master_channel(app, OPERATOR_TELEGRAM_ID)
    return OPERATOR_TELEGRAM_ID


def part(operator: int, n: int) -> dict[str, object]:
    return forwarded_post(
        operator, photo_file_ids=[f"p{n}"], media_group_id="g", message_id=n, update_id=900 + n
    )


def preview_items(fake: FakeTelegram) -> list[list[str]]:
    return [[m["media"] for m in p["media"]] for p in fake.posts("sendMediaGroup")] + [
        [p["photo"]] for p in fake.posts("sendPhoto")
    ]


async def test_an_album_waits_for_a_quiet_moment_after_its_last_part(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await send_update(part(operator, 1))
    await asyncio.sleep(QUIET * 0.7)
    await run_jobs()
    await send_update(part(operator, 2))
    await asyncio.sleep(QUIET * 0.7)
    await run_jobs()
    before_quiet = preview_items(fake_telegram)
    await asyncio.sleep(QUIET * 0.7)
    await run_jobs()

    assert before_quiet == []
    assert preview_items(fake_telegram) == [["p1", "p2"]]


async def test_an_album_is_closed_at_the_latest_shortly_after_its_first_part(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    # Parts keep trickling in faster than the quiet period, past the hard limit.
    for n in range(1, 6):
        await send_update(part(operator, n))
        await asyncio.sleep(QUIET * 0.7)
        await run_jobs()
    await asyncio.sleep(QUIET * 1.2)
    await run_jobs()

    # Without the hard limit all five would be one draft. With it, the parts so far
    # became one draft at the limit, and the later parts another.
    previews = preview_items(fake_telegram)
    assert len(previews) == 2
    assert [item for preview in previews for item in preview] == ["p1", "p2", "p3", "p4", "p5"]
