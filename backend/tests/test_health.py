"""Unit tests for FastAPI health endpoint, CORS, and startup DB initialization."""

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

import app.main as main_module
import app.models  # noqa: F401
from app.database import Base, get_db


def test_health_endpoint_returns_ok_and_defaults(tmp_path: Path) -> None:
    """GET /api/health returns 200 with connected DB status and safe defaults."""
    db_file = tmp_path / "test_health.db"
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

    test_app = main_module.create_app()
    test_app.dependency_overrides[get_db] = override_get_db

    # Patch init_db for this test so startup uses the temporary SQLite engine.
    original_init_db = main_module.init_db
    main_module.init_db = lambda: Base.metadata.create_all(bind=test_engine)
    try:
        with TestClient(test_app) as client:
            response = client.get("/api/health")
            assert response.status_code == 200
            payload = response.json()
            assert payload["status"] == "ok"
            assert payload["service"] == "Jobunia"
            assert payload["database"] == "connected"
            assert payload["send_mode"] == "approve_queue"
            assert payload["dry_run"] is True

            # Verify all core tables exist after startup initialization.
            table_names = set(inspect(test_engine).get_table_names())
            assert {"jobs", "applications", "blacklist", "settings"}.issubset(table_names)
    finally:
        main_module.init_db = original_init_db
        test_app.dependency_overrides.clear()
        test_engine.dispose()


def test_cors_allows_configured_frontend_origin(tmp_path: Path) -> None:
    """CORS headers permit requests from the configured local Vite origin."""
    db_file = tmp_path / "test_cors.db"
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

    test_app = main_module.create_app()
    test_app.dependency_overrides[get_db] = override_get_db

    original_init_db = main_module.init_db
    main_module.init_db = lambda: Base.metadata.create_all(bind=test_engine)
    try:
        with TestClient(test_app) as client:
            response = client.get(
                "/api/health",
                headers={"Origin": "http://localhost:5173"},
            )
            assert response.status_code == 200
            assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    finally:
        main_module.init_db = original_init_db
        test_app.dependency_overrides.clear()
        test_engine.dispose()
