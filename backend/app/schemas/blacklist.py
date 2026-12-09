"""Pydantic v2 schemas for Blacklist entries."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BlacklistBase(BaseModel):
    """Shared attributes for blacklisted companies and domains."""

    company_name: str = Field(..., min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    reason: str | None = None

    @field_validator("domain", mode="before")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        """Normalize domains to lowercase without surrounding whitespace."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class BlacklistCreate(BlacklistBase):
    """Payload for adding a company or domain to the blacklist."""


class BlacklistUpdate(BaseModel):
    """Payload for updating an existing blacklist entry."""

    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    reason: str | None = None

    @field_validator("domain", mode="before")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        """Normalize domains to lowercase without surrounding whitespace."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class BlacklistRead(BlacklistBase):
    """Serialized representation of a stored blacklist entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
