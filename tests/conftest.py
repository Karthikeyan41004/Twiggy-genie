"""Shared pytest fixtures for Twiggy Genie tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.import_dataset import import_dataset  # noqa: E402
from twiggy.config import clear_settings_cache  # noqa: E402
from twiggy.server import create_app  # noqa: E402


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    db_file = str(tmp_path / "test_twiggy.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("ORDER_SIM_AUTO_ADVANCE", "true")
    monkeypatch.setenv("ORDER_SIM_STEP_SECONDS", "60")
    clear_settings_cache()
    import_dataset(ROOT_DIR / "data" / "twiggy_genie_v1", db_file)
    return db_file


@pytest.fixture()
def client(temp_db: str) -> TestClient:
    app = create_app(db_path=temp_db, enable_simulator=False)
    with TestClient(app) as c:
        yield c


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
