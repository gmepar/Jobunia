"""SQLAlchemy model for job applications and email tracking."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.job import Job


class ApplicationStatus(StrEnum):
    """Lifecycle states for an outbound job application."""

    PENDING_APPROVAL = "pending_approval"
    DRAFT = "draft"
    SENT = "sent"
    ACKNOWLEDGED = "acknowledged"
    INTERVIEW = "interview"
    REJECTED = "rejected"
    GHOSTED = "ghosted"
    SKIPPED = "skipped"


class SendMode(StrEnum):
    """Dispatch mode under which the application was queued or sent."""

    APPROVE_QUEUE = "approve_queue"
    AUTOPILOT = "autopilot"


class Application(Base):
    """Tracks tailored CV artifacts, outbound email state, and Gmail reply threads."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        SAEnum(
            ApplicationStatus,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            native_enum=False,
            length=32,
        ),
        nullable=False,
        default=ApplicationStatus.PENDING_APPROVAL,
        index=True,
    )
    send_mode_used: Mapped[SendMode] = mapped_column(
        SAEnum(
            SendMode,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            native_enum=False,
            length=32,
        ),
        nullable=False,
        default=SendMode.APPROVE_QUEUE,
    )
    subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    tailored_cv_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reply_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    job: Mapped["Job"] = relationship("Job", back_populates="applications")

    def __repr__(self) -> str:
        return f"<Application id={self.id} job_id={self.job_id} status={self.status.value!r}>"
