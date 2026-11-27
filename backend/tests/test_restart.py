import asyncio

import httpx

from app.config import Settings
from app.identity import add_operator
from app.main import create_app
from tests.conftest import OPERATOR_TELEGRAM_ID, WEBHOOK_SECRET
from tests.fake_telegram import FakeTelegram
from tests.updates import forwarded_post


async def test_forward_queued_before_a_restart_is_previewed_after_it(
    settings: Settings, fake_telegram: FakeTelegram
) -> None:
    before_restart = create_app(settings)
    async with before_restart.router.lifespan_context(before_restart):
        async with before_restart.state.sessionmaker() as session:
            await add_operator(session, telegram_user_id=OPERATOR_TELEGRAM_ID, display_name="Op")
        transport = httpx.ASGITransport(app=before_restart)
        async with httpx.AsyncClient(transport=transport, base_url="http://app.test") as client:
            await client.post(
                "/telegram/webhook",
                json=forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal before restart"),
                headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
            )
    assert fake_telegram.requests == []

    # The restarted service runs its job worker in the background, as in production.
    after_restart = create_app(
        settings.model_copy(update={"jobs_run_worker": True, "jobs_polling_interval_seconds": 0.2})
    )
    async with after_restart.router.lifespan_context(after_restart):
        async with asyncio.timeout(5):
            previews = await fake_telegram.wait_for("sendMessage")

    assert previews == [{"chat_id": OPERATOR_TELEGRAM_ID, "text": "Deal before restart"}]
