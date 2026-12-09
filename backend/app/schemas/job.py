"""Pydantic v2 schemas for Job resources."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class JobBase(BaseModel):
    """Shared attributes for job vacancies."""

    title: str = Field(..., min_length=1, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    company_domain: str | None = Field(default=None, max_length=255)
    url: str = Field(..., min_length=1, max_length=2048)
    description: str = Field(..., min_length=1)
    email: str | None = Field(default=None, max_length=320)
    source: str = Field(..., min_length=1, max_length=50)
    language: str = Field(default="ka", min_length=2, max_length=10)
    match_score: int | None = Field(default=None, ge=1, le=10)
    match_reasoning: str | None = None

    @field_validator("company_domain", mode="before")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        """Normalize company domains to lowercase without surrounding whitespace."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class JobCreate(JobBase):
    """Payload for persisting a newly scraped job vacancy."""


class JobUpdate(BaseModel):
    """Payload for partially updating a job vacancy (e.g., AI match scoring)."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    company: str | None = Field(default=None, min_length=1, max_length=255)
    company_domain: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, min_length=1)
    email: str | None = Field(default=None, max_length=320)
    language: str | None = Field(default=None, min_length=2, max_length=10)
    match_score: int | None = Field(default=None, ge=1, le=10)
    match_reasoning: str | None = None

    @field_validator("company_domain", mode="before")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        """Normalize company domains to lowercase without surrounding whitespace."""
        if value is None:
            return None
        cleaned = value.strip().lower()
        return cleaned or None


class JobRead(JobBase):
    """Serialized representation of a stored job vacancy."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    scraped_at: datetime
