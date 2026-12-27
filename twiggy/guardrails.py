"""Hard backend guardrails: diet, allergens (fail-closed), budget approval, and ETA math."""

from __future__ import annotations

import math
from typing import Iterable

KNOWN_ALLERGENS: frozenset[str] = frozenset(
    {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
)

ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "peanut": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "tree_nut": "tree_nut",
    "nuts": "tree_nut",
    "nut": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
}

VALID_DIETS: frozenset[str] = frozenset({"veg", "jain", "eggetarian", "nonveg"})

CITY_COORDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def normalize_city(city: str | None) -> str:
    if not city:
        return "Bengaluru"
    cleaned = city.strip().lower()
    aliases = {
        "bangalore": "Bengaluru",
        "bengaluru": "Bengaluru",
        "blr": "Bengaluru",
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "delhi": "Delhi",
        "new delhi": "Delhi",
        "hyderabad": "Hyderabad",
        "hyd": "Hyderabad",
        "chennai": "Chennai",
        "madras": "Chennai",
        "pune": "Pune",
    }
    if cleaned in aliases:
        return aliases[cleaned]
    return city.strip().title()


def city_default_coords(city: str) -> tuple[float, float]:
    return CITY_COORDS.get(normalize_city(city), CITY_COORDS["Bengaluru"])


def normalize_diet(diet: str | None) -> str:
    if not diet:
        return "veg"
    cleaned = diet.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    aliases = {
        "veg": "veg",
        "vegetarian": "veg",
        "pureveg": "veg",
        "jain": "jain",
        "jainfriendly": "jain",
        "egg": "eggetarian",
        "eggetarian": "eggetarian",
        "eggitarian": "eggetarian",
        "nonveg": "nonveg",
        "nonvegetarian": "nonveg",
    }
    if cleaned not in aliases:
        raise ValueError(f"Unsupported diet '{diet}'. Must be one of: {sorted(VALID_DIETS)}.")
    return aliases[cleaned]


def normalize_allergens(allergens: Iterable[str] | None) -> list[str]:
    if not allergens:
        return []
    result: set[str] = set()
    for raw in allergens:
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip().lower()
        if not cleaned:
            continue
        mapped = ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))
        result.add(mapped)
    return sorted(result)


def find_unknown_allergens(allergens: Iterable[str] | None) -> list[str]:
    normalized = normalize_allergens(allergens)
    return [a for a in normalized if a not in KNOWN_ALLERGENS]


def is_dish_diet_safe(veg_type: str, jain_friendly: bool, user_diet: str) -> tuple[bool, str | None]:
    """Enforce diet compatibility in backend code."""
    diet = normalize_diet(user_diet)
    vt = veg_type.strip().lower()
    if diet == "jain":
        if not (jain_friendly and vt == "veg"):
            return False, "Not Jain-friendly (Jain users may only order jain_friendly vegetarian dishes)."
    elif diet == "veg":
        if vt != "veg":
            return False, f"Violates vegetarian diet (dish is '{vt}')."
    elif diet == "eggetarian":
        if vt not in {"veg", "egg"}:
            return False, f"Violates eggetarian diet (dish is '{vt}')."
    elif diet == "nonveg":
        if vt not in {"veg", "egg", "nonveg"}:
            return False, f"Unrecognized veg_type '{vt}' (fail closed)."
    return True, None


def is_dish_allergen_safe(
    dish_allergens: Iterable[str],
    dish_veg_type: str,
    blocked_allergens: Iterable[str],
) -> tuple[bool, str | None]:
    """Enforce allergen exclusions with fail-closed semantics for unknown allergens."""
    blocked = normalize_allergens(blocked_allergens)
    if not blocked:
        return True, None

    unknown = [a for a in blocked if a not in KNOWN_ALLERGENS]
    if unknown:
        return (
            False,
            f"Unknown allergen(s) {unknown} are not verified in catalogue metadata; failing closed for safety.",
        )

    dish_set = set(normalize_allergens(dish_allergens))
    if dish_veg_type.strip().lower() == "egg":
        dish_set.add("egg")

    conflicts = sorted(dish_set.intersection(blocked))
    if conflicts:
        return False, f"Contains blocked allergen(s): {', '.join(conflicts)}."
    return True, None


def check_dish_safety(
    *,
    veg_type: str,
    jain_friendly: bool,
    dish_allergens: Iterable[str],
    user_diet: str,
    user_allergens: Iterable[str],
    extra_excluded_allergens: Iterable[str] | None = None,
) -> tuple[bool, list[str]]:
    """Combined diet + allergen guardrail check."""
    reasons: list[str] = []
    diet_ok, diet_reason = is_dish_diet_safe(veg_type, jain_friendly, user_diet)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)

    combined_allergens = set(normalize_allergens(user_allergens))
    if extra_excluded_allergens:
        combined_allergens.update(normalize_allergens(extra_excluded_allergens))

    allergen_ok, allergen_reason = is_dish_allergen_safe(dish_allergens, veg_type, combined_allergens)
    if not allergen_ok and allergen_reason:
        reasons.append(allergen_reason)

    return len(reasons) == 0, reasons


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_delivery_eta_minutes(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_lat: float,
    user_lng: float,
) -> tuple[int, float, int]:
    """Return (eta_minutes, distance_km, travel_minutes)."""
    distance_km = round(haversine_km(rest_lat, rest_lng, user_lat, user_lng), 2)
    # Realistic Indian urban delivery estimate: 4 min pickup/handoff + 3.0 min/km, capped sensibly for city hops.
    travel_minutes = max(5, int(round(4 + distance_km * 3.0)))
    eta_minutes = int(prep_minutes) + travel_minutes
    return eta_minutes, distance_km, travel_minutes


def compute_delivery_fee(distance_km: float, subtotal: float) -> float:
    """Server-authoritative delivery fee."""
    if subtotal <= 0:
        return 0.0
    if subtotal >= 750:
        return 0.0
    return float(min(69, max(25, round(20 + distance_km * 4))))
