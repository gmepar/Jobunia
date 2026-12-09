"""FastAPI TestClient tests for jobs, blacklist, settings, and scrape routers."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.main as main_module
import app.models  # noqa: F401
from app.database import Base, get_db
from app.models.job import Job
from app.routers.scrape import ScraperFactory, get_scraper_registry
from app.scrapers.base import BaseScraper, ScrapedJob


class FakeScraper(BaseScraper):
    """Deterministic in-memory scraper used by router tests."""

    def __init__(
        self,
        source_name: str,
        items: list[ScrapedJob],
        captured_calls: list[tuple[str, list[str] | None, int]],
    ) -> None:
        self.source_name = source_name
        self._items = items
        self._captured_calls = captured_calls

    def scrape(
        self,
        keywords: list[str] | None = None,
        limit: int = 30,
    ) -> list[ScrapedJob]:
        self._captured_calls.append((self.source_name, keywords, limit))
        return self._items[:limit]


ScrapeCall = tuple[str, list[str] | None, int]
ApiContext = tuple[TestClient, sessionmaker[Session], list[ScrapeCall]]


@pytest.fixture()
def api_context(tmp_path: Path) -> Generator[ApiContext, None, None]:
    """Create a FastAPI TestClient wired to an isolated SQLite DB and mock scrapers."""
    db_file = tmp_path / "test_routers.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
        class_=Session,
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    captured_calls: list[tuple[str, list[str] | None, int]] = []
    mock_jobs_ge = [
        ScrapedJob(
            title="უფროსი Python დეველოპერი",
            company="თიბისი ბანკი",
            company_domain="tbcbank.ge",
            url="https://jobs.ge/ge/?view=jobs&id=901",
            description="FastAPI და PostgreSQL პროექტები თბილისში.",
            email="careers@tbcbank.ge",
            source="jobs.ge",
            language="ka",
        ),
        ScrapedJob(
            title="Spam Role",
            company="Blocked Corp",
            company_domain="blocked.ge",
            url="https://jobs.ge/ge/?view=jobs&id=902",
            description="Blocked listing.",
            email="hr@blocked.ge",
            source="jobs.ge",
            language="en",
        ),
    ]
    mock_hr_ge = [
        ScrapedJob(
            title="Backend Data Engineer",
            company="Sweeft Digital",
            company_domain="sweeftdigital.com",
            url="https://www.hr.ge/announcement/701/backend-data-engineer",
            description="Python, SQL, and BigQuery pipeline engineering.",
            email="talent@sweeftdigital.com",
            source="hr.ge",
            language="en",
        ),
    ]

    def override_registry() -> dict[str, ScraperFactory]:
        return {
            "jobs.ge": lambda: FakeScraper("jobs.ge", mock_jobs_ge, captured_calls),
            "hr.ge": lambda: FakeScraper("hr.ge", mock_hr_ge, captured_calls),
        }

    test_app = main_module.create_app()
    test_app.dependency_overrides[get_db] = override_get_db
    test_app.dependency_overrides[get_scraper_registry] = override_registry

    original_init_db = main_module.init_db
    main_module.init_db = lambda: Base.metadata.create_all(bind=test_engine)
    try:
        with TestClient(test_app) as client:
            yield client, testing_session_local, captured_calls
    finally:
        main_module.init_db = original_init_db
        test_app.dependency_overrides.clear()
        test_engine.dispose()


def test_jobs_router_filtering_search_pagination_and_delete(api_context: ApiContext) -> None:
    """GET /api/jobs supports filters, search, pagination; GET/DELETE handle 200/204/404."""
    client, session_factory, _ = api_context

    with session_factory() as db:
        db.add_all(
            [
                Job(
                    title="უფროსი Python დეველოპერი",
                    company="თიბისი ბანკი",
                    company_domain="tbcbank.ge",
                    url="https://jobs.ge/ge/?view=jobs&id=1",
                    description="FastAPI და SQL სერვისები.",
                    source="jobs.ge",
                    language="ka",
                    match_score=9,
                ),
                Job(
                    title="Frontend TypeScript Engineer",
                    company="Bog Tech",
                    company_domain="bog.ge",
                    url="https://www.hr.ge/announcement/2/frontend",
                    description="React and Tailwind UI engineering.",
                    source="hr.ge",
                    language="en",
                    match_score=6,
                ),
                Job(
                    title="AI Data Engineer",
                    company="Caucasus AI",
                    company_domain="caucasus.ai",
                    url="https://jobs.ge/en/?view=jobs&id=3",
                    description="Python LLM evaluation pipelines.",
                    source="jobs.ge",
                    language="en",
                    match_score=8,
                ),
            ]
        )
        db.commit()

    # Filter by source and min_score
    resp = client.get("/api/jobs", params={"source": "jobs.ge", "min_score": 8})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2

    # Filter by Georgian language & search query
    ka_resp = client.get("/api/jobs", params={"language": "ka", "q": "თიბისი"})
    assert ka_resp.status_code == 200
    ka_data = ka_resp.json()
    assert ka_data["total"] == 1
    job_id = ka_data["items"][0]["id"]
    assert ka_data["items"][0]["title"] == "უფროსი Python დეველოპერი"

    # Pagination
    page_resp = client.get("/api/jobs", params={"limit": 1, "offset": 1})
    assert page_resp.status_code == 200
    page_data = page_resp.json()
    assert page_data["total"] == 3
    assert len(page_data["items"]) == 1
    assert page_data["limit"] == 1
    assert page_data["offset"] == 1

    # Get by ID
    detail_resp = client.get(f"/api/jobs/{job_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["id"] == job_id

    # Delete by ID and verify 404 thereafter
    del_resp = client.delete(f"/api/jobs/{job_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.delete(f"/api/jobs/{job_id}").status_code == 404


def test_blacklist_router_crud_and_conflict(api_context: ApiContext) -> None:
    """POST/GET/DELETE /api/blacklist manage entries and reject duplicate domains with 409."""
    client, _, _ = api_context

    create_resp = client.post(
        "/api/blacklist",
        json={"company_name": "Spam Corp", "domain": "  SPAM.GE ", "reason": "No replies"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["domain"] == "spam.ge"
    entry_id = created["id"]

    # Duplicate domain returns 409 Conflict
    dup_resp = client.post(
        "/api/blacklist",
        json={"company_name": "Spam Duplicate", "domain": "spam.ge"},
    )
    assert dup_resp.status_code == 409

    # List returns created entry
    list_resp = client.get("/api/blacklist")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # Delete entry
    del_resp = client.delete(f"/api/blacklist/{entry_id}")
    assert del_resp.status_code == 204
    assert client.delete(f"/api/blacklist/{entry_id}").status_code == 404
    assert client.get("/api/blacklist").json() == []


def test_settings_router_reads_defaults_updates_toggles_and_validates(
    api_context: ApiContext,
) -> None:
    """GET/PUT /api/settings expose safe defaults, persist updates, and validate toggles."""
    client, _, _ = api_context

    initial = client.get("/api/settings")
    assert initial.status_code == 200
    settings_map = {item["key"]: item["value"] for item in initial.json()}
    assert settings_map["send_mode"] == "approve_queue"
    assert settings_map["dry_run"] == "true"
    assert settings_map["daily_limit"] == "15"

    # Update valid runtime toggles
    assert client.put("/api/settings/send_mode", json={"value": "autopilot"}).status_code == 200
    assert client.put("/api/settings/dry_run", json={"value": "false"}).status_code == 200
    assert client.put("/api/settings/daily_limit", json={"value": "25"}).status_code == 200
    assert (
        client.put("/api/settings/keywords", json={"value": "python, fastapi"}).status_code == 200
    )

    updated = {item["key"]: item["value"] for item in client.get("/api/settings").json()}
    assert updated["send_mode"] == "autopilot"
    assert updated["dry_run"] == "false"
    assert updated["daily_limit"] == "25"
    assert updated["keywords"] == "python, fastapi"

    # Invalid values return 422
    assert client.put("/api/settings/send_mode", json={"value": "turbo"}).status_code == 422
    assert client.put("/api/settings/dry_run", json={"value": "yes"}).status_code == 422
    assert client.put("/api/settings/daily_limit", json={"value": "0"}).status_code == 422


def test_scrape_run_router_executes_scrapers_guardrails_and_runtime_keywords(
    api_context: ApiContext,
) -> None:
    """POST /api/scrape/run runs mocked scrapers, guardrails, and saved runtime keywords."""
    client, _, captured_calls = api_context

    # Seed blacklist entry and runtime keywords setting
    assert (
        client.post(
            "/api/blacklist",
            json={"company_name": "Blocked Corp", "domain": "blocked.ge"},
        ).status_code
        == 201
    )
    assert client.put("/api/settings/keywords", json={"value": "python, data"}).status_code == 200

    # First run: scrapes 3 total -> 1 blacklisted, 2 saved
    first_resp = client.post("/api/scrape/run", json={"sources": ["jobs.ge", "hr.ge"]})
    assert first_resp.status_code == 200
    first_summary = first_resp.json()
    assert first_summary["sources_run"] == ["jobs.ge", "hr.ge"]
    assert first_summary["scraped_count"] == 3
    assert first_summary["saved_count"] == 2
    assert first_summary["skipped_blacklisted"] == 1
    assert first_summary["skipped_duplicate"] == 0
    assert first_summary["skipped_cooldown"] == 0
    assert first_summary["errors"] == []

    # Verify runtime keywords setting was forwarded automatically
    assert captured_calls[0] == ("jobs.ge", ["python", "data"], 30)
    assert captured_calls[1] == ("hr.ge", ["python", "data"], 30)

    # Second run: 2 already saved become duplicates, 1 remains blacklisted
    second_resp = client.post("/api/scrape/run", json={"keywords": ["fastapi"]})
    assert second_resp.status_code == 200
    second_summary = second_resp.json()
    assert second_summary["scraped_count"] == 3
    assert second_summary["saved_count"] == 0
    assert second_summary["skipped_duplicate"] == 2
    assert second_summary["skipped_blacklisted"] == 1

    # Unsupported source returns 400
    bad_resp = client.post("/api/scrape/run", json={"sources": ["unknown.ge"]})
    assert bad_resp.status_code == 400
