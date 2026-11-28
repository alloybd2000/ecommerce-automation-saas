"""POST /tick: timed work, triggered by an external cron with a shared secret, because
the free host sleeps when idle (ADR-0002)."""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request

from app import publishing

router = APIRouter()


@router.post("/tick")
async def tick(
    request: Request, secret: Annotated[str | None, Header(alias="X-Tick-Secret")] = None
) -> dict[str, Any]:
    expected: str = request.app.state.settings.tick_secret
    if not expected or secret is None or not hmac.compare_digest(secret, expected):
        raise HTTPException(status_code=401, detail="Invalid tick secret")
    await publishing.resume_interrupted(request.app.state.sessionmaker, request.app.state.jobs)
    return {"ok": True}
