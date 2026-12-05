"""Helpers for tests that review and publish drafts in the operator chat."""

from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import text

from tests.conftest import OPERATOR_TELEGRAM_ID, LogIn, Portal, RunJobs, Webhook
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.updates import button_press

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


MASTER_CHANNEL = -1001555000001


async def with_master_channel(
    portal: Portal, fake: FakeTelegram, chat_id: int = MASTER_CHANNEL
) -> Portal:
    """The operator's private master channel, where the bot and the operator are admins
    who can post, registered in the portal."""
    if chat_id not in fake.channels:
        fake.add_channel(chat_id, title="Deals Staging")
        fake.set_member(chat_id, fake.bot_id, "administrator")
    fake.set_member(chat_id, portal.telegram_user_id, "administrator")
    (await portal.set_master_channel(str(chat_id))).raise_for_status()
    return portal


async def shown_in_the_operator_chat(
    app: FastAPI,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake: FakeTelegram,
    update: dict[str, Any],
) -> SentRequest:
    """Forward a post as an operator from before master channels, whose drafts were shown
    and reviewed in the operator chat (such drafts keep working after the upgrade), and
    return its review summary. The one place a draft is put in the operator chat: the
    system no longer does it, so the test writes what the upgrade left behind. For an
    operator without a master channel."""
    await send_update(update)
    await run_jobs()
    async with app.state.sessionmaker() as db:
        [draft_id] = (
            await db.execute(
                text(
                    "UPDATE drafts SET status = 'converting', review_chat_id = operator_chat_id "
                    "WHERE status = 'held' RETURNING id"
                )
            )
        ).scalars()
        await db.commit()
    await app.state.jobs.defer_send_preview(draft_id)
    await run_jobs()
    return fake.review_summaries()[-1]


def messages_in(fake: FakeTelegram, chat_id: int) -> list[SentRequest]:
    """Every message the bot sent, edited or deleted in a chat."""
    return [
        r
        for r in fake.requests
        if r.payload.get("chat_id") == chat_id
        and (r.method.startswith(("send", "edit")) or r.method == "deleteMessage")
    ]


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
