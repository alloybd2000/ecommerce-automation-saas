"""The Postgres-backed job queue (Procrastinate), run inside the web process."""

import asyncio
import contextlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import procrastinate
import psycopg_pool
from procrastinate.jobs import Job
from procrastinate.retry import BaseRetryStrategy, RetryDecision

from app.config import Settings
from app.telegram.client import TelegramError

logger = logging.getLogger(__name__)

tasks = procrastinate.Blueprint()

MAX_RETRIES = 3


class TransientErrorRetry(BaseRetryStrategy):
    """Retry only what may succeed next time: network errors and Telegram 5xx with
    exponential backoff, and 429 after Telegram's `retry_after`. Permanent errors (and
    bugs) fail the job immediately."""

    def __init__(self, *, base_delay_seconds: float) -> None:
        self._base_delay_seconds = base_delay_seconds

    def get_retry_decision(self, *, exception: BaseException, job: Job) -> RetryDecision | None:
        if not isinstance(exception, TelegramError) or not exception.is_transient:
            return None
        if job.attempts >= MAX_RETRIES:
            return None
        if exception.retry_after is not None:
            delay = exception.retry_after
        else:
            delay = self._base_delay_seconds * 2**job.attempts
        return RetryDecision(retry_at=datetime.now(UTC) + timedelta(seconds=delay))


class Jobs:
    """Enqueues jobs and runs the worker that executes them.

    `dependencies` is handed to every task through the job context, so tasks use the
    same database and Telegram client as the web side.
    """

    def __init__(self, settings: Settings, dependencies: dict[str, Any]) -> None:
        self._settings = settings
        self._dependencies = dependencies
        # The pool is opened without waiting for a connection, so the service starts
        # (and /health can report the problem) even while the database is unreachable.
        self._pool = psycopg_pool.AsyncConnectionPool(
            settings.libpq_url,
            kwargs={"prepare_threshold": None},
            open=False,
            check=psycopg_pool.AsyncConnectionPool.check_connection,
        )
        self._app = procrastinate.App(connector=procrastinate.PsycopgConnector())
        self._app.add_tasks_from(tasks, namespace="")
        # Every job here talks to Telegram, so they share one retry policy. Procrastinate
        # task objects are shared between App instances; each Jobs reapplies its policy.
        retry = TransientErrorRetry(base_delay_seconds=settings.jobs_retry_base_delay_seconds)
        for task in self._app.tasks.values():
            task.retry_strategy = retry
        self._worker_task: asyncio.Task[None] | None = None

    async def open(self) -> None:
        await self._pool.open(wait=False)
        await self._app.open_async(pool=self._pool)

    async def close(self) -> None:
        if self._worker_task is not None:
            self._worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker_task
            self._worker_task = None
        await self._app.close_async()
        await self._pool.close()

    def start_worker(self) -> None:
        """Run the worker in the background for the lifetime of the process."""
        self._worker_task = asyncio.create_task(self._supervise_worker(), name="jobs-worker")

    async def run_until_idle(self) -> None:
        """Run jobs until the queue is empty, then return. Used by tests."""
        await self._run_worker(wait=False)

    async def defer_send_preview(self, draft_id: uuid.UUID) -> None:
        # The queueing lock keeps a redelivered webhook from queueing a second job
        # while the first one is still waiting.
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "send_preview", queueing_lock=f"send_preview:{draft_id}"
            ).defer_async(draft_id=str(draft_id))

    async def defer_publish(self, draft_id: uuid.UUID) -> None:
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "publish", queueing_lock=f"publish:{draft_id}"
            ).defer_async(draft_id=str(draft_id))

    async def defer_answer_button(self, callback_query_id: str, notice: str) -> None:
        await self._app.configure_task("answer_button").defer_async(
            callback_query_id=callback_query_id, notice=notice
        )

    async def defer_edit_message(self, chat_id: int, message_id: int, text: str) -> None:
        await self._app.configure_task("edit_message").defer_async(
            chat_id=chat_id, message_id=message_id, text=text
        )

    async def _supervise_worker(self) -> None:
        """Keep the worker running, restarting it with backoff if it crashes
        (for example when the database connection drops)."""
        delay = 1.0
        while True:
            try:
                await self._run_worker(wait=True)
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("job worker stopped unexpectedly; restarting")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60.0)

    async def _run_worker(self, *, wait: bool) -> None:
        await self._app.run_worker_async(
            wait=wait,
            install_signal_handlers=False,
            listen_notify=self._settings.jobs_listen_notify,
            fetch_job_polling_interval=self._settings.jobs_polling_interval_seconds,
            abort_job_polling_interval=self._settings.jobs_polling_interval_seconds,
            additional_context=self._dependencies,
        )
