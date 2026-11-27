"""The Postgres-backed job queue (Procrastinate), run inside the web process."""

import asyncio
import contextlib
import logging
import uuid
from typing import Any

import procrastinate
import psycopg_pool

from app.config import Settings

logger = logging.getLogger(__name__)

tasks = procrastinate.Blueprint()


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
