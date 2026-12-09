"""REST API router for querying and managing scraped jobs."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.job import Job
from app.schemas.job import JobRead

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobListResponse(BaseModel):
    """Paginated response envelope for job listings."""

    items: list[JobRead]
    total: int
    limit: int
    offset: int


@router.get("", response_model=JobListResponse)
def list_jobs(
    db: Annotated[Session, Depends(get_db)],
    source: str | None = Query(default=None, description="Filter by source (e.g. jobs.ge, hr.ge)"),
    language: str | None = Query(default=None, description="Filter by language (e.g. ka, en)"),
    min_score: int | None = Query(default=None, ge=1, le=10, description="Minimum AI match score"),
    q: str | None = Query(default=None, description="Case-insensitive search across title/company"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> JobListResponse:
    """List scraped vacancies with optional filtering, search, and pagination."""
    filters = []

    if source:
        filters.append(Job.source == source.strip())
    if language:
        filters.append(Job.language == language.strip().lower())
    if min_score is not None:
        filters.append(Job.match_score.is_not(None))
        filters.append(Job.match_score >= min_score)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Job.title.ilike(pattern),
                Job.company.ilike(pattern),
                Job.description.ilike(pattern),
            )
        )

    count_stmt = select(func.count(Job.id)).where(*filters)
    total = int(db.scalar(count_stmt) or 0)

    items_stmt = (
        select(Job)
        .where(*filters)
        .order_by(Job.scraped_at.desc(), Job.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = db.scalars(items_stmt).all()

    return JobListResponse(
        items=[JobRead.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobRead)
def get_job(
    job_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> JobRead:
    """Retrieve a single job vacancy by ID."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    return JobRead.model_validate(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Delete a job vacancy by ID."""
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    db.delete(job)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
