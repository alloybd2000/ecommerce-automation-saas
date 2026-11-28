"""Reviewing a draft in the operator chat: Publish now and Reject (ticket 05)."""

import asyncio
import contextlib
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.config import Settings
from app.jobs import MAX_RETRIES
from app.main import create_app
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    TICK_SECRET,
    LogIn,
    Portal,
    RunJobs,
    Webhook,
)
from tests.fake_telegram import FakeTelegram, ProcessCrash, SentRequest
from tests.updates import button_press, forwarded_post

CHANNELS = {-1001000000001: "deals_one", -1001000000002: "deals_two"}


async def operator_with_channels(
    log_in: LogIn, fake: FakeTelegram, telegram_user_id: int = OPERATOR_TELEGRAM_ID
) -> Portal:
    """An operator who has logged in and registered @deals_one and @deals_two, where the
    bot and the operator are admins who can post."""
    portal = await log_in(telegram_user_id)
    for chat_id, username in CHANNELS.items():
        if chat_id not in fake.channels:
            fake.add_channel(chat_id, title=username.replace("_", " ").title(), username=username)
            fake.set_member(chat_id, fake.bot_id, "administrator")
        fake.set_member(chat_id, telegram_user_id, "administrator")
        (await portal.register(f"@{username}")).raise_for_status()
    return portal


def buttons(summary: SentRequest) -> list[str]:
    keyboard: list[list[dict[str, Any]]] = summary.payload["reply_markup"]["inline_keyboard"]
    return [button["text"] for row in keyboard for button in row]


async def press(
    send_update: Webhook, summary: SentRequest, label: str, *, presser: int
) -> httpx.Response:
    """`presser` taps the button labelled `label` under the review summary."""
    keyboard = summary.payload["reply_markup"]["inline_keyboard"]
    [button] = [b for row in keyboard for b in row if b["text"] == label]
    assert summary.message_id is not None
    return await send_update(
        button_press(
            presser,
            button["callback_data"],
            message_id=summary.message_id,
            chat_id=summary.payload["chat_id"],
        )
    )


