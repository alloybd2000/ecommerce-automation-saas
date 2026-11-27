"""The portal API, served under /api on the portal's own origin."""

import hmac
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app import identity
from app.portal.sessions import Session, end_session, find_session, start_session

router = APIRouter(prefix="/api")

SESSION_COOKIE = "session"


async def _db(request: Request) -> Any:
    async with request.app.state.sessionmaker() as db:
        yield db


Db = Annotated[AsyncSession, Depends(_db)]


async def current_session(
    db: Db, token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None
) -> Session:
    session = await find_session(db, token) if token else None
    if session is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return session


CurrentSession = Annotated[Session, Depends(current_session)]


async def csrf_protected_session(
    session: CurrentSession,
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> Session:
    """For state-changing requests: the session's CSRF token must come back in a header,
    which a cross-site form or link cannot set."""
    if csrf_token is None or not hmac.compare_digest(csrf_token, session.csrf_token):
        raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")
    return session


CsrfProtectedSession = Annotated[Session, Depends(csrf_protected_session)]


@router.get("/auth/config")
async def auth_config(request: Request) -> dict[str, str]:
    """What the portal needs to render the Telegram Login Widget."""
    return {"telegram_bot_username": request.app.state.settings.telegram_bot_username}


def require_json(content_type: Annotated[str | None, Header()] = None) -> None:
    """Only JSON bodies: a cross-site form can post form or text bodies without a CORS
    preflight, but not JSON. This stops another site logging the operator in as someone else."""
    if (content_type or "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send the login as application/json")


@router.post("/auth/telegram", dependencies=[Depends(require_json)])
async def log_in_with_telegram(
    request: Request, response: Response, db: Db, data: dict[str, Any]
) -> dict[str, Any]:
    settings = request.app.state.settings
    login = identity.verify_telegram_login(
        data,
        bot_token=settings.telegram_bot_token,
        max_age_seconds=settings.telegram_login_max_age_seconds,
    )
    if login is None:
        raise HTTPException(status_code=401, detail="Telegram login could not be verified")
    user_id = await identity.log_in(db, login)
    if user_id is None:
        raise HTTPException(status_code=403, detail="This Telegram account is not allowed yet")
    lifetime = timedelta(days=settings.portal_session_days)
    new = await start_session(db, user_id=user_id, lifetime=lifetime)
    response.set_cookie(
        SESSION_COOKIE,
        new.token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )
    return _operator(new.session)


@router.post("/auth/logout", status_code=204)
async def log_out(
    response: Response,
    db: Db,
    _: CsrfProtectedSession,
    token: Annotated[str, Cookie(alias=SESSION_COOKIE)],
) -> None:
    await end_session(db, token)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=True, samesite="lax")


@router.get("/me")
async def me(session: CurrentSession) -> dict[str, Any]:
    return _operator(session)


def _operator(session: Session) -> dict[str, Any]:
    return {
        "id": str(session.user_id),
        "display_name": session.display_name,
        "csrf_token": session.csrf_token,
    }
