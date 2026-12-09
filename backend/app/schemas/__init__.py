"""Pydantic v2 schemas for Jobunia."""

from app.schemas.application import (
    ApplicationBase,
    ApplicationCreate,
    ApplicationRead,
    ApplicationUpdate,
)
from app.schemas.blacklist import BlacklistBase, BlacklistCreate, BlacklistRead, BlacklistUpdate
from app.schemas.job import JobBase, JobCreate, JobRead, JobUpdate
from app.schemas.settings import SettingBase, SettingCreate, SettingRead, SettingUpdate

__all__ = [
    "ApplicationBase",
    "ApplicationCreate",
    "ApplicationRead",
    "ApplicationUpdate",
    "BlacklistBase",
    "BlacklistCreate",
    "BlacklistRead",
    "BlacklistUpdate",
    "JobBase",
    "JobCreate",
    "JobRead",
    "JobUpdate",
    "SettingBase",
    "SettingCreate",
    "SettingRead",
    "SettingUpdate",
]
