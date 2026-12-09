"""REST API router for triggering Georgian job board scrapes and ingestion."""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.settings import Setting
from app.scrapers.base import BaseScraper, ScrapedJob
from app.scrapers.hr_ge import HrGeScraper
from app.scrapers.jobs_ge import JobsGeScraper
from app.services.job_ingestion import IngestionSummary, ingest_scraped_jobs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/scrape", tags=["scrape"])

ScraperFactory = Callable[[], BaseScraper]
DEFAULT_SOURCES: list[str] = ["jobs.ge", "hr.ge"]


class ScrapeRunRequest(BaseModel):
    """Optional parameters controlling which job boards and keywords to scrape."""

    sources: list[str] | None = Field(
        default=None,
        description="Sources to scrape (defaults to ['jobs.ge', 'hr.ge']).",
    )
    keywords: list[str] | None = Field(
        default=None,
        description="Optional keyword filter list; falls back to runtime 'keywords' setting.",
    )
    limit_per_source: int = Field(default=30, ge=1, le=100)


class ScrapeRunResponse(IngestionSummary):
    """Structured summary of a scrape and guardrail ingestion run."""

    sources_run: list[str]
    errors: list[str] = Field(default_factory=list)


def get_scraper_registry() -> dict[str, ScraperFactory]:
    """Return mapping of supported source names to scraper factories."""
    return {
        "jobs.ge": JobsGeScraper,
        "hr.ge": HrGeScraper,
    }


def _resolve_keywords(db: Session, requested: list[str] | None) -> list[str] | None:
    """Use explicitly requested keywords, or fall back to persisted runtime settings."""
    if requested is not None:
        cleaned = [kw.strip() for kw in requested if kw and kw.strip()]
        return cleaned or None

    setting_row = db.get(Setting, "keywords")
    if setting_row and setting_row.value.strip():
        parsed = [kw.strip() for kw in setting_row.value.split(",") if kw.strip()]
        return parsed or None

    return None


@router.post("/run", response_model=ScrapeRunResponse)
def run_scrape(
    db: Annotated[Session, Depends(get_db)],
    registry: Annotated[dict[str, ScraperFactory], Depends(get_scraper_registry)],
    payload: ScrapeRunRequest | None = None,
) -> ScrapeRunResponse:
    """Run selected job-board scrapers and ingest eligible listings into SQLite."""
    request = payload or ScrapeRunRequest()
    requested_sources = request.sources if request.sources is not None else DEFAULT_SOURCES
    normalized_sources = [src.strip().lower() for src in requested_sources if src and src.strip()]

    if not normalized_sources:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one source must be specified.",
        )

    unsupported = [src for src in normalized_sources if src not in registry]
    if unsupported:
        supported = ", ".join(sorted(registry.keys()))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported source(s): {', '.join(unsupported)}. Supported: {supported}",
        )

    keywords = _resolve_keywords(db, request.keywords)
    collected_jobs: list[ScrapedJob] = []
    sources_run: list[str] = []
    errors: list[str] = []

    for source_name in dict.fromkeys(normalized_sources):
        scraper = registry[source_name]()
        sources_run.append(source_name)
        try:
            items = scraper.scrape(keywords=keywords, limit=request.limit_per_source)
            collected_jobs.extend(items)
        except Exception as exc:
            logger.exception("Scraper '%s' failed during scrape run", source_name)
            errors.append(f"{source_name}: {exc}")

    summary = ingest_scraped_jobs(db, collected_jobs)
    return ScrapeRunResponse(
        scraped_count=summary.scraped_count,
        saved_count=summary.saved_count,
        skipped_duplicate=summary.skipped_duplicate,
        skipped_blacklisted=summary.skipped_blacklisted,
        skipped_cooldown=summary.skipped_cooldown,
        sources_run=sources_run,
        errors=errors,
    )
