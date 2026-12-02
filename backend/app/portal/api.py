"""The portal API, served under /api on the portal's own origin."""

import hmac
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app import access_requests, identity
from app.portal.sessions import Session, end_session, find_session, start_session

router = APIRouter(prefix="/api")

SESSION_COOKIE = "session"
# The session cookie's attributes; setting and deleting it must use the same ones.
_COOKIE_ATTRIBUTES: dict[str, Any] = {
    "path": "/",
    "httponly": True,
    "secure": True,
    "samesite": "lax",
}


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
    _check_csrf(session, csrf_token)
    return session


def _check_csrf(session: Session, csrf_token: str | None) -> None:
    if csrf_token is None or not hmac.compare_digest(csrf_token, session.csrf_token):
        raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")


CsrfProtectedSession = Annotated[Session, Depends(csrf_protected_session)]


@router.get("/auth/config")
async def auth_config(request: Request) -> dict[str, str | int]:
    """What the portal needs to start a Telegram login: the bot's username, and its
    numeric ID for the portal's own login button. The ID is the bot's public Telegram
    user ID, the token's part before the colon, not the secret part."""
    settings = request.app.state.settings
    return {
        "telegram_bot_username": settings.telegram_bot_username,
        "telegram_bot_id": int(settings.telegram_bot_token.split(":", 1)[0]),
    }


def require_json(content_type: Annotated[str | None, Header()] = None) -> None:
    """Only JSON bodies: a cross-site form can post form or text bodies without a CORS
    preflight, but not JSON. This stops another site logging the operator in as someone else."""
    if (content_type or "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send the request as application/json")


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
    if login is None or not await identity.claim_login(db, login):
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
        **_COOKIE_ATTRIBUTES,
    )
    return _operator(new.session)


class AccessRequestBody(BaseModel):
    # Telegram user IDs are positive and fit in 52 bits.
    telegram_id: int = Field(gt=0, lt=2**52)


@router.post("/access-requests", status_code=202, dependencies=[Depends(require_json)])
async def request_access(request: Request, db: Db, body: AccessRequestBody) -> None:
    """Ask the system owner to allowlist a Telegram ID. The answer is the same whether
    the ID is new, already requested or already allowlisted, so it reveals nothing."""
    try:
        await access_requests.request_access(
            db,
            request.app.state.jobs,
            body.telegram_id,
            max_per_hour=request.app.state.settings.access_requests_max_per_hour,
        )
    except access_requests.TooManyRequests:
        raise HTTPException(
            status_code=429, detail="Too many access requests right now. Try again later."
        ) from None


@router.post("/auth/logout", status_code=204)
async def log_out(
    response: Response,
    db: Db,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    """End the session and clear the cookie. A live session needs its CSRF token; a
    session that already ended (expired, logged out elsewhere) just has its cookie cleared."""
    session = await find_session(db, token) if token else None
    if session is not None:
        _check_csrf(session, csrf_token)
        await end_session(db, token or "")
    response.delete_cookie(SESSION_COOKIE, **_COOKIE_ATTRIBUTES)


@router.get("/me")
async def me(session: CurrentSession) -> dict[str, Any]:
    return _operator(session)


def _operator(session: Session) -> dict[str, Any]:
    return {
        "id": str(session.user_id),
        "display_name": session.display_name,
        "csrf_token": session.csrf_token,
    }
