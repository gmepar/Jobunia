"""FastAPI application entrypoint for Jobunia."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db, init_db
from app.routers import blacklist_router, jobs_router, scrape_router, settings_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema on application startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Automated Job Application, Dynamic Georgian/English CV Generation, "
            "and Tracking platform."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/health", tags=["health"])
    def health_check(db: Annotated[Session, Depends(get_db)]) -> dict[str, str | bool]:
        """Verify API liveness, SQLite connectivity, and active safety defaults."""
        db.execute(text("SELECT 1"))
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "database": "connected",
            "send_mode": settings.send_mode,
            "dry_run": settings.dry_run,
        }

    application.include_router(jobs_router)
    application.include_router(scrape_router)
    application.include_router(blacklist_router)
    application.include_router(settings_router)

    return application


app = create_app()
