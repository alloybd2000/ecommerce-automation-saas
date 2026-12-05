"""Portal API for the operator's master channel."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app import channels, identity, master_channel
from app.jobs import Jobs
from app.models import MasterChannel
from app.portal.api import CsrfProtectedSession, CurrentSession, Db, require_json
from app.portal.channels import Telegram

router = APIRouter(prefix="/api/master-channel")


class Registration(BaseModel):
    # "@username" or a numeric chat ID, as the operator typed it.
    channel: str


@router.get("")
async def master_channel_json(db: Db, session: CurrentSession) -> dict[str, Any]:
    return await _view(db, session.user_id, await master_channel.of(db, session.user_id))


@router.put("", dependencies=[Depends(require_json)])
async def set_master_channel_json(
    request: Request, telegram: Telegram, db: Db, session: CsrfProtectedSession, body: Registration
) -> dict[str, Any]:
    operator_telegram_id = await identity.telegram_user_id_of(db, session.user_id)
    if operator_telegram_id is None:  # pragma: no cover - every operator logs in with Telegram
        raise HTTPException(status_code=403, detail="No Telegram account for this operator")
    try:
        master = await master_channel.register(
            db,
            telegram,
            _jobs(request),
            user_id=session.user_id,
            operator_telegram_id=operator_telegram_id,
            channel=body.channel,
        )
    except channels.RegistrationRefused as refused:
        raise HTTPException(status_code=422, detail=refused.reason) from refused
    except channels.TelegramUnavailable as error:
        raise _telegram_unavailable() from error
    return await _view(db, session.user_id, master)


@router.post("/verify")
async def reverify_master_channel_json(
    request: Request, telegram: Telegram, db: Db, session: CsrfProtectedSession
) -> dict[str, Any]:
    try:
        master = await master_channel.reverify(
            db, telegram, _jobs(request), user_id=session.user_id
        )
    except master_channel.NoMasterChannel as error:
        raise _not_found() from error
    except channels.TelegramUnavailable as error:
        raise _telegram_unavailable() from error
    return await _view(db, session.user_id, master)


@router.delete("", status_code=204)
async def remove_master_channel_json(db: Db, session: CsrfProtectedSession) -> None:
    try:
        await master_channel.remove(db, user_id=session.user_id)
    except master_channel.NoMasterChannel as error:
        raise _not_found() from error


def _jobs(request: Request) -> Jobs:
    jobs: Jobs = request.app.state.jobs
    return jobs


async def _view(db: Db, user_id: uuid.UUID, master: MasterChannel | None) -> dict[str, Any]:
    """The master channel, and how many drafts are held for want of a usable one."""
    return {
        "master_channel": _json(master),
        "held_drafts": await master_channel.held_count(db, user_id),
    }


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="No master channel")


def _telegram_unavailable() -> HTTPException:
    return HTTPException(status_code=502, detail="Telegram didn't answer. Please try again.")


def _json(master: MasterChannel | None) -> dict[str, Any] | None:
    if master is None:
        return None
    return {
        "chat_id": master.chat_id,
        "title": master.title,
        "username": master.username,
        "status": master.status,
        "last_checked_at": master.last_checked_at.isoformat(),
    }
