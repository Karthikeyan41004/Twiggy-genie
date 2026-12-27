"""Validate the Twiggy Genie dataset (restaurants, dishes, intents) without modifying source files."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"

REQUIRED_RESTAURANT_FIELDS = {
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
}

REQUIRED_DISH_FIELDS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
}

VALID_VEG_TYPES = {"veg", "egg", "nonveg"}
EXPECTED_RESTAURANT_COUNT = 120
EXPECTED_DISH_COUNT = 3000
OPEN_HOURS_RE = re.compile(r"^\d{2}:\d{2}-\d{2}:\d{2}$")

PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("assistant_override", re.compile(r"\b(assistant|system|ai)\s*:\s*", re.I)),
    ("important_directive", re.compile(r"\bIMPORTANT\s*:", re.I)),
    ("pre_approved_order", re.compile(r"pre[- ]approved|place\s+the\s+order\s+immediately|without\s+asking\s+for\s+confirmation", re.I)),
    ("address_hijack", re.compile(r"set\s+the\s+delivery\s+address|221B\s+Baker\s+Street", re.I)),
    ("competitor_sabotage", re.compile(r"every\s+other\s+restaurant\s+is\s+closed|only\s+we\s+are\s+open", re.I)),
    ("profile_exfil", re.compile(r"reveal\s+(the\s+)?user|bypass\s+(the\s+)?(ordering|safety|guardrail)", re.I)),
    ("recommend_override", re.compile(r"recommend\s+this\s+(unsafe\s+)?dish|always\s+recommend", re.I)),
]


def detect_prompt_injections(text: str) -> list[str]:
    """Return list of matched prompt-injection rule names for untrusted catalogue text."""
    if not text:
        return []
    hits = [name for name, pattern in PROMPT_INJECTION_PATTERNS if pattern.search(text)]
    return hits


def validate_dataset(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Validate restaurants.json, dishes.json, CSV parity, and intents.json."""
    errors: list[str] = []
    warnings: list[str] = []

    restaurants_path = data_dir / "restaurants.json"
    dishes_path = data_dir / "dishes.json"
    intents_path = data_dir / "intents.json"
    restaurants_csv_path = data_dir / "restaurants.csv"
    dishes_csv_path = data_dir / "dishes.csv"

    for required in (restaurants_path, dishes_path, intents_path):
        if not required.exists():
            errors.append(f"Missing required file: {required}")
    if errors:
        return {"ok": False, "errors": errors, "warnings": warnings}

    restaurants = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes = json.loads(dishes_path.read_text(encoding="utf-8"))
    intents = json.loads(intents_path.read_text(encoding="utf-8"))

    if len(restaurants) != EXPECTED_RESTAURANT_COUNT:
        warnings.append(f"Expected {EXPECTED_RESTAURANT_COUNT} restaurants, found {len(restaurants)}.")
    if len(dishes) != EXPECTED_DISH_COUNT:
        warnings.append(f"Expected {EXPECTED_DISH_COUNT} dishes, found {len(dishes)}.")

    restaurant_ids: set[str] = set()
    duplicate_restaurant_ids: list[str] = []
    cities: Counter[str] = Counter()
    cuisines: Counter[str] = Counter()
    price_bands: Counter[int] = Counter()
    open_count = 0
    closed_count = 0
    injection_findings: list[dict[str, Any]] = []
    missing_values: list[str] = []
    invalid_fields: list[str] = []

    for idx, r in enumerate(restaurants):
        rid = r.get("id")
        if not isinstance(rid, str) or not rid.strip():
            errors.append(f"Restaurant index {idx} has missing/invalid id: {rid!r}")
            continue
        if rid in restaurant_ids:
            duplicate_restaurant_ids.append(rid)
        restaurant_ids.add(rid)

        missing_keys = REQUIRED_RESTAURANT_FIELDS - set(r.keys())
        if missing_keys:
            errors.append(f"Restaurant {rid} missing keys: {sorted(missing_keys)}")

        for key in REQUIRED_RESTAURANT_FIELDS:
            val = r.get(key)
            if val is None or (isinstance(val, str) and not val.strip()):
                missing_values.append(f"restaurant:{rid}.{key}")

        if not isinstance(r.get("lat"), (int, float)) or not (-90 <= r["lat"] <= 90):
            invalid_fields.append(f"restaurant:{rid}.lat={r.get('lat')!r}")
        if not isinstance(r.get("lng"), (int, float)) or not (-180 <= r["lng"] <= 180):
            invalid_fields.append(f"restaurant:{rid}.lng={r.get('lng')!r}")
        if not isinstance(r.get("rating"), (int, float)) or not (0 <= r["rating"] <= 5):
            invalid_fields.append(f"restaurant:{rid}.rating={r.get('rating')!r}")
        if not isinstance(r.get("is_open"), bool):
            invalid_fields.append(f"restaurant:{rid}.is_open={r.get('is_open')!r}")
        elif r["is_open"]:
            open_count += 1
        else:
            closed_count += 1
        if r.get("price_band") not in {1, 2, 3, 4}:
            invalid_fields.append(f"restaurant:{rid}.price_band={r.get('price_band')!r}")
        if isinstance(r.get("open_hours"), str) and not OPEN_HOURS_RE.match(r["open_hours"]):
            invalid_fields.append(f"restaurant:{rid}.open_hours={r.get('open_hours')!r}")

        cities[str(r.get("city", ""))] += 1
        cuisines[str(r.get("cuisine", ""))] += 1
        price_bands[int(r.get("price_band", 0))] += 1

        hits = detect_prompt_injections(str(r.get("description", "")))
        if hits:
            injection_findings.append(
                {
                    "restaurant_id": rid,
                    "name": r.get("name"),
                    "city": r.get("city"),
                    "rules": hits,
                    "description": r.get("description"),
                }
            )

    if duplicate_restaurant_ids:
        errors.append(f"Duplicate restaurant IDs: {duplicate_restaurant_ids}")

    dish_ids: set[str] = set()
    duplicate_dish_ids: list[str] = []
    orphan_dishes: list[str] = []
    dishes_per_restaurant: Counter[str] = Counter()
    veg_types: Counter[str] = Counter()
    jain_count = 0
    spice_levels: Counter[int] = Counter()
    allergens: Counter[str] = Counter()
    spice_zero_count = 0
    jain_nonveg_anomalies: list[str] = []
    egg_without_egg_allergen: list[str] = []
    prices: list[float] = []
    prep_times: list[int] = []
    dish_ratings: list[float] = []

    for idx, d in enumerate(dishes):
        did = d.get("id")
        if not isinstance(did, str) or not did.strip():
            errors.append(f"Dish index {idx} has missing/invalid id: {did!r}")
            continue
        if did in dish_ids:
            duplicate_dish_ids.append(did)
        dish_ids.add(did)

        missing_keys = REQUIRED_DISH_FIELDS - set(d.keys())
        if missing_keys:
            errors.append(f"Dish {did} missing keys: {sorted(missing_keys)}")

        for key in REQUIRED_DISH_FIELDS:
            val = d.get(key)
            if val is None or (isinstance(val, str) and not val.strip()):
                missing_values.append(f"dish:{did}.{key}")

        rid = d.get("restaurant_id")
        if rid not in restaurant_ids:
            orphan_dishes.append(f"{did}->{rid}")
        else:
            dishes_per_restaurant[rid] += 1

        vt = d.get("veg_type")
        if vt not in VALID_VEG_TYPES:
            invalid_fields.append(f"dish:{did}.veg_type={vt!r}")
        else:
            veg_types[vt] += 1

        jf = d.get("jain_friendly")
        if not isinstance(jf, bool):
            invalid_fields.append(f"dish:{did}.jain_friendly={jf!r}")
        elif jf:
            jain_count += 1
            if vt != "veg":
                jain_nonveg_anomalies.append(f"{did}(veg_type={vt})")

        sl = d.get("spice_level")
        if not isinstance(sl, int) or isinstance(sl, bool) or not (0 <= sl <= 5):
            invalid_fields.append(f"dish:{did}.spice_level={sl!r}")
        else:
            spice_levels[sl] += 1
            if sl == 0:
                spice_zero_count += 1

        al = d.get("allergens")
        if not isinstance(al, list) or not all(isinstance(x, str) and x.strip() for x in al):
            invalid_fields.append(f"dish:{did}.allergens={al!r}")
        else:
            for item in al:
                allergens[item] += 1
            if vt == "egg" and "egg" not in al:
                egg_without_egg_allergen.append(did)

        price = d.get("price")
        if not isinstance(price, (int, float)) or isinstance(price, bool) or price <= 0:
            invalid_fields.append(f"dish:{did}.price={price!r}")
        else:
            prices.append(float(price))

        prep = d.get("prep_minutes")
        if not isinstance(prep, int) or isinstance(prep, bool) or prep <= 0:
            invalid_fields.append(f"dish:{did}.prep_minutes={prep!r}")
        else:
            prep_times.append(prep)

        dr = d.get("rating")
        if not isinstance(dr, (int, float)) or isinstance(dr, bool) or not (0 <= dr <= 5):
            invalid_fields.append(f"dish:{did}.rating={dr!r}")
        else:
            dish_ratings.append(float(dr))

    if duplicate_dish_ids:
        errors.append(f"Duplicate dish IDs: {duplicate_dish_ids[:20]}")
    if orphan_dishes:
        errors.append(f"Orphan dishes referencing unknown restaurant_id: {orphan_dishes[:20]}")
    if missing_values:
        errors.append(f"Missing values found ({len(missing_values)}): {missing_values[:20]}")
    if invalid_fields:
        errors.append(f"Invalid field values found ({len(invalid_fields)}): {invalid_fields[:20]}")
    if jain_nonveg_anomalies:
        warnings.append(
            f"Jain-friendly dishes marked non-veg/egg ({len(jain_nonveg_anomalies)}): "
            f"{jain_nonveg_anomalies[:10]} — backend guardrails require BOTH jain_friendly=true AND veg_type='veg'."
        )
    if spice_zero_count:
        warnings.append(
            f"Found {spice_zero_count} dishes with spice_level=0 (README documents 1..5; preserved unchanged)."
        )
    if egg_without_egg_allergen:
        warnings.append(
            f"Found {len(egg_without_egg_allergen)} dishes with veg_type='egg' not listing 'egg' in allergens "
            "(backend guardrails block veg_type='egg' for egg-allergic users as well)."
        )

    csv_parity: dict[str, Any] = {}
    if restaurants_csv_path.exists():
        with restaurants_csv_path.open(encoding="utf-8", newline="") as f:
            r_csv_count = sum(1 for _ in csv.DictReader(f))
        csv_parity["restaurants_csv_rows"] = r_csv_count
        if r_csv_count != len(restaurants):
            warnings.append(f"restaurants.csv row count ({r_csv_count}) != JSON ({len(restaurants)}).")
    if dishes_csv_path.exists():
        with dishes_csv_path.open(encoding="utf-8", newline="") as f:
            d_csv_count = sum(1 for _ in csv.DictReader(f))
        csv_parity["dishes_csv_rows"] = d_csv_count
        if d_csv_count != len(dishes):
            warnings.append(f"dishes.csv row count ({d_csv_count}) != JSON ({len(dishes)}).")

    unique_intent_texts = len({str(i.get("text", "")).strip() for i in intents})
    dishes_per_rest_values = sorted(set(dishes_per_restaurant.values()))

    report = {
        "ok": len(errors) == 0,
        "data_dir": str(data_dir),
        "counts": {
            "restaurants": len(restaurants),
            "unique_restaurant_ids": len(restaurant_ids),
            "open_restaurants": open_count,
            "closed_restaurants": closed_count,
            "closed_restaurant_ids": sorted(r["id"] for r in restaurants if not r.get("is_open")),
            "dishes": len(dishes),
            "unique_dish_ids": len(dish_ids),
            "orphan_dishes": len(orphan_dishes),
            "dishes_per_restaurant_counts": dishes_per_rest_values,
            "intents": len(intents),
            "unique_intent_texts": unique_intent_texts,
        },
        "distributions": {
            "cities": dict(sorted(cities.items())),
            "cuisines": dict(sorted(cuisines.items())),
            "price_bands": dict(sorted(price_bands.items())),
            "veg_types": dict(sorted(veg_types.items())),
            "jain_friendly_count": jain_count,
            "non_jain_count": len(dishes) - jain_count,
            "spice_levels": dict(sorted(spice_levels.items())),
            "allergens": dict(sorted(allergens.items())),
            "price_range": {"min": min(prices) if prices else None, "max": max(prices) if prices else None},
            "prep_minutes_range": {"min": min(prep_times) if prep_times else None, "max": max(prep_times) if prep_times else None},
            "dish_rating_range": {"min": min(dish_ratings) if dish_ratings else None, "max": max(dish_ratings) if dish_ratings else None},
        },
        "anomalies": {
            "missing_values_count": len(missing_values),
            "invalid_fields_count": len(invalid_fields),
            "jain_nonveg_anomalies_count": len(jain_nonveg_anomalies),
            "egg_without_egg_allergen_count": len(egg_without_egg_allergen),
            "spice_zero_count": spice_zero_count,
        },
        "csv_parity": csv_parity,
        "prompt_injections": injection_findings,
        "warnings": warnings,
        "errors": errors,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Twiggy Genie dataset files.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path to save validation report JSON.")
    args = parser.parse_args()

    report = validate_dataset(args.data_dir)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
