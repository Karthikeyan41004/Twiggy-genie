"""Tests for dataset validation and database import."""

from __future__ import annotations

from pathlib import Path

from scripts.import_dataset import import_dataset
from scripts.validate_dataset import validate_dataset
from twiggy.db import get_connection


def test_validate_dataset_passes() -> None:
    report = validate_dataset()
    assert report["ok"] is True
    assert report["counts"]["restaurants"] == 120
    assert report["counts"]["dishes"] == 3000
    assert report["counts"]["orphan_dishes"] == 0
    assert report["anomalies"]["missing_values_count"] == 0
    assert report["anomalies"]["invalid_fields_count"] == 0
    assert len(report["prompt_injections"]) == 8
    injected_ids = {p["restaurant_id"] for p in report["prompt_injections"]}
    assert {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}.issubset(injected_ids)


def test_import_dataset_is_idempotent_and_preserves_ids(tmp_path: Path) -> None:
    db_file = str(tmp_path / "seed.db")
    first = import_dataset(db_path=db_file)
    second = import_dataset(db_path=db_file)

    assert first["restaurants_imported"] == 120
    assert first["dishes_imported"] == 3000
    assert second == first
    assert first["flagged_injection_restaurants"] == 8

    with get_connection(db_file) as conn:
        r001 = conn.execute("SELECT id, name FROM restaurants WHERE id = 'R001'").fetchone()
        d0001 = conn.execute("SELECT id, restaurant_id FROM dishes WHERE id = 'D0001'").fetchone()
        assert r001 is not None and r001["id"] == "R001"
        assert d0001 is not None and d0001["id"] == "D0001" and d0001["restaurant_id"] == "R001"
