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
    bugs) fail the job immediately, unless `any_error`, for jobs safe to re-run."""

    def __init__(self, *, base_delay_seconds: float, any_error: bool = False) -> None:
        self._base_delay_seconds = base_delay_seconds
        # Retry every error, for jobs that are safe to run again whatever went wrong.
        self._any_error = any_error

    def get_retry_decision(self, *, exception: BaseException, job: Job) -> RetryDecision | None:
        if isinstance(exception, TelegramError):
            if not exception.is_transient:
                return None
        elif not (self._any_error and isinstance(exception, Exception)):
            return None
        if job.attempts >= MAX_RETRIES:
            return None
        retry_after = exception.retry_after if isinstance(exception, TelegramError) else None
        if retry_after is not None:
            delay = retry_after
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
        # Nearly every job here talks to Telegram, so they share one retry policy. Procrastinate
        # task objects are shared between App instances; each Jobs reapplies its policy.
        delay = settings.jobs_retry_base_delay_seconds
        retry = TransientErrorRetry(base_delay_seconds=delay)
        for task in self._app.tasks.values():
            task.retry_strategy = retry
        # Publishing is safe to run again after any error: it never sends twice.
        self._app.tasks["publish"].retry_strategy = TransientErrorRetry(
            base_delay_seconds=delay, any_error=True
        )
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

    async def defer_flush_album(self, draft_id: uuid.UUID, *, in_seconds: float) -> None:
        # One waiting flush per album: later parts find it queued already.
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "flush_album",
                queueing_lock=f"flush_album:{draft_id}",
                schedule_in={"seconds": in_seconds},
            ).defer_async(draft_id=str(draft_id))

    async def defer_publish(
        self, draft_id: uuid.UUID, *, announce: bool = False, in_seconds: float = 0
    ) -> None:
        """`announce`: show "Publishing…" first (on the press, not when resuming)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "publish",
                queueing_lock=f"publish:{draft_id}",
                schedule_in={"seconds": in_seconds},
            ).defer_async(draft_id=str(draft_id), announce=announce)

    async def defer_answer_button(self, callback_query_id: str, notice: str) -> None:
        await self._app.configure_task("answer_button").defer_async(
            callback_query_id=callback_query_id, notice=notice
        )

    async def defer_auto_result(
        self,
        draft_id: uuid.UUID,
        chat_id: int,
        text: str,
        *,
        content: dict[str, Any] | None = None,
        step: str = "preview",
    ) -> None:
        """The result of an auto-published draft (with its preview first, given
        `content`). One waiting job per draft and step: queued twice, sent once."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "auto_result", queueing_lock=f"auto_result:{draft_id}:{step}"
            ).defer_async(draft_id=str(draft_id), chat_id=chat_id, text=text, content=content)

    async def defer_redraw_summary(self, draft_id: uuid.UUID) -> None:
        """Show a waiting draft's review summary as it stands now (one waiting redraw
        per draft: several edits in a row redraw once)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "redraw_summary", queueing_lock=f"redraw_summary:{draft_id}"
            ).defer_async(draft_id=str(draft_id))

    async def defer_edit_message(self, chat_id: int, message_id: int, text: str) -> None:
        await self._app.configure_task("edit_message").defer_async(
            chat_id=chat_id, message_id=message_id, text=text
        )

    async def defer_check_connection(self, connection_id: uuid.UUID) -> None:
        """Check a merchant connection's session (one waiting check per connection)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "check_connection", queueing_lock=f"check_connection:{connection_id}"
            ).defer_async(connection_id=str(connection_id))

    async def defer_expiry_alert(self, connection_id: uuid.UUID) -> None:
        """Alert the operator that their merchant connection expired (one waiting alert
        per connection; the job itself sends at most one per expiry)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "expiry_alert", queueing_lock=f"expiry_alert:{connection_id}"
            ).defer_async(connection_id=str(connection_id))

    async def defer_listener_expiry_alert(self, user_id: uuid.UUID) -> None:
        """Alert the operator that their listener connection expired (one waiting alert
        per operator; the job itself sends at most one per expiry)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "listener_expiry_alert", queueing_lock=f"listener_expiry_alert:{user_id}"
            ).defer_async(user_id=str(user_id))

    async def defer_skipped_while_expired_note(
        self, user_id: uuid.UUID, merchant: str, skipped: int
    ) -> None:
        await self._app.configure_task("skipped_while_expired_note").defer_async(
            user_id=str(user_id), merchant=merchant, skipped=skipped
        )

    async def defer_master_channel_alert(self, user_id: uuid.UUID) -> None:
        """Alert the operator that drafts are held for want of a usable master channel
        (one waiting alert per operator; the caller sends one per outage)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "master_channel_alert", queueing_lock=f"master_channel_alert:{user_id}"
            ).defer_async(user_id=str(user_id))

    async def defer_held_drafts_note(
        self, user_id: uuid.UUID, *, skipped: int, window_minutes: int
    ) -> None:
        await self._app.configure_task("held_drafts_note").defer_async(
            user_id=str(user_id), skipped=skipped, window_minutes=window_minutes
        )

    async def defer_catch_up_note(
        self, user_id: uuid.UUID, *, skipped: int, offline_seconds: int, window_minutes: int
    ) -> None:
        await self._app.configure_task("catch_up_note").defer_async(
            user_id=str(user_id),
            skipped=skipped,
            offline_seconds=offline_seconds,
            window_minutes=window_minutes,
        )

    async def defer_delete_listener_forward(self, pickup_id: uuid.UUID) -> None:
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "delete_listener_forward",
                queueing_lock=f"delete_listener_forward:{pickup_id}",
            ).defer_async(pickup_id=str(pickup_id))

    async def defer_access_request_alert(self, telegram_user_id: int) -> None:
        """Tell the system owner about an access request (one waiting alert per ID)."""
        with contextlib.suppress(procrastinate.exceptions.AlreadyEnqueued):
            await self._app.configure_task(
                "access_request_alert", queueing_lock=f"access_request_alert:{telegram_user_id}"
            ).defer_async(telegram_user_id=telegram_user_id)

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
