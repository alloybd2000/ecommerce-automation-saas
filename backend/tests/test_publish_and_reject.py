"""Reviewing a draft in the operator chat: Publish now and Reject (ticket 05)."""

import asyncio
import contextlib

import httpx
import pytest
from fastapi import FastAPI

from app.config import Settings
from app.jobs import MAX_RETRIES
from app.main import create_app
from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    STRANGER_TELEGRAM_ID,
    TICK_SECRET,
    LogIn,
    RunJobs,
    Webhook,
    master_channel_of,
)
from tests.fake_telegram import FakeTelegram, ProcessCrash
from tests.review_helpers import (
    CHANNELS,
    buttons,
    channel_posts,
    channel_send_attempts,
    forward_and_review,
    operator_with_channels,
    press,
    stored_text,
    summary_edits,
)
from tests.updates import forwarded_post


async def test_the_preview_comes_with_publish_now_and_reject_buttons(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    operator = (await operator_with_channels(log_in, fake_telegram)).telegram_user_id

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    [summary] = fake_telegram.review_summaries()
    assert summary.payload["chat_id"] == master_channel_of(operator)
    assert buttons(summary) == ["Publish now", "Reject"]
    assert fake_telegram.posts("sendMessage") == [
        {"chat_id": master_channel_of(operator), "text": "Deal!"}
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

    # The retried channel had its turn already, so the other may go first.
    assert sorted(p["chat_id"] for p in channel_posts(fake_telegram, "sendMessage")) == sorted(
        CHANNELS
    )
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
