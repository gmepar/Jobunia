"""REST API router for reading and toggling runtime application settings."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings as app_settings
from app.database import get_db
from app.models.settings import Setting
from app.schemas.settings import SettingRead, SettingUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])

VALID_SEND_MODES: frozenset[str] = frozenset({"approve_queue", "autopilot"})
VALID_BOOLEANS: frozenset[str] = frozenset({"true", "false"})


def _default_runtime_settings() -> dict[str, str]:
    """Return baseline runtime settings derived from environment configuration."""
    return {
        "send_mode": app_settings.send_mode,
        "dry_run": "true" if app_settings.dry_run else "false",
        "daily_limit": str(app_settings.daily_send_limit),
        "min_match_score": str(app_settings.min_match_score),
        "cooldown_days": str(app_settings.cooldown_days),
        "follow_up_after_days": str(app_settings.follow_up_after_days),
        "ghosted_after_days": str(app_settings.ghosted_after_days),
        "keywords": "",
    }


def _validate_and_normalize_setting(key: str, raw_value: str) -> str:
    """Validate known operational toggle keys and normalize their stored string values."""
    value = raw_value.strip()

    if key == "send_mode":
        lowered = value.lower()
        if lowered not in VALID_SEND_MODES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="send_mode must be either 'approve_queue' or 'autopilot'",
            )
        return lowered

    if key == "dry_run":
        lowered = value.lower()
        if lowered not in VALID_BOOLEANS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="dry_run must be 'true' or 'false'",
            )
        return lowered

    if key in {"daily_limit", "follow_up_after_days", "ghosted_after_days"}:
        try:
            parsed = int(value)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{key} must be a positive integer",
            ) from exc
        if parsed < 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{key} must be >= 1",
            )
        return str(parsed)

    if key == "min_match_score":
        try:
            parsed = int(value)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="min_match_score must be an integer between 1 and 10",
            ) from exc
        if not 1 <= parsed <= 10:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="min_match_score must be between 1 and 10",
            )
        return str(parsed)

    if key == "cooldown_days":
        try:
            parsed = int(value)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="cooldown_days must be a non-negative integer",
            ) from exc
        if parsed < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="cooldown_days must be >= 0",
            )
        return str(parsed)

    return value


@router.get("", response_model=list[SettingRead])
def list_settings(
    db: Annotated[Session, Depends(get_db)],
) -> list[SettingRead]:
    """Return effective runtime settings (environment defaults merged with DB overrides)."""
    persisted_rows = {row.key: row for row in db.scalars(select(Setting)).all()}
    defaults = _default_runtime_settings()
    now = datetime.now(UTC)

    all_keys = sorted(set(defaults.keys()) | set(persisted_rows.keys()))
    result: list[SettingRead] = []
    for key in all_keys:
        if key in persisted_rows:
            result.append(SettingRead.model_validate(persisted_rows[key]))
        else:
            result.append(SettingRead(key=key, value=defaults[key], updated_at=now))

    return result


@router.put("/{key}", response_model=SettingRead)
def upsert_setting(
    key: str,
    payload: SettingUpdate,
    db: Annotated[Session, Depends(get_db)],
) -> SettingRead:
    """Create or update a runtime setting toggle by key."""
    clean_key = key.strip()
    if not clean_key or len(clean_key) > 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Setting key must be between 1 and 100 characters",
        )

    normalized_value = _validate_and_normalize_setting(clean_key, payload.value)
    now = datetime.now(UTC)

    existing = db.get(Setting, clean_key)
    if existing is None:
        setting_row = Setting(key=clean_key, value=normalized_value, updated_at=now)
        db.add(setting_row)
    else:
        existing.value = normalized_value
        existing.updated_at = now
        setting_row = existing

    db.commit()
    db.refresh(setting_row)
    return SettingRead.model_validate(setting_row)
