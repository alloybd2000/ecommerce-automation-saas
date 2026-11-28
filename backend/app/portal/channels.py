"""Portal API for destination channels."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app import channels, identity
from app.models import Channel
from app.portal.api import CsrfProtectedSession, CurrentSession, Db, require_json
from app.telegram.client import TelegramClient

router = APIRouter(prefix="/api/channels")


def _telegram(request: Request) -> TelegramClient:
    telegram: TelegramClient = request.app.state.telegram
    return telegram


Telegram = Annotated[TelegramClient, Depends(_telegram)]


class Registration(BaseModel):
    # "@username" or a numeric chat ID, as the operator typed it.
    channel: str


@router.get("")
async def list_channels(db: Db, session: CurrentSession) -> list[dict[str, Any]]:
    return [_channel_json(c) for c in await channels.list_channels(db, session.user_id)]


@router.post("", status_code=201, dependencies=[Depends(require_json)])
async def register_channel_json(
    telegram: Telegram, db: Db, session: CsrfProtectedSession, body: Registration
) -> dict[str, Any]:
    operator_telegram_id = await identity.telegram_user_id_of(db, session.user_id)
    if operator_telegram_id is None:  # pragma: no cover - every operator logs in with Telegram
        raise HTTPException(status_code=403, detail="No Telegram account for this operator")
    try:
        channel = await channels.register(
            db,
            telegram,
            user_id=session.user_id,
            operator_telegram_id=operator_telegram_id,
            channel=body.channel,
        )
    except channels.RegistrationRefused as refused:
        raise HTTPException(status_code=422, detail=refused.reason) from refused
    except channels.AlreadyRegistered as error:
        raise HTTPException(status_code=409, detail=error.reason) from error
    except channels.TelegramUnavailable as error:
        raise _telegram_unavailable() from error
    return _channel_json(channel)


@router.post("/{channel_id}/verify")
async def reverify_channel_json(
    telegram: Telegram, db: Db, session: CsrfProtectedSession, channel_id: uuid.UUID
) -> dict[str, Any]:
    try:
        channel = await channels.reverify(
            db, telegram, user_id=session.user_id, channel_id=channel_id
        )
    except channels.ChannelNotFound as error:
        raise _not_found() from error
    except channels.TelegramUnavailable as error:
        raise _telegram_unavailable() from error
    return _channel_json(channel)


@router.delete("/{channel_id}", status_code=204)
async def remove_channel_json(db: Db, session: CsrfProtectedSession, channel_id: uuid.UUID) -> None:
    try:
        await channels.remove(db, user_id=session.user_id, channel_id=channel_id)
    except channels.ChannelNotFound as error:
        raise _not_found() from error


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="No such channel")


def _telegram_unavailable() -> HTTPException:
    return HTTPException(status_code=502, detail="Telegram didn't answer. Please try again.")


def _channel_json(channel: Channel) -> dict[str, Any]:
    return {
        "id": str(channel.id),
        "chat_id": channel.chat_id,
        "title": channel.title,
        "username": channel.username,
        "status": channel.status,
        "last_checked_at": channel.last_checked_at.isoformat(),
    }