async def test_the_preview_comes_with_publish_now_and_reject_buttons(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == operator
    assert buttons(summary) == ["Publish now", "Reject"]
    assert fake_telegram.posts("sendMessage") == [{"chat_id": operator, "text": "Deal!"}]


async def forward_and_review(
    send_update: Webhook, run_jobs: RunJobs, fake: FakeTelegram, update: dict[str, Any]
) -> SentRequest:
    """Forward a post and return the review summary the bot sends for it."""
    await send_update(update)
    await run_jobs()
    return fake.review_summaries()[-1]


def channel_posts(fake: FakeTelegram, method: str) -> list[dict[str, Any]]:
    return [p for p in fake.calls(method) if p["chat_id"] in CHANNELS]


def channel_send_attempts(fake: FakeTelegram) -> list[int]:
    """The channel of every sendMessage that reached the fake, accepted or not."""
    return [
        r.payload["chat_id"]
        for r in fake.requests
        if r.method == "sendMessage" and r.payload["chat_id"] in CHANNELS
    ]


def summary_edits(fake: FakeTelegram, summary: SentRequest) -> list[str]:
    return [
        p["text"]
        for p in fake.calls("editMessageText")
        if (p["chat_id"], p["message_id"]) == (summary.payload["chat_id"], summary.message_id)
    ]


async def test_publishing_a_photo_post_sends_it_once_to_every_channel(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    caption_entities = [{"type": "bold", "offset": 0, "length": 4}]
    summary = await forward_and_review(
        send_update,
        run_jobs,
        fake_telegram,
        forwarded_post(
            operator,
            photo_file_ids=["small", "large"],
            caption="Sale today",
            caption_entities=caption_entities,
        ),
    )

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendPhoto") == [
        {
            "chat_id": chat_id,
            "photo": "large",
            "caption": "Sale today",
            "caption_entities": caption_entities,
        }
        for chat_id in CHANNELS
    ]
    assert summary_edits(fake_telegram, summary) == [
        "Publishing to 2 channels…",
        "Published to 2 channels ✓\n✓ Deals One (@deals_one)\n✓ Deals Two (@deals_two)",
    ]
    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == ["Publishing…"]


async def test_publishing_a_text_post_sends_it_as_a_message(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    entities = [{"type": "italic", "offset": 0, "length": 4}]
    summary = await forward_and_review(
        send_update,
        run_jobs,
        fake_telegram,
        forwarded_post(operator, text="Deal!", entities=entities),
    )

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Deal!", "entities": entities} for chat_id in CHANNELS
    ]


async def test_double_tapping_publish_sends_once_per_channel(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Publish now", presser=operator)
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == [
        "Publishing…",
        "This draft is already being published.",
        "This draft is no longer available.",
    ]


async def test_reject_sends_nothing_and_the_buttons_stop_working(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Reject", presser=operator)
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == []
    assert summary_edits(fake_telegram, summary) == ["Rejected. The draft was deleted."]
    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == [
        "Rejected.",
        "This draft is no longer available.",
    ]


async def test_another_operator_cannot_press_the_buttons_of_a_draft(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    other = (
        await operator_with_channels(log_in, fake_telegram, OTHER_OPERATOR_TELEGRAM_ID)
    ).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Publish now", presser=other)
    await press(send_update, summary, "Reject", presser=other)
    await press(send_update, summary, "Publish now", presser=STRANGER_TELEGRAM_ID)
    await run_jobs()
    refusals = [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")]
    # The draft is untouched: its owner can still publish it.
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert refusals == ["This isn't your draft."] * 3
    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)


async def test_publishing_without_destination_channels_asks_to_register_one(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await log_in(OPERATOR_TELEGRAM_ID)
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal!")
    )

    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == [
        "Register a destination channel in the portal first."
    ]
    assert summary_edits(fake_telegram, summary) == []


async def test_a_channel_where_the_bot_lost_its_rights_is_skipped_and_marked(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    operator = portal.telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    second_channel = list(CHANNELS)[1]
    fake_telegram.set_member(second_channel, fake_telegram.bot_id, "member")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == [
        list(CHANNELS)[0]
    ]
    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n✓ Deals One (@deals_one)\n✗ Deals Two (@deals_two): "
        "bot not admin"
    )
    assert [c["status"] for c in await portal.channels()] == ["ok", "bot_not_admin"]


async def stored_text(app: FastAPI) -> str:
    """Everything the app keeps in its own tables, as text (the job queue excluded).

    The one test that looks below the HTTP edges, because what it checks is storage
    itself (spec: "finished draft → its content is no longer stored"). It reads every
    table, so it does not depend on the table layout."""
    async with app.state.sessionmaker() as db:
        tables = (
            await db.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename NOT LIKE 'procrastinate%' AND tablename <> 'alembic_version'"
                )
            )
        ).scalars()
        dumps = [
            str((await db.execute(text(f'SELECT json_agg(t) FROM "{table}" t'))).scalar())
            for table in list(tables)
        ]
    return "\n".join(dumps)


@pytest.mark.parametrize("decision", ["Publish now", "Reject"])
async def test_a_finished_draft_leaves_no_content_behind(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    decision: str,
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update,
        run_jobs,
        fake_telegram,
        forwarded_post(operator, photo_file_ids=["secret-photo-id"], caption="Secret deal 42"),
    )
    stored_while_ready = await stored_text(app)

    await press(send_update, summary, decision, presser=operator)
    await run_jobs()
    stored_after = await stored_text(app)

    assert "Secret deal 42" in stored_while_ready
    assert "Secret deal 42" not in stored_after
    assert "secret-photo-id" not in stored_after


async def test_a_crash_right_after_a_send_never_posts_twice_after_the_restart(
    settings: Settings,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    # The first channel's post goes out, then the process dies before recording it.
    fake_telegram.crash_after_next("sendMessage")
    await press(send_update, summary, "Publish now", presser=operator)
    with contextlib.suppress(ProcessCrash):
        await run_jobs()
    sent_before_restart = [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")]

    # Long enough after the crash that no other process can still be sending.
    restarted = create_app(settings.model_copy(update={"publishing_send_timeout_seconds": 0}))
    async with restarted.router.lifespan_context(restarted):
        await restarted.state.jobs.run_until_idle()

    first, second = CHANNELS
    assert sent_before_restart == [first]
    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == [first, second]
    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n"
        "? Deals One (@deals_one): may have been posted; check the channel\n"
        "✓ Deals Two (@deals_two)"
    )


async def test_a_restart_waits_for_a_send_another_process_may_still_be_making(
    settings: Settings,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    # As in a deploy: the new process starts while the old one is still mid-send.
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.crash_after_next("sendMessage")
    await press(send_update, summary, "Publish now", presser=operator)
    with contextlib.suppress(ProcessCrash):
        await run_jobs()

    restarted = create_app(settings.model_copy(update={"publishing_send_timeout_seconds": 1}))
    async with restarted.router.lifespan_context(restarted):
        await restarted.state.jobs.run_until_idle()
        result_right_after_restart = summary_edits(fake_telegram, summary)[-1]
        await asyncio.sleep(1.1)
        await restarted.state.jobs.run_until_idle()

    assert result_right_after_restart == "Publishing to 2 channels…"
    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 1 of 2 channels")


async def test_a_send_whose_answer_timed_out_is_not_sent_again(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.time_out_after_next("sendMessage")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n"
        "? Deals One (@deals_one): may have been posted; check the channel\n"
        "✓ Deals Two (@deals_two)"
    )


async def test_a_send_that_never_reached_telegram_is_retried(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.drop_next_connection("sendMessage")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


async def test_two_simultaneous_publish_taps_send_once_per_channel(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await asyncio.gather(
        *(press(send_update, summary, "Publish now", presser=operator) for _ in range(5))
    )
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert sorted(a["text"] for a in fake_telegram.calls("answerCallbackQuery")) == sorted(
        ["Publishing…"] + ["This draft is already being published."] * 4
    )


async def test_a_server_error_on_a_send_is_not_sent_again(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    # A 5xx often comes from a proxy in front of Telegram, after the post was made.
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.fail_next("sendMessage", status=502, description="Bad Gateway")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert channel_send_attempts(fake_telegram) == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n"
        "? Deals One (@deals_one): may have been posted; check the channel\n"
        "✓ Deals Two (@deals_two)"
    )


async def test_when_no_channel_is_confirmed_the_summary_says_so(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.time_out_after_next("sendMessage")
    fake_telegram.set_member(list(CHANNELS)[1], fake_telegram.bot_id, "member")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert summary_edits(fake_telegram, summary)[-1] == (
        "Couldn't confirm the post in any channel\n"
        "? Deals One (@deals_one): may have been posted; check the channel\n"
        "✗ Deals Two (@deals_two): bot not admin"
    )


async def test_a_channel_removed_while_publishing_gets_nothing_and_is_still_reported(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    portal = await operator_with_channels(log_in, fake_telegram)
    operator = portal.telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )

    await press(send_update, summary, "Publish now", presser=operator)
    second = (await portal.channels())[1]
    (await portal.remove(second["id"])).raise_for_status()
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == [
        list(CHANNELS)[0]
    ]
    assert summary_edits(fake_telegram, summary)[-1] == (
        "Published to 1 of 2 channels\n"
        "✓ Deals One (@deals_one)\n"
        "✗ Deals Two (@deals_two): channel removed"
    )


async def test_failing_summary_edits_do_not_hold_up_publishing(
    app: FastAPI,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update,
        run_jobs,
        fake_telegram,
        forwarded_post(operator, text="Secret deal 42"),
    )
    # Both the "Publishing…" edit and the first try at showing the result fail.
    for _ in range(2):
        fake_telegram.fail_next("editMessageText", status=502, description="Bad Gateway")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary) == [
        "Published to 2 channels ✓\n✓ Deals One (@deals_one)\n✓ Deals Two (@deals_two)"
    ]
    assert "Secret deal 42" not in await stored_text(app)


async def test_an_unexpected_error_before_a_send_is_retried(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.break_next("getChatMember")

    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()

    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


async def test_tick_resumes_a_publish_whose_job_gave_up(
    client: httpx.AsyncClient,
    log_in: LogIn,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id
    summary = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(operator, text="Deal!")
    )
    fake_telegram.break_next("getChatMember", times=MAX_RETRIES + 1)
    await press(send_update, summary, "Publish now", presser=operator)
    await run_jobs()
    sent_before_tick = channel_posts(fake_telegram, "sendMessage")

    tick = await client.post("/tick", headers={"X-Tick-Secret": TICK_SECRET})
    await run_jobs()

    assert sent_before_tick == []
    assert tick.status_code == 200
    assert [p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")] == list(CHANNELS)
    assert summary_edits(fake_telegram, summary)[-1].startswith("Published to 2 channels ✓")


@pytest.mark.parametrize("secret", [None, "wrong"])
async def test_tick_without_the_secret_is_refused(
    client: httpx.AsyncClient, secret: str | None
) -> None:
    headers = {} if secret is None else {"X-Tick-Secret": secret}

    response = await client.post("/tick", headers=headers)

    assert response.status_code == 401
