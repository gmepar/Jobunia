"""Job ingestion pipeline enforcing deduplication, blacklist, and company cooldown guardrails."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings as app_settings
from app.models.application import Application, ApplicationStatus
from app.models.blacklist import Blacklist
from app.models.job import Job
from app.models.settings import Setting
from app.scrapers.base import ScrapedJob
from app.scrapers.utils import extract_company_domain, normalize_company_name

SENT_APPLICATION_STATUSES: tuple[ApplicationStatus, ...] = (
    ApplicationStatus.SENT,
    ApplicationStatus.ACKNOWLEDGED,
    ApplicationStatus.INTERVIEW,
    ApplicationStatus.REJECTED,
    ApplicationStatus.GHOSTED,
)


class IngestionSummary(BaseModel):
    """Structured counters returned after ingesting scraped vacancies."""

    scraped_count: int = 0
    saved_count: int = 0
    skipped_duplicate: int = 0
    skipped_blacklisted: int = 0
    skipped_cooldown: int = 0


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or aware datetimes to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _normalize_domain(domain: str | None) -> str | None:
    if not domain:
        return None
    cleaned = domain.strip().lower().removeprefix("www.")
    return cleaned or None


def get_effective_cooldown_days(db: Session) -> int:
    """Resolve cooldown days from runtime DB settings with fallback to environment config."""
    row = db.get(Setting, "cooldown_days")
    if row is not None:
        try:
            parsed = int(row.value.strip())
            if parsed >= 0:
                return parsed
        except ValueError:
            pass
    return app_settings.cooldown_days


def _load_blacklist_sets(db: Session) -> tuple[set[str], set[str]]:
    """Return (blocked_domains, blocked_normalized_companies) from the blacklist table."""
    entries = db.scalars(select(Blacklist)).all()
    blocked_domains: set[str] = set()
    blocked_companies: set[str] = set()

    for entry in entries:
        domain = _normalize_domain(entry.domain)
        if domain:
            blocked_domains.add(domain)
        company_norm = normalize_company_name(entry.company_name)
        if company_norm:
            blocked_companies.add(company_norm)

    return blocked_domains, blocked_companies


def _load_cooldown_sets(
    db: Session,
    *,
    cooldown_days: int,
    reference_time: datetime,
) -> tuple[set[str], set[str]]:
    """Return (cooldown_domains, cooldown_normalized_companies) contacted within cooldown window."""
    if cooldown_days <= 0:
        return set(), set()

    cutoff = _ensure_utc(reference_time) - timedelta(days=cooldown_days)

    stmt = (
        select(Application.sent_at, Job.company, Job.company_domain)
        .join(Job, Application.job_id == Job.id)
        .where(
            Application.sent_at.is_not(None),
            Application.status.in_(SENT_APPLICATION_STATUSES),
        )
    )

    cooldown_domains: set[str] = set()
    cooldown_companies: set[str] = set()

    for sent_at, company, company_domain in db.execute(stmt).all():
        if sent_at is None:
            continue
        if _ensure_utc(sent_at) < cutoff:
            continue

        domain = _normalize_domain(company_domain)
        if domain:
            cooldown_domains.add(domain)
        company_norm = normalize_company_name(company)
        if company_norm:
            cooldown_companies.add(company_norm)

    return cooldown_domains, cooldown_companies


def _domain_matches_set(domain: str | None, blocked_or_cooled: set[str]) -> bool:
    if not domain:
        return False
    if domain in blocked_or_cooled:
        return True
    return any(domain.endswith(f".{target}") for target in blocked_or_cooled)


def ingest_scraped_jobs(
    db: Session,
    scraped_jobs: Sequence[ScrapedJob],
    *,
    cooldown_days: int | None = None,
    now: datetime | None = None,
) -> IngestionSummary:
    """Persist eligible scraped jobs while enforcing dedup, blacklist, and cooldown guardrails."""
    summary = IngestionSummary(scraped_count=len(scraped_jobs))
    if not scraped_jobs:
        return summary

    reference_time = _ensure_utc(now or datetime.now(UTC))
    effective_cooldown = (
        cooldown_days if cooldown_days is not None else get_effective_cooldown_days(db)
    )

    existing_urls: set[str] = set(db.scalars(select(Job.url)).all())
    blocked_domains, blocked_companies = _load_blacklist_sets(db)
    cooldown_domains, cooldown_companies = _load_cooldown_sets(
        db,
        cooldown_days=effective_cooldown,
        reference_time=reference_time,
    )

    new_jobs: list[Job] = []

    for item in scraped_jobs:
        clean_url = item.url.strip()
        if not clean_url or clean_url in existing_urls:
            summary.skipped_duplicate += 1
            continue

        resolved_domain = _normalize_domain(item.company_domain) or extract_company_domain(
            email=item.email,
            url=clean_url,
        )
        normalized_company = normalize_company_name(item.company)

        if _domain_matches_set(resolved_domain, blocked_domains) or (
            normalized_company and normalized_company in blocked_companies
        ):
            summary.skipped_blacklisted += 1
            continue

        if _domain_matches_set(resolved_domain, cooldown_domains) or (
            normalized_company and normalized_company in cooldown_companies
        ):
            summary.skipped_cooldown += 1
            continue

        new_jobs.append(
            Job(
                title=item.title.strip(),
                company=item.company.strip(),
                company_domain=resolved_domain,
                url=clean_url,
                description=item.description.strip(),
                email=item.email.strip().lower() if item.email else None,
                source=item.source.strip(),
                language=item.language.strip() or "ka",
            )
        )
        existing_urls.add(clean_url)
        summary.saved_count += 1

    if new_jobs:
        db.add_all(new_jobs)
        db.commit()

    return summary
