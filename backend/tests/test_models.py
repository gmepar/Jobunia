"""Unit tests for SQLAlchemy models and Pydantic v2 schemas."""

from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.application import Application, ApplicationStatus, SendMode
from app.models.blacklist import Blacklist
from app.models.job import Job
from app.models.settings import Setting
from app.schemas.application import ApplicationCreate, ApplicationRead
from app.schemas.blacklist import BlacklistCreate, BlacklistRead
from app.schemas.job import JobCreate, JobRead
from app.schemas.settings import SettingCreate, SettingRead


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session with foreign keys enforced."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    session = session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_job_model_georgian_utf8_and_schema(db_session: Session) -> None:
    """Job model persists Georgian UTF-8 fields and validates cleanly via Pydantic v2."""
    payload = JobCreate(
        title="უფროსი Python დეველოპერი",
        company="თიბისი ბანკი",
        company_domain="  TBCBANK.GE  ",
        url="https://jobs.ge/ge/?view=jobs&id=123456",
        description="ვეძებთ გამოცდილ Backend ინჟინერს FastAPI და SQL ცოდნით.",
        email="careers@tbcbank.ge",
        source="jobs.ge",
        language="ka",
        match_score=9,
        match_reasoning="Strong overlap with Python, FastAPI, and backend architecture.",
    )
    assert payload.company_domain == "tbcbank.ge"

    job = Job(**payload.model_dump())
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    assert job.id is not None
    assert job.title == "უფროსი Python დეველოპერი"
    assert job.company == "თიბისი ბანკი"
    assert job.scraped_at is not None

    serialized = JobRead.model_validate(job)
    assert serialized.id == job.id
    assert serialized.match_score == 9
    assert serialized.language == "ka"


def test_job_url_uniqueness_and_score_validation(db_session: Session) -> None:
    """Duplicate job URLs fail DB uniqueness; out-of-range match_score fails Pydantic."""
    first = Job(
        title="Backend Engineer",
        company="Example GE",
        url="https://hr.ge/announcement/999",
        description="Python role in Tbilisi.",
        source="hr.ge",
        language="en",
    )
    duplicate = Job(
        title="Backend Engineer Duplicate",
        company="Example GE",
        url="https://hr.ge/announcement/999",
        description="Duplicate posting.",
        source="hr.ge",
        language="en",
    )
    db_session.add(first)
    db_session.commit()

    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    with pytest.raises(ValidationError):
        JobCreate(
            title="Invalid Score Role",
            company="Test Co",
            url="https://jobs.ge/invalid-score",
            description="Test description",
            source="jobs.ge",
            match_score=11,
        )


def test_application_model_statuses_relationship_and_cascade(db_session: Session) -> None:
    """Application supports all lifecycle statuses, FK integrity, and cascade deletion."""
    job = Job(
        title="Full-Stack Engineer",
        company="Bog Tech",
        company_domain="bog.ge",
        url="https://jobs.ge/en/?view=jobs&id=555",
        description="Python + React full-stack role.",
        email="hr@bog.ge",
        source="jobs.ge",
        language="en",
        match_score=8,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    expected_statuses = [
        ApplicationStatus.PENDING_APPROVAL,
        ApplicationStatus.DRAFT,
        ApplicationStatus.SENT,
        ApplicationStatus.ACKNOWLEDGED,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.REJECTED,
        ApplicationStatus.GHOSTED,
        ApplicationStatus.SKIPPED,
    ]
    assert len(expected_statuses) == 8

    now = datetime.now(UTC)
    app_create = ApplicationCreate(
        job_id=job.id,
        status=ApplicationStatus.SENT,
        send_mode_used=SendMode.APPROVE_QUEUE,
        subject="Application for Full-Stack Engineer",
        email_body="Hello team, please find my tailored CV attached.",
        tailored_cv_path="generated_cvs/2026-12-10_bog_555.pdf",
        gmail_thread_id="thread_abc123",
        sent_at=now,
    )
    application = Application(**app_create.model_dump())
    db_session.add(application)
    db_session.commit()
    db_session.refresh(application)

    assert application.job.id == job.id
    assert len(job.applications) == 1
    assert application.status == ApplicationStatus.SENT
    assert application.send_mode_used == SendMode.APPROVE_QUEUE

    serialized = ApplicationRead.model_validate(application)
    assert serialized.gmail_thread_id == "thread_abc123"

    # Transition across every lifecycle status to ensure DB enum persistence accepts all 8.
    for status in expected_statuses:
        application.status = status
        db_session.commit()
        db_session.refresh(application)
        assert application.status == status

    # Deleting parent Job cascades to child Application.
    db_session.delete(job)
    db_session.commit()
    assert db_session.query(Application).count() == 0


def test_application_rejects_missing_job_foreign_key(db_session: Session) -> None:
    """SQLite foreign key enforcement rejects applications referencing missing jobs."""
    orphan = Application(
        job_id=99999,
        status=ApplicationStatus.PENDING_APPROVAL,
        send_mode_used=SendMode.AUTOPILOT,
    )
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_blacklist_model_and_domain_normalization(db_session: Session) -> None:
    """Blacklist stores blocked companies/domains and enforces domain uniqueness."""
    entry_payload = BlacklistCreate(
        company_name="Spam Agency LLC",
        domain="  SpamAgency.GE ",
        reason="Unresponsive recruiter",
    )
    assert entry_payload.domain == "spamagency.ge"

    entry = Blacklist(**entry_payload.model_dump())
    db_session.add(entry)
    db_session.commit()
    db_session.refresh(entry)

    serialized = BlacklistRead.model_validate(entry)
    assert serialized.id == entry.id
    assert serialized.domain == "spamagency.ge"
    assert serialized.created_at is not None

    # Multiple entries without a domain (NULL) are permitted.
    no_domain_1 = Blacklist(company_name="Unknown Co A", domain=None, reason="No domain listed")
    no_domain_2 = Blacklist(company_name="Unknown Co B", domain=None, reason="No domain listed")
    db_session.add_all([no_domain_1, no_domain_2])
    db_session.commit()
    assert db_session.query(Blacklist).count() == 3

    # Duplicate non-null domain triggers IntegrityError.
    dup_domain = Blacklist(company_name="Spam Agency Alt", domain="spamagency.ge")
    db_session.add(dup_domain)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_settings_model_runtime_toggles(db_session: Session) -> None:
    """Setting model persists and updates runtime key-value toggles."""
    defaults = [
        SettingCreate(key="send_mode", value="approve_queue"),
        SettingCreate(key="dry_run", value="true"),
        SettingCreate(key="daily_limit", value="15"),
        SettingCreate(key="keywords", value="python,fastapi,backend"),
    ]
    for item in defaults:
        db_session.add(Setting(**item.model_dump()))
    db_session.commit()

    send_mode_row = db_session.get(Setting, "send_mode")
    assert send_mode_row is not None
    assert send_mode_row.value == "approve_queue"
    assert send_mode_row.updated_at is not None

    serialized = SettingRead.model_validate(send_mode_row)
    assert serialized.key == "send_mode"

    send_mode_row.value = "autopilot"
    db_session.commit()
    db_session.refresh(send_mode_row)
    assert send_mode_row.value == "autopilot"
