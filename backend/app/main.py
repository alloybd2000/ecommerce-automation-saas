import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app import publishing
from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.health import router as health_router
from app.jobs import Jobs
from app.portal.api import router as portal_router
from app.portal.channels import router as channels_router
from app.telegram.client import TelegramClient
from app.telegram.webhook import router as telegram_router
from app.tick import router as tick_router

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        sessionmaker = create_sessionmaker(engine)
        http = httpx.AsyncClient(timeout=httpx.Timeout(10.0))
        telegram = TelegramClient(
            http, api_base=settings.telegram_api_base, token=settings.telegram_bot_token
        )
        dependencies = {"sessionmaker": sessionmaker, "telegram": telegram, "settings": settings}
        jobs = Jobs(settings, dependencies)
        # Jobs that queue further jobs reach the queue through their context too.
        dependencies["jobs"] = jobs
        await jobs.open()
        app.state.engine = engine
        app.state.sessionmaker = sessionmaker
        app.state.jobs = jobs
        app.state.telegram = telegram
        try:
            await publishing.resume_interrupted(sessionmaker, jobs)
        except Exception:
            # The database may be unreachable at start; the service still starts.
            logger.exception("could not check for interrupted publishing")
        if settings.jobs_run_worker:
            jobs.start_worker()
        try:
            yield
        finally:
            await jobs.close()
            await http.aclose()
            await engine.dispose()

    app = FastAPI(title="Affiliate Post Automation", lifespan=lifespan)
    app.state.settings = settings
    app.include_router(health_router)
    app.include_router(telegram_router)
    app.include_router(portal_router)
    app.include_router(channels_router)
    app.include_router(tick_router)
    return app
