"""GET /health: whether the database is reachable, and each operator's merchant and
listener connections and master channel (so the system owner sees when an operator's
Daraz connection or listener account has expired, an active listener isn't connected to
Telegram, or the bot can't post in a master channel)."""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import connections, master_channel
from app.links.merchants import enabled_adapters
from app.listener import connection as listener

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    try:
        async with asyncio.timeout(3):
            async with request.app.state.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            async with sessionmaker() as db:
                found = await connections.of_every_operator(db, enabled_adapters())
                listeners = await listener.of_every_operator(db)
                masters = await master_channel.of_every_operator(db)
    except Exception:
        logger.warning("health check: database unreachable", exc_info=True)
        return JSONResponse({"status": "error", "database": "unreachable"}, status_code=503)
    return JSONResponse(
        {
            "status": "ok",
            "database": "ok",
            "connections": [_connection(user_id, view) for user_id, view in found],
            "listeners": [
                _listener(user_id, view, request.app.state.listener.listening(user_id))
                for user_id, view in listeners
            ],
            "master_channels": [
                {
                    "operator_id": str(master.user_id),
                    "status": master.status,
                    "last_checked_at": _when(master.last_checked_at),
                }
                for master in masters
            ],
        }
    )


def _when(at: datetime | None) -> str | None:
    return at.isoformat() if at is not None else None


def _listener(user_id: uuid.UUID, view: listener.ListenerView, listening: bool) -> dict[str, Any]:
    return {
        "operator_id": str(user_id),
        "status": view.state.value,
        # Connected to Telegram right now. False with an active status: reconnecting (or
        # this process doesn't run the listener), so posts aren't being picked up.
        "listening": listening,
        "last_post_at": _when(view.last_post_at),
        "expired_at": _when(view.expired_at),
    }


def _connection(user_id: uuid.UUID, view: connections.ConnectionView) -> dict[str, Any]:
    return {
        "operator_id": str(user_id),
        "merchant": view.merchant,
        "status": view.state.value,
        "last_verified_at": _when(view.last_verified_at),
        "last_checked_at": _when(view.last_checked_at),
        "expired_at": _when(view.expired_at),
    }
