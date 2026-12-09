"""FastAPI REST API routers for Jobunia."""

from app.routers.blacklist import router as blacklist_router
from app.routers.jobs import router as jobs_router
from app.routers.scrape import router as scrape_router
from app.routers.settings import router as settings_router

__all__ = ["blacklist_router", "jobs_router", "scrape_router", "settings_router"]
