"""Pydantic v2 schemas for Application resources."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.application import ApplicationStatus, SendMode


class ApplicationBase(BaseModel):
    """Shared attributes for job applications."""

    job_id: int = Field(..., ge=1)
    status: ApplicationStatus = ApplicationStatus.PENDING_APPROVAL
    send_mode_used: SendMode = SendMode.APPROVE_QUEUE
    subject: str | None = Field(default=None, max_length=500)
    email_body: str | None = None
    tailored_cv_path: str | None = Field(default=None, max_length=1024)
    gmail_thread_id: str | None = Field(default=None, max_length=255)
    sent_at: datetime | None = None
    last_reply_at: datetime | None = None
    follow_up_sent_at: datetime | None = None


class ApplicationCreate(ApplicationBase):
    """Payload for creating a new job application."""


class ApplicationUpdate(BaseModel):
    """Payload for updating application state, email draft, or tracking timestamps."""

    status: ApplicationStatus | None = None
    send_mode_used: SendMode | None = None
    subject: str | None = Field(default=None, max_length=500)
    email_body: str | None = None
    tailored_cv_path: str | None = Field(default=None, max_length=1024)
    gmail_thread_id: str | None = Field(default=None, max_length=255)
    sent_at: datetime | None = None
    last_reply_at: datetime | None = None
    follow_up_sent_at: datetime | None = None


class ApplicationRead(ApplicationBase):
    """Serialized representation of a stored job application."""

    model_config = ConfigDict(from_attributes=True)

    id: int
