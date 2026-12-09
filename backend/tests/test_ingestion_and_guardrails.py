"""Unit tests for job ingestion deduplication, blacklist, and 30-day cooldown guardrails."""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.application import Application, ApplicationStatus, SendMode
from app.models.blacklist import Blacklist
from app.models.job import Job
from app.models.settings import Setting
from app.scrapers.base import ScrapedJob
from app.services.job_ingestion import ingest_scraped_jobs


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide an isolated in-memory SQLite session."""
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


def _make_scraped_job(
    *,
    url: str,
    title: str = "Python Backend Engineer",
    company: str = "Acme Tech",
    company_domain: str | None = "acmetech.ge",
    email: str | None = "hr@acmetech.ge",
    source: str = "jobs.ge",
    language: str = "en",
) -> ScrapedJob:
    return ScrapedJob(
        title=title,
        company=company,
        company_domain=company_domain,
        url=url,
        description="Build FastAPI backend services in Tbilisi.",
        email=email,
        source=source,
        language=language,
    )


def test_ingestion_deduplicates_existing_and_in_batch_urls(db_session: Session) -> None:
    """Skips URLs already in SQLite as well as duplicate URLs within the same batch."""
    existing = Job(
        title="Existing Role",
        company="Existing Co",
        company_domain="existing.ge",
        url="https://jobs.ge/ge/?view=jobs&id=1",
        description="Already saved.",
        source="jobs.ge",
        language="en",
    )
    db_session.add(existing)
    db_session.commit()

    batch = [
        _make_scraped_job(url="https://jobs.ge/ge/?view=jobs&id=1", company="Existing Co"),
        _make_scraped_job(url="https://jobs.ge/ge/?view=jobs&id=2", company="Fresh Co"),
        _make_scraped_job(url="https://jobs.ge/ge/?view=jobs&id=2", company="Fresh Co"),
    ]

    summary = ingest_scraped_jobs(db_session, batch)
    assert summary.scraped_count == 3
    assert summary.saved_count == 1
    assert summary.skipped_duplicate == 2
    assert summary.skipped_blacklisted == 0
    assert summary.skipped_cooldown == 0
    assert len(db_session.scalars(select(Job)).all()) == 2


def test_ingestion_enforces_blacklist_by_company_name_domain_and_subdomain(
    db_session: Session,
) -> None:
    """Blocks listings matching blacklisted company names (ignoring legal suffixes) or domains."""
    db_session.add_all(
        [
            Blacklist(company_name="Spam Agency LLC", domain="spamagency.ge", reason="Spam"),
            Blacklist(company_name="NoDomain Corp", domain=None, reason="Bad fit"),
        ]
    )
    db_session.commit()

    batch = [
        # Exact domain match
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=10",
            company="Different Name",
            company_domain="spamagency.ge",
            email="hr@spamagency.ge",
        ),
        # Subdomain match
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=11",
            company="Subdomain Team",
            company_domain="careers.spamagency.ge",
            email="jobs@careers.spamagency.ge",
        ),
        # Normalized company name match (case + legal suffix stripped)
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=12",
            company="nodomain",
            company_domain="otherdomain.ge",
            email="hr@otherdomain.ge",
        ),
        # Eligible company
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=13",
            company="Clean Tech",
            company_domain="cleantech.ge",
            email="hr@cleantech.ge",
        ),
    ]

    summary = ingest_scraped_jobs(db_session, batch)
    assert summary.scraped_count == 4
    assert summary.saved_count == 1
    assert summary.skipped_blacklisted == 3
    assert summary.skipped_duplicate == 0
    assert summary.skipped_cooldown == 0


def test_ingestion_enforces_30_day_company_cooldown(db_session: Session) -> None:
    """Skips companies contacted within 30 days, while allowing expired or unsent entries."""
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    # 1. Sent 10 days ago -> WITHIN 30-day cooldown (by domain)
    recent_job = Job(
        title="Backend Dev",
        company="TBC Bank JSC",
        company_domain="tbcbank.ge",
        url="https://jobs.ge/ge/?view=jobs&id=201",
        description="Old job",
        source="jobs.ge",
        language="en",
    )
    # 2. Sent 45 days ago -> EXPIRED cooldown (eligible again)
    old_job = Job(
        title="Data Dev",
        company="Old Contact LLC",
        company_domain="oldcontact.ge",
        url="https://jobs.ge/ge/?view=jobs&id=202",
        description="Very old job",
        source="jobs.ge",
        language="en",
    )
    # 3. Draft / pending_approval only -> NEVER SENT (should NOT trigger cooldown)
    unsent_job = Job(
        title="Draft Role",
        company="Draft Co",
        company_domain="draftco.ge",
        url="https://jobs.ge/ge/?view=jobs&id=203",
        description="Draft only",
        source="jobs.ge",
        language="en",
    )
    db_session.add_all([recent_job, old_job, unsent_job])
    db_session.commit()

    db_session.add_all(
        [
            Application(
                job_id=recent_job.id,
                status=ApplicationStatus.SENT,
                send_mode_used=SendMode.APPROVE_QUEUE,
                sent_at=now - timedelta(days=10),
            ),
            Application(
                job_id=old_job.id,
                status=ApplicationStatus.GHOSTED,
                send_mode_used=SendMode.APPROVE_QUEUE,
                sent_at=now - timedelta(days=45),
            ),
            Application(
                job_id=unsent_job.id,
                status=ApplicationStatus.DRAFT,
                send_mode_used=SendMode.APPROVE_QUEUE,
                sent_at=None,
            ),
        ]
    )
    db_session.commit()

    batch = [
        # Blocked by recent sent domain
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=301",
            company="TBC Tech",
            company_domain="tbcbank.ge",
            email="careers@tbcbank.ge",
        ),
        # Blocked by recent sent normalized company name (even if Gmail used)
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=302",
            company="TBC Bank",
            company_domain=None,
            email="tbc.recruiting@gmail.com",
        ),
        # Allowed: previous send was 45 days ago (> 30)
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=303",
            company="Old Contact",
            company_domain="oldcontact.ge",
            email="hr@oldcontact.ge",
        ),
        # Allowed: previous application was only a draft (never sent)
        _make_scraped_job(
            url="https://jobs.ge/ge/?view=jobs&id=304",
            company="Draft Co",
            company_domain="draftco.ge",
            email="hr@draftco.ge",
        ),
    ]

    summary = ingest_scraped_jobs(db_session, batch, cooldown_days=30, now=now)
    assert summary.scraped_count == 4
    assert summary.saved_count == 2
    assert summary.skipped_cooldown == 2
    assert summary.skipped_duplicate == 0
    assert summary.skipped_blacklisted == 0


def test_ingestion_respects_runtime_cooldown_setting_from_db(db_session: Session) -> None:
    """Uses cooldown_days persisted in the runtime settings table when no explicit arg is passed."""
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    db_session.add(Setting(key="cooldown_days", value="5"))

    past_job = Job(
        title="Previous Role",
        company="Short Cooldown Co",
        company_domain="shortcooldown.ge",
        url="https://jobs.ge/ge/?view=jobs&id=401",
        description="Past role",
        source="jobs.ge",
        language="en",
    )
    db_session.add(past_job)
    db_session.commit()

    db_session.add(
        Application(
            job_id=past_job.id,
            status=ApplicationStatus.SENT,
            send_mode_used=SendMode.AUTOPILOT,
            sent_at=now - timedelta(days=7),
        )
    )
    db_session.commit()

    # 7 days > 5-day DB setting -> should be saved!
    summary = ingest_scraped_jobs(
        db_session,
        [
            _make_scraped_job(
                url="https://jobs.ge/ge/?view=jobs&id=402",
                company="Short Cooldown Co",
                company_domain="shortcooldown.ge",
                email="hr@shortcooldown.ge",
            )
        ],
        now=now,
    )
    assert summary.saved_count == 1
    assert summary.skipped_cooldown == 0
