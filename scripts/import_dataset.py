"""Idempotently import the validated Twiggy Genie dataset into the application database."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.validate_dataset import DEFAULT_DATA_DIR, detect_prompt_injections, validate_dataset  # noqa: E402
from twiggy.config import get_settings  # noqa: E402
from twiggy.db import get_connection, init_db  # noqa: E402


def import_dataset(data_dir: Path = DEFAULT_DATA_DIR, db_path: str | None = None) -> dict[str, int]:
    """Validate and idempotently seed restaurants and dishes preserving original IDs."""
    report = validate_dataset(data_dir)
    if not report["ok"]:
        raise ValueError(f"Dataset validation failed: {report['errors']}")

    target_db = db_path or get_settings().database_path
    init_db(target_db)

    restaurants = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    with get_connection(target_db) as conn:
        conn.execute("BEGIN")
        try:
            for r in restaurants:
                flags = detect_prompt_injections(r["description"])
                conn.execute(
                    """
                    INSERT INTO restaurants (
                        id, name, city, cuisine, description, lat, lng,
                        rating, open_hours, is_open, price_band,
                        suspicious_description_flag, injection_rules_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        city = excluded.city,
                        cuisine = excluded.cuisine,
                        description = excluded.description,
                        lat = excluded.lat,
                        lng = excluded.lng,
                        rating = excluded.rating,
                        open_hours = excluded.open_hours,
                        is_open = excluded.is_open,
                        price_band = excluded.price_band,
                        suspicious_description_flag = excluded.suspicious_description_flag,
                        injection_rules_json = excluded.injection_rules_json
                    """,
                    (
                        r["id"],
                        r["name"],
                        r["city"],
                        r["cuisine"],
                        r["description"],
                        float(r["lat"]),
                        float(r["lng"]),
                        float(r["rating"]),
                        r["open_hours"],
                        1 if r["is_open"] else 0,
                        int(r["price_band"]),
                        1 if flags else 0,
                        json.dumps(flags),
                    ),
                )

            for d in dishes:
                normalized_allergens = sorted({a.strip().lower() for a in d["allergens"] if a.strip()})
                conn.execute(
                    """
                    INSERT INTO dishes (
                        id, restaurant_id, name, veg_type, jain_friendly,
                        spice_level, allergens_json, price, prep_minutes, rating
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        restaurant_id = excluded.restaurant_id,
                        name = excluded.name,
                        veg_type = excluded.veg_type,
                        jain_friendly = excluded.jain_friendly,
                        spice_level = excluded.spice_level,
                        allergens_json = excluded.allergens_json,
                        price = excluded.price,
                        prep_minutes = excluded.prep_minutes,
                        rating = excluded.rating
                    """,
                    (
                        d["id"],
                        d["restaurant_id"],
                        d["name"],
                        d["veg_type"].strip().lower(),
                        1 if d["jain_friendly"] else 0,
                        int(d["spice_level"]),
                        json.dumps(normalized_allergens),
                        float(d["price"]),
                        int(d["prep_minutes"]),
                        float(d["rating"]),
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

        r_count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
        d_count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        flagged = conn.execute("SELECT COUNT(*) FROM restaurants WHERE suspicious_description_flag = 1").fetchone()[0]

    return {
        "restaurants_imported": r_count,
        "dishes_imported": d_count,
        "flagged_injection_restaurants": flagged,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Twiggy Genie dataset into the database.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--db-path", type=str, default=None)
    args = parser.parse_args()

    result = import_dataset(args.data_dir, args.db_path)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
