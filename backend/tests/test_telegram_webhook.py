import asyncio

import httpx

from app.config import Settings
from app.identity import add_operator
from app.main import create_app
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    WEBHOOK_SECRET,
    RunJobs,
    Webhook,
)
from tests.fake_telegram import FakeTelegram
from tests.updates import forwarded_post


async def test_webhook_without_secret_token_is_refused(
    send_update: Webhook, fake_telegram: FakeTelegram
) -> None:
    response = await send_update(forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal!"), secret=None)

    assert response.status_code == 401


async def test_operator_forward_comes_back_as_a_preview_of_the_post(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    entities = [
        {"type": "bold", "offset": 0, "length": 5},
        {
            "type": "text_link",
            "offset": 6,
            "length": 7,
            "url": "https://www.daraz.com.bd/products/x-i123456.html",
        },
    ]

    response = await send_update(forwarded_post(operator, text="Deal! Grab it", entities=entities))
    await run_jobs()

    assert response.status_code == 200
    assert fake_telegram.calls("sendMessage") == [
        {"chat_id": operator, "text": "Deal! Grab it", "entities": entities}
    ]


async def test_photo_forward_comes_back_with_the_same_photo_and_caption(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    caption_entities = [{"type": "italic", "offset": 0, "length": 4}]

    await send_update(
        forwarded_post(
            operator,
            photo_file_ids=["small-id", "large-id"],
            caption="Sale today",
            caption_entities=caption_entities,
        )
    )
    await run_jobs()

    assert [r.method for r in fake_telegram.requests] == ["sendPhoto"]
    assert fake_telegram.calls("sendPhoto") == [
        {
            "chat_id": operator,
            "photo": "large-id",
            "caption": "Sale today",
            "caption_entities": caption_entities,
        }
    ]


async def test_stranger_who_messages_the_bot_gets_nothing(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    response = await send_update(forwarded_post(STRANGER_TELEGRAM_ID, text="Deal!"))
    await run_jobs()

    assert response.status_code == 200
    assert fake_telegram.requests == []


async def test_telegram_redelivering_an_update_sends_one_preview(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    update = forwarded_post(operator, text="Deal!")

    await send_update(update)
    await send_update(update)
    await run_jobs()
    await send_update(update)
    await run_jobs()

    assert len(fake_telegram.calls("sendMessage")) == 1


async def test_forward_of_an_unsupported_kind_is_ignored_without_failing(
    operator: int, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    update = forwarded_post(operator)
    update["message"]["sticker"] = {"file_id": "sticker-id", "file_unique_id": "s"}

    response = await send_update(update)
    await run_jobs()

    assert response.status_code == 200
    assert fake_telegram.requests == []


async def test_new_forward_reusing_an_old_update_id_still_gets_a_preview(
    settings: Settings, fake_telegram: FakeTelegram
) -> None:
    # Telegram picks update IDs at random after a quiet week, so an ID seen long ago can
    # come back on a genuinely new forward. The duplicate window here is shortened to 1 s.
    app = create_app(settings.model_copy(update={"telegram_update_dedup_window_seconds": 1}))
    async with app.router.lifespan_context(app):
        async with app.state.sessionmaker() as session:
            await add_operator(session, telegram_user_id=OPERATOR_TELEGRAM_ID, display_name="Op")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://app.test") as client:

            async def forward(text: str) -> None:
                await client.post(
                    "/telegram/webhook",
                    json=forwarded_post(OPERATOR_TELEGRAM_ID, text=text, update_id=7),
                    headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
                )
                await app.state.jobs.run_until_idle()

            await forward("Old deal")
            await asyncio.sleep(1.1)
            await forward("New deal")

    assert [c["text"] for c in fake_telegram.calls("sendMessage")] == ["Old deal", "New deal"]
