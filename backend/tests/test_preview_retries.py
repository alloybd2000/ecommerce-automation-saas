import asyncio

import pytest

from tests.conftest import RunJobs, Webhook
from tests.fake_telegram import FakeTelegram
from tests.updates import forwarded_post


@pytest.mark.parametrize(
    "status, description",
    [(502, "Bad Gateway"), (500, "Internal Server Error")],
)
async def test_preview_is_retried_after_a_telegram_server_error(
    operator: int,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    status: int,
    description: str,
) -> None:
    fake_telegram.fail_next("sendMessage", status=status, description=description)

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    assert fake_telegram.calls("sendMessage") == [{"chat_id": operator, "text": "Deal!"}]


async def test_preview_is_retried_after_a_network_error(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    fake_telegram.drop_next_connection("sendMessage")

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    assert fake_telegram.calls("sendMessage") == [{"chat_id": operator, "text": "Deal!"}]


async def test_rate_limited_preview_waits_for_retry_after_then_is_sent(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    fake_telegram.fail_next(
        "sendMessage", status=429, description="Too Many Requests: retry after 1", retry_after=1
    )

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()
    sent_before_retry_after = fake_telegram.calls("sendMessage")
    await asyncio.sleep(1.1)
    await run_jobs()

    assert sent_before_retry_after == []
    assert fake_telegram.calls("sendMessage") == [{"chat_id": operator, "text": "Deal!"}]


@pytest.mark.parametrize(
    "status, description",
    [(400, "Bad Request: message text is empty"), (403, "Forbidden: bot was blocked by the user")],
)
async def test_preview_rejected_permanently_by_telegram_is_not_retried(
    operator: int,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    status: int,
    description: str,
) -> None:
    fake_telegram.fail_next("sendMessage", status=status, description=description)

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()
    await run_jobs()

    assert fake_telegram.attempts("sendMessage") == 1
    assert fake_telegram.calls("sendMessage") == []
