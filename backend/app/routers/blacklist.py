"""REST API router for managing blacklisted companies and domains."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.blacklist import Blacklist
from app.schemas.blacklist import BlacklistCreate, BlacklistRead

router = APIRouter(prefix="/api/blacklist", tags=["blacklist"])


@router.get("", response_model=list[BlacklistRead])
def list_blacklist(
    db: Annotated[Session, Depends(get_db)],
) -> list[BlacklistRead]:
    """Return all blacklisted companies and domains ordered newest first."""
    stmt = select(Blacklist).order_by(Blacklist.created_at.desc(), Blacklist.id.desc())
    rows = db.scalars(stmt).all()
    return [BlacklistRead.model_validate(row) for row in rows]


@router.post("", response_model=BlacklistRead, status_code=status.HTTP_201_CREATED)
def create_blacklist_entry(
    payload: BlacklistCreate,
    db: Annotated[Session, Depends(get_db)],
) -> BlacklistRead:
    """Add a company or domain to the outbound exclusion blacklist."""
    if payload.domain:
        existing = db.scalar(select(Blacklist).where(Blacklist.domain == payload.domain))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Domain '{payload.domain}' is already blacklisted",
            )

    entry = Blacklist(
        company_name=payload.company_name.strip(),
        domain=payload.domain,
        reason=payload.reason.strip() if payload.reason else None,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return BlacklistRead.model_validate(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_blacklist_entry(
    entry_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Remove an entry from the blacklist by ID."""
    entry = db.get(Blacklist, entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blacklist entry {entry_id} not found",
        )
    db.delete(entry)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
