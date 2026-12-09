"""Pydantic v2 schemas for Jobunia."""

from app.schemas.application import (
    ApplicationBase,
    ApplicationCreate,
    ApplicationRead,
    ApplicationUpdate,
)
from app.schemas.job import JobBase, JobCreate, JobRead, JobUpdate

__all__ = [
    "ApplicationBase",
    "ApplicationCreate",
    "ApplicationRead",
    "ApplicationUpdate",
    "JobBase",
    "JobCreate",
    "JobRead",
    "JobUpdate",
]
