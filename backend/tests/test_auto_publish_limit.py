"""The auto-publish limit (sprint 2 ticket 09): at most N drafts per rolling hour are
auto-published per operator; a draft over it falls back to review with a note."""

import asyncio

import pytest

from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, Portal, RunJobs, Webhook
from tests.fake_telegram import FakeTelegram
from tests.test_auto_publish import DESTINATIONS, published_to, with_destinations
from tests.updates import forwarded_post


async def auto_operator(log_in: LogIn, fake: FakeTelegram, **settings: object) -> Portal:
    """An operator whose hand forwards auto-publish, with three destinations."""
    portal = await log_in(OPERATOR_TELEGRAM_ID)
    await with_destinations(portal, fake)
    response = await portal.http.put(
        "/api/publishing-settings",
        json={"manual_forward_approval_mode": "auto_when_clean", **settings},
        headers={"X-CSRF-Token": portal.csrf_token},
    )
    assert response.status_code == 200, response.text
    return portal


async def forward(send_update: Webhook, n: int) -> None:
    for i in range(n):
        await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text=f"Deal {i}"))


def auto_published(fake: FakeTelegram) -> int:
    return len(published_to(fake)) // len(DESTINATIONS)


async def test_drafts_over_the_limit_wait_for_review_with_a_note(
    log_in: LogIn, fake_telegram: FakeTelegram, send_update: Webhook, run_jobs: RunJobs
) -> None:
    await auto_operator(log_in, fake_telegram, auto_publish_limit=2)

    await forward(send_update, 3)
    await run_jobs()

    assert auto_published(fake_telegram) == 2
    [summary] = fake_telegram.review_summaries()
    assert "Auto-publish limit reached (2/h)" in summary.payload["text"]


@pytest.mark.settings(auto_publish_limit_window_seconds=1)
async def test_after_the_hour_drafts_auto_publish_again(
    log_in: LogIn, fake_telegram: FakeTelegram, send_update: Webhook, run_jobs: RunJobs
) -> None:
    await auto_operator(log_in, fake_telegram, auto_publish_limit=1)
    await forward(send_update, 1)
    await run_jobs()

    await asyncio.sleep(1.1)
    await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Later deal"))
    await run_jobs()

    assert auto_published(fake_telegram) == 2
    assert fake_telegram.review_summaries() == []


async def test_with_no_limit_every_draft_auto_publishes(
    log_in: LogIn, fake_telegram: FakeTelegram, send_update: Webhook, run_jobs: RunJobs
) -> None:
    await auto_operator(log_in, fake_telegram, auto_publish_limit=None)

    await forward(send_update, 3)
    await run_jobs()

    assert auto_published(fake_telegram) == 3


async def test_two_drafts_racing_for_the_last_slot_auto_publish_once(
    log_in: LogIn, fake_telegram: FakeTelegram, send_update: Webhook, run_jobs: RunJobs
) -> None:
    await auto_operator(log_in, fake_telegram, auto_publish_limit=1)
    await forward(send_update, 2)
    other: list[asyncio.Future[None]] = []

    async def the_other_draft_meanwhile() -> None:
        # The first draft has taken the last slot, not yet committed: the second one's
        # worker starts and gets as far as it can.
        other.append(asyncio.ensure_future(run_jobs()))
        await asyncio.sleep(0.3)

    # Deleting its "Converting…" message is the first draft's last step before it commits.
    fake_telegram.while_next("deleteMessage", the_other_draft_meanwhile)
    await run_jobs()
    await asyncio.gather(*other)
    await run_jobs()

    assert auto_published(fake_telegram) == 1
    assert len(fake_telegram.review_summaries()) == 1


async def test_the_limit_defaults_to_200_and_shows_in_the_settings(log_in: LogIn) -> None:
    portal = await log_in(OPERATOR_TELEGRAM_ID)

    settings = (await portal.http.get("/api/publishing-settings")).json()

    assert settings["auto_publish_limit"] == 200
