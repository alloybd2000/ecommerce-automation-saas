"""Small Telegram jobs whose failure needs no follow-up: answering a button press and
editing a message."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

import procrastinate

from app.jobs import tasks
from app.telegram.client import TelegramClient, TelegramError

logger = logging.getLogger(__name__)


@contextmanager
def permanent_errors_ignored(what: str) -> Iterator[None]:
    """Let transient Telegram errors through (so the job retries); log and drop permanent
    ones, which would fail again (the message was deleted, the press is too old…)."""
    try:
        yield
    except TelegramError as error:
        if error.is_transient:
            raise
        logger.info("%s: %s", what, error.description)


@tasks.task(name="answer_button", pass_context=True)
async def answer_button_job(
    context: procrastinate.JobContext, callback_query_id: str, notice: str
) -> None:
    telegram: TelegramClient = context.additional_context["telegram"]
    with permanent_errors_ignored("button press not answered"):
        await telegram.answer_callback_query(callback_query_id, notice)


@tasks.task(name="edit_message", pass_context=True)
async def edit_message_job(
    context: procrastinate.JobContext, chat_id: int, message_id: int, text: str
) -> None:
    telegram: TelegramClient = context.additional_context["telegram"]
    with permanent_errors_ignored("message not edited"):
        await telegram.edit_message_text(chat_id, message_id, text)
