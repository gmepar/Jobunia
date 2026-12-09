"""Pydantic v2 schemas for runtime Setting key-value entries."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SettingBase(BaseModel):
    """Shared attributes for runtime key-value settings."""

    key: str = Field(..., min_length=1, max_length=100)
    value: str


class SettingCreate(SettingBase):
    """Payload for creating or upserting a runtime setting."""


class SettingUpdate(BaseModel):
    """Payload for updating an existing runtime setting value."""

    value: str


class SettingRead(SettingBase):
    """Serialized representation of a stored runtime setting."""

    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime
