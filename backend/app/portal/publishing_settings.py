"""Portal API for the operator's publishing settings."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app import publishing_settings
from app.portal.api import CsrfProtectedSession, CurrentSession, Db, require_json
from app.publishing_settings import ApprovalMode, SettingsView

router = APIRouter(prefix="/api/publishing-settings")


class SettingsChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manual_forward_approval_mode: ApprovalMode | None = None
    # A day at most: older missed posts are no deals any more.
    catch_up_minutes: Annotated[int, Field(ge=1, le=1440)] | None = None
    # Null: no limit. Left out: unchanged.
    auto_publish_limit: Annotated[int, Field(ge=1, le=10000)] | None = None
    # Null: off. Left out: unchanged. A week at most, which is how long posts are
    # remembered (`duplicate_memory_keep_seconds`).
    duplicate_window_hours: Annotated[int, Field(ge=1, le=168)] | None = None


@router.get("")
async def read_settings(db: Db, session: CurrentSession) -> dict[str, Any]:
    return _json(await publishing_settings.view(db, session.user_id))


@router.put("", dependencies=[Depends(require_json)])
async def update_settings(
    db: Db, session: CsrfProtectedSession, body: SettingsChanges
) -> dict[str, Any]:
    return _json(
        await publishing_settings.update(
            db,
            session.user_id,
            manual_forward_approval_mode=body.manual_forward_approval_mode,
            catch_up_minutes=body.catch_up_minutes,
            auto_publish_limit=(
                body.auto_publish_limit
                if "auto_publish_limit" in body.model_fields_set
                else publishing_settings.UNCHANGED
            ),
            duplicate_window_hours=(
                body.duplicate_window_hours
                if "duplicate_window_hours" in body.model_fields_set
                else publishing_settings.UNCHANGED
            ),
        )
    )


def _json(view: SettingsView) -> dict[str, Any]:
    return {
        "manual_forward_approval_mode": view.manual_forward_approval_mode.value,
        "catch_up_minutes": view.catch_up_minutes,
        "auto_publish_limit": view.auto_publish_limit,
        "duplicate_window_hours": view.duplicate_window_hours,
    }
