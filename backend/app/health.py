"""GET /health: whether the database is reachable, and each operator's merchant
connections (so the system owner sees when an operator's Daraz connection has expired)."""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import connections
from app.links.merchants import enabled_adapters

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
    except Exception:
        logger.warning("health check: database unreachable", exc_info=True)
        return JSONResponse({"status": "error", "database": "unreachable"}, status_code=503)
    return JSONResponse(
        {
            "status": "ok",
            "database": "ok",
            "connections": [_connection(user_id, view) for user_id, view in found],
        }
    )


def _connection(user_id: uuid.UUID, view: connections.ConnectionView) -> dict[str, Any]:
    def when(at: datetime | None) -> str | None:
        return at.isoformat() if at is not None else None

    return {
        "operator_id": str(user_id),
        "merchant": view.merchant,
        "status": view.state.value,
        "last_verified_at": when(view.last_verified_at),
        "last_checked_at": when(view.last_checked_at),
        "expired_at": when(view.expired_at),
    }
