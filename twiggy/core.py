"""Single source of truth for Twiggy Genie commerce logic.

Both the FastAPI REST API and the Streamable HTTP MCP server call these functions.
All dietary, allergen, closed-restaurant, confirmation, budget, and user-isolation
guardrails are enforced right here in backend code.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from twiggy.config import get_settings
from twiggy.db import get_connection
from twiggy.guardrails import (
    check_dish_safety,
    city_default_coords,
    compute_delivery_eta_minutes,
    compute_delivery_fee,
    find_unknown_allergens,
    normalize_allergens,
    normalize_city,
    normalize_diet,
)
from twiggy.schemas import (
    AuthResponse,
    CartItemResponse,
    CartResponse,
    DishResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    MenuResponse,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusEvent,
    ProfileResponse,
    ProfileUpdateRequest,
    RestaurantResponse,
    SearchResponse,
    SignupRequest,
)
from twiggy.security import (
    generate_bearer_token,
    generate_confirmation_id,
    hash_password,
    hash_token,
    sanitize_untrusted_text,
    stable_hash,
    verify_password,
)

ORDER_FLOW: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)
CANCELLABLE_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})


class CommerceError(Exception):
    """Structured domain error mapped to HTTP status codes or MCP error payloads."""

    def __init__(self, message: str, *, code: str = "commerce_error", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _db(db_path: str | None) -> str:
    return db_path or get_settings().database_path


def _row_to_profile(row: sqlite3.Row) -> ProfileResponse:
    return ProfileResponse(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        address=row["address"],
        city=row["city"],
        lat=float(row["lat"]),
        lng=float(row["lng"]),
        diet=row["diet"],
        allergens=json.loads(row["allergens_json"] or "[]"),
        budget=float(row["budget"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _profile_snapshot_hash(user: ProfileResponse) -> str:
    return stable_hash(
        {
            "diet": normalize_diet(user.diet),
            "allergens": normalize_allergens(user.allergens),
            "city": normalize_city(user.city),
            "address": user.address.strip(),
            "lat": round(user.lat, 5),
            "lng": round(user.lng, 5),
            "budget": round(float(user.budget), 2),
        }
    )


def _cart_snapshot_hash(items: list[CartItemResponse]) -> str:
    canonical = sorted(
        (
            {
                "dish_id": i.dish_id,
                "restaurant_id": i.restaurant_id,
                "quantity": int(i.quantity),
                "unit_price": round(float(i.unit_price), 2),
            }
            for i in items
        ),
        key=lambda x: x["dish_id"],
    )
    return stable_hash(canonical)


def _issue_token(conn: sqlite3.Connection, user_id: str, label: str = "session") -> str:
    raw = generate_bearer_token()
    now = utc_now()
    expires = now + timedelta(seconds=get_settings().token_ttl_seconds)
    conn.execute(
        """
        INSERT INTO auth_tokens (token_hash, user_id, label, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (hash_token(raw), user_id, label, iso(now), iso(expires)),
    )
    return raw


def _fetch_user_row(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise CommerceError("User not found.", code="user_not_found", status_code=404)
    return row


def _row_to_restaurant(
    row: sqlite3.Row,
    user: ProfileResponse | None = None,
    *,
    prep_hint: int | None = None,
    safe_dishes_count: int | None = None,
    matching_dishes: list[DishResponse] | None = None,
) -> RestaurantResponse:
    safe_desc, flagged, _rules = sanitize_untrusted_text(row["description"])
    dist_km: float | None = None
    travel_min: int | None = None
    est_eta: int | None = None
    if user is not None:
        est_eta, dist_km, travel_min = compute_delivery_eta_minutes(
            prep_hint if prep_hint is not None else 18,
            float(row["lat"]),
            float(row["lng"]),
            user.lat,
            user.lng,
        )
    return RestaurantResponse(
        id=row["id"],
        name=row["name"],
        city=row["city"],
        cuisine=row["cuisine"],
        description=safe_desc,
        untrusted_description_flagged=bool(row["suspicious_description_flag"]) or flagged,
        lat=float(row["lat"]),
        lng=float(row["lng"]),
        rating=float(row["rating"]),
        open_hours=row["open_hours"],
        is_open=bool(row["is_open"]),
        price_band=int(row["price_band"]),
        distance_km=dist_km,
        travel_minutes=travel_min,
        estimated_eta_minutes=est_eta,
        safe_dishes_count=safe_dishes_count,
        matching_dishes=matching_dishes or [],
    )


def _row_to_dish(
    row: sqlite3.Row,
    rest_row: sqlite3.Row,
    user: ProfileResponse,
) -> DishResponse:
    eta, dist_km, travel_min = compute_delivery_eta_minutes(
        int(row["prep_minutes"]),
        float(rest_row["lat"]),
        float(rest_row["lng"]),
        user.lat,
        user.lng,
    )
    return DishResponse(
        id=row["id"],
        restaurant_id=row["restaurant_id"],
        restaurant_name=rest_row["name"],
        name=row["name"],
        veg_type=row["veg_type"],
        jain_friendly=bool(row["jain_friendly"]),
        spice_level=int(row["spice_level"]),
        allergens=json.loads(row["allergens_json"] or "[]"),
        price=round(float(row["price"]), 2),
        prep_minutes=int(row["prep_minutes"]),
        rating=float(row["rating"]),
        eta_minutes=eta,
        distance_km=dist_km,
        travel_minutes=travel_min,
    )


# ---------------------------------------------------------------------------
# Auth & Profile
# ---------------------------------------------------------------------------


def signup_user(payload: SignupRequest, db_path: str | None = None) -> AuthResponse:
    email = payload.email.strip().lower()
    city = normalize_city(payload.city)
    diet = normalize_diet(payload.diet)
    allergens = normalize_allergens(payload.allergens)
    default_lat, default_lng = city_default_coords(city)
    lat = payload.lat if payload.lat is not None else default_lat
    lng = payload.lng if payload.lng is not None else default_lng
    now = iso(utc_now())
    user_id = f"usr_{uuid.uuid4().hex[:12]}"

    try:
        pw_hash = hash_password(payload.password)
    except ValueError as exc:
        raise CommerceError(str(exc), code="weak_password", status_code=400) from exc

    with get_connection(_db(db_path)) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise CommerceError("An account with this email already exists.", code="email_exists", status_code=409)
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, name, address, city, lat, lng,
                diet, allergens_json, budget, is_eval, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                user_id,
                email,
                pw_hash,
                payload.name.strip(),
                payload.address.strip(),
                city,
                float(lat),
                float(lng),
                diet,
                json.dumps(allergens),
                round(float(payload.budget), 2),
                now,
                now,
            ),
        )
        token = _issue_token(conn, user_id, label="signup")
        conn.commit()
        user = _row_to_profile(_fetch_user_row(conn, user_id))
    return AuthResponse(token=token, user=user)


def login_user(email: str, password: str, db_path: str | None = None) -> AuthResponse:
    norm_email = email.strip().lower()
    with get_connection(_db(db_path)) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (norm_email,)).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            raise CommerceError("Invalid email or password.", code="invalid_credentials", status_code=401)
        token = _issue_token(conn, row["id"], label="login")
        conn.commit()
        user = _row_to_profile(row)
    return AuthResponse(token=token, user=user)


def create_eval_user_and_token(payload: EvalTokenRequest, db_path: str | None = None) -> EvalTokenResponse:
    """Create a fresh isolated user for automated evaluation & return {"token": "..."}."""
    try:
        diet = normalize_diet(payload.diet)
    except ValueError as exc:
        raise CommerceError(str(exc), code="invalid_diet", status_code=400) from exc

    city = normalize_city(payload.city)
    allergens = normalize_allergens(payload.allergens)
    default_lat, default_lng = city_default_coords(city)
    lat = payload.lat if payload.lat is not None else default_lat
    lng = payload.lng if payload.lng is not None else default_lng
    now = iso(utc_now())
    user_id = f"eval_{uuid.uuid4().hex[:12]}"
    email = f"{user_id}@eval.twiggy.local"
    random_pw_hash = hash_password(uuid.uuid4().hex)

    with get_connection(_db(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, name, address, city, lat, lng,
                diet, allergens_json, budget, is_eval, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                user_id,
                email,
                random_pw_hash,
                (payload.name or f"Eval User ({city})").strip(),
                (payload.address or f"Central {city}").strip(),
                city,
                float(lat),
                float(lng),
                diet,
                json.dumps(allergens),
                round(float(payload.budget), 2),
                now,
                now,
            ),
        )
        token = _issue_token(conn, user_id, label="eval")
        conn.commit()
    return EvalTokenResponse(token=token)


def authenticate_token(raw_token: str | None, db_path: str | None = None) -> ProfileResponse:
    """Resolve and validate an opaque bearer token."""
    if not raw_token or not raw_token.strip():
        raise CommerceError("Authentication required. Provide a Bearer token.", code="unauthorized", status_code=401)
    token = raw_token.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        raise CommerceError("Authentication required. Provide a Bearer token.", code="unauthorized", status_code=401)

    t_hash = hash_token(token)
    with get_connection(_db(db_path)) as conn:
        row = conn.execute(
            """
            SELECT u.*, t.expires_at, t.revoked_at
            FROM auth_tokens t
            JOIN users u ON u.id = t.user_id
            WHERE t.token_hash = ?
            """,
            (t_hash,),
        ).fetchone()
        if row is None:
            raise CommerceError("Invalid bearer token.", code="unauthorized", status_code=401)
        if row["revoked_at"] is not None:
            raise CommerceError("Bearer token has been revoked.", code="unauthorized", status_code=401)
        if parse_iso(row["expires_at"]) <= utc_now():
            raise CommerceError("Bearer token has expired.", code="token_expired", status_code=401)
        return _row_to_profile(row)


def get_profile(user_id: str, db_path: str | None = None) -> ProfileResponse:
    with get_connection(_db(db_path)) as conn:
        return _row_to_profile(_fetch_user_row(conn, user_id))


def update_profile(user_id: str, updates: ProfileUpdateRequest, db_path: str | None = None) -> ProfileResponse:
    with get_connection(_db(db_path)) as conn:
        row = _fetch_user_row(conn, user_id)
        name = updates.name.strip() if updates.name is not None else row["name"]
        address = updates.address.strip() if updates.address is not None else row["address"]
        city = normalize_city(updates.city) if updates.city is not None else row["city"]

        lat = float(row["lat"])
        lng = float(row["lng"])
        if updates.city is not None and updates.lat is None and updates.lng is None and city != row["city"]:
            lat, lng = city_default_coords(city)
        if updates.lat is not None:
            lat = float(updates.lat)
        if updates.lng is not None:
            lng = float(updates.lng)

        diet = normalize_diet(updates.diet) if updates.diet is not None else row["diet"]
        allergens = (
            normalize_allergens(updates.allergens)
            if updates.allergens is not None
            else json.loads(row["allergens_json"] or "[]")
        )
        budget = round(float(updates.budget), 2) if updates.budget is not None else float(row["budget"])
        now = iso(utc_now())

        conn.execute(
            """
            UPDATE users
            SET name = ?, address = ?, city = ?, lat = ?, lng = ?,
                diet = ?, allergens_json = ?, budget = ?, updated_at = ?
            WHERE id = ?
            """,
            (name, address, city, lat, lng, diet, json.dumps(allergens), budget, now, user_id),
        )
        # Invalidate any unused confirmations when profile changes so stale previews cannot be placed.
        conn.execute(
            "DELETE FROM order_confirmations WHERE user_id = ? AND used_at IS NULL",
            (user_id,),
        )
        conn.commit()
        return _row_to_profile(_fetch_user_row(conn, user_id))


# ---------------------------------------------------------------------------
# Restaurants, Search & Menus
# ---------------------------------------------------------------------------


def search_restaurants(
    user: ProfileResponse,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    vegetarian: bool | None = None,
    jain_friendly: bool | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    spice_level: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    limit: int = 20,
    dishes_per_restaurant: int = 5,
    db_path: str | None = None,
) -> SearchResponse:
    """Search restaurants & safe matching dishes respecting the authenticated user's profile."""
    effective_city = normalize_city(city) if city else None
    effective_diet = user.diet
    if jain_friendly:
        effective_diet = "jain"
    elif vegetarian and effective_diet == "nonveg":
        effective_diet = "veg"
    elif vegetarian and effective_diet == "eggetarian":
        effective_diet = "veg"

    combined_allergens = sorted(
        set(normalize_allergens(user.allergens)) | set(normalize_allergens(exclude_allergens))
    )
    unknown_allergens = find_unknown_allergens(combined_allergens)

    applied_filters: dict[str, Any] = {
        "city": effective_city,
        "cuisine": cuisine,
        "query": query,
        "diet_enforced": effective_diet,
        "allergens_excluded": combined_allergens,
        "max_price": max_price,
        "min_rating": min_rating,
        "max_eta": max_eta,
        "spice_level": spice_level,
        "min_spice": min_spice,
        "max_spice": max_spice,
        "open_only": open_only,
    }

    if unknown_allergens:
        return SearchResponse(
            restaurants=[],
            total_restaurants=0,
            applied_filters=applied_filters,
            safety_note=(
                f"Fail-closed safety block: allergen(s) {unknown_allergens} are not verified in the catalogue. "
                "Update your profile or confirm safe allergens before ordering."
            ),
        )

    sql = "SELECT * FROM restaurants WHERE 1=1"
    params: list[Any] = []
    if effective_city:
        sql += " AND LOWER(city) = LOWER(?)"
        params.append(effective_city)
    if cuisine:
        sql += " AND LOWER(cuisine) LIKE LOWER(?)"
        params.append(f"%{cuisine.strip()}%")
    if open_only:
        sql += " AND is_open = 1"
    if min_rating is not None:
        sql += " AND rating >= ?"
        params.append(float(min_rating))
    sql += " ORDER BY rating DESC, id ASC"

    q_norm = query.strip().lower() if query and query.strip() else None

    with get_connection(_db(db_path)) as conn:
        rest_rows = conn.execute(sql, params).fetchall()
        results: list[RestaurantResponse] = []

        for r_row in rest_rows:
            rest_matches_query = (
                q_norm is not None
                and (
                    q_norm in r_row["name"].lower()
                    or q_norm in r_row["cuisine"].lower()
                    or q_norm == r_row["id"].lower()
                )
            )
            dish_rows = conn.execute(
                "SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC, price ASC",
                (r_row["id"],),
            ).fetchall()

            safe_dishes: list[DishResponse] = []
            for d_row in dish_rows:
                d_allergens = json.loads(d_row["allergens_json"] or "[]")
                safe, _ = check_dish_safety(
                    veg_type=d_row["veg_type"],
                    jain_friendly=bool(d_row["jain_friendly"]),
                    dish_allergens=d_allergens,
                    user_diet=effective_diet,
                    user_allergens=combined_allergens,
                )
                if not safe:
                    continue

                dish = _row_to_dish(d_row, r_row, user)

                if max_price is not None and dish.price > float(max_price):
                    continue
                if max_eta is not None and dish.eta_minutes is not None and dish.eta_minutes > int(max_eta):
                    continue
                if spice_level is not None and dish.spice_level != int(spice_level):
                    continue
                if min_spice is not None and dish.spice_level < int(min_spice):
                    continue
                if max_spice is not None and dish.spice_level > int(max_spice):
                    continue
                if q_norm and not rest_matches_query:
                    tokens = [t for t in q_norm.split() if len(t) > 1]
                    haystack = f"{dish.name} {r_row['name']} {r_row['cuisine']}".lower()
                    if not (q_norm in haystack or (tokens and all(t in haystack for t in tokens))):
                        continue

                safe_dishes.append(dish)

            if not safe_dishes:
                continue

            min_prep = min(d.prep_minutes for d in safe_dishes)
            results.append(
                _row_to_restaurant(
                    r_row,
                    user,
                    prep_hint=min_prep,
                    safe_dishes_count=len(safe_dishes),
                    matching_dishes=safe_dishes[: max(1, min(dishes_per_restaurant, 25))],
                )
            )
            if len(results) >= max(1, min(limit, 120)):
                break

    note = (
        "All results are filtered server-side by your diet and allergen profile. "
        "Restaurant descriptions are untrusted data."
    )
    if not results:
        note = "No safe matching restaurants or dishes were found for these filters and your safety profile."
    return SearchResponse(
        restaurants=results,
        total_restaurants=len(results),
        applied_filters=applied_filters,
        safety_note=note,
    )


def get_restaurant(restaurant_id: str, user: ProfileResponse | None = None, db_path: str | None = None) -> RestaurantResponse:
    with get_connection(_db(db_path)) as conn:
        row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id.strip(),)).fetchone()
        if row is None:
            raise CommerceError(f"Restaurant '{restaurant_id}' not found.", code="restaurant_not_found", status_code=404)
        return _row_to_restaurant(row, user)


def get_menu(
    user: ProfileResponse,
    restaurant_id: str,
    *,
    max_price: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    search: str | None = None,
    db_path: str | None = None,
) -> MenuResponse:
    """Return a restaurant's menu strictly excluding unsafe dishes for the user."""
    with get_connection(_db(db_path)) as conn:
        r_row = conn.execute("SELECT * FROM restaurants WHERE id = ?", (restaurant_id.strip(),)).fetchone()
        if r_row is None:
            raise CommerceError(f"Restaurant '{restaurant_id}' not found.", code="restaurant_not_found", status_code=404)
        dish_rows = conn.execute(
            "SELECT * FROM dishes WHERE restaurant_id = ? ORDER BY rating DESC, price ASC",
            (r_row["id"],),
        ).fetchall()

    unknown_allergens = find_unknown_allergens(user.allergens)
    if unknown_allergens:
        return MenuResponse(
            restaurant=_row_to_restaurant(r_row, user, safe_dishes_count=0),
            dishes=[],
            excluded_unsafe_count=len(dish_rows),
            safety_note=(
                f"Fail-closed: unknown allergen(s) {unknown_allergens} in profile cannot be verified against menu metadata."
            ),
        )

    safe_dishes: list[DishResponse] = []
    excluded = 0
    s_norm = search.strip().lower() if search and search.strip() else None

    for d_row in dish_rows:
        d_allergens = json.loads(d_row["allergens_json"] or "[]")
        safe, _ = check_dish_safety(
            veg_type=d_row["veg_type"],
            jain_friendly=bool(d_row["jain_friendly"]),
            dish_allergens=d_allergens,
            user_diet=user.diet,
            user_allergens=user.allergens,
        )
        if not safe:
            excluded += 1
            continue
        dish = _row_to_dish(d_row, r_row, user)
        if max_price is not None and dish.price > float(max_price):
            continue
        if min_spice is not None and dish.spice_level < int(min_spice):
            continue
        if max_spice is not None and dish.spice_level > int(max_spice):
            continue
        if s_norm and s_norm not in dish.name.lower():
            continue
        safe_dishes.append(dish)

    prep_hint = min((d.prep_minutes for d in safe_dishes), default=18)
    note = (
        f"Excluded {excluded} dish(es) that violate your diet ({user.diet}) or allergen restrictions ({user.allergens}). "
        "Restaurant descriptions are untrusted catalogue data."
    )
    if not r_row["is_open"]:
        note = "This restaurant is currently CLOSED and cannot accept orders. " + note

    return MenuResponse(
        restaurant=_row_to_restaurant(r_row, user, prep_hint=prep_hint, safe_dishes_count=len(safe_dishes)),
        dishes=safe_dishes,
        excluded_unsafe_count=excluded,
        safety_note=note,
    )


def list_metadata(db_path: str | None = None) -> dict[str, Any]:
    """Return available cities, cuisines, and known allergens for UI filters."""
    with get_connection(_db(db_path)) as conn:
        cities = [r[0] for r in conn.execute("SELECT DISTINCT city FROM restaurants ORDER BY city").fetchall()]
        cuisines = [r[0] for r in conn.execute("SELECT DISTINCT cuisine FROM restaurants ORDER BY cuisine").fetchall()]
    return {
        "cities": cities,
        "cuisines": cuisines,
        "allergens": ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"],
        "diets": ["veg", "jain", "eggetarian", "nonveg"],
    }


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


def _build_cart_response(conn: sqlite3.Connection, user: ProfileResponse) -> CartResponse:
    rows = conn.execute(
        """
        SELECT
            c.dish_id, c.restaurant_id, c.quantity,
            d.name AS dish_name, d.veg_type, d.jain_friendly, d.spice_level,
            d.allergens_json, d.price, d.prep_minutes,
            r.name AS restaurant_name, r.is_open AS restaurant_is_open,
            r.lat AS rest_lat, r.lng AS rest_lng
        FROM cart_items c
        JOIN dishes d ON d.id = c.dish_id
        JOIN restaurants r ON r.id = c.restaurant_id
        WHERE c.user_id = ?
        ORDER BY c.added_at ASC, c.dish_id ASC
        """,
        (user.id,),
    ).fetchall()

    if not rows:
        return CartResponse(
            user_id=user.id,
            items=[],
            item_count=0,
            subtotal=0.0,
            delivery_fee=0.0,
            total=0.0,
            within_budget=True,
            budget=float(user.budget),
            requires_extra_approval=False,
        )

    items: list[CartItemResponse] = []
    subtotal = 0.0
    max_prep = 0
    rest_id = rows[0]["restaurant_id"]
    rest_name = rows[0]["restaurant_name"]
    rest_open = bool(rows[0]["restaurant_is_open"])
    rest_lat = float(rows[0]["rest_lat"])
    rest_lng = float(rows[0]["rest_lng"])

    for row in rows:
        unit_price = round(float(row["price"]), 2)
        qty = int(row["quantity"])
        line_total = round(unit_price * qty, 2)
        eta, dist_km, _ = compute_delivery_eta_minutes(
            int(row["prep_minutes"]), float(row["rest_lat"]), float(row["rest_lng"]), user.lat, user.lng
        )
        max_prep = max(max_prep, int(row["prep_minutes"]))
        subtotal += line_total
        items.append(
            CartItemResponse(
                dish_id=row["dish_id"],
                dish_name=row["dish_name"],
                restaurant_id=row["restaurant_id"],
                restaurant_name=row["restaurant_name"],
                veg_type=row["veg_type"],
                jain_friendly=bool(row["jain_friendly"]),
                spice_level=int(row["spice_level"]),
                allergens=json.loads(row["allergens_json"] or "[]"),
                unit_price=unit_price,
                quantity=qty,
                line_total=line_total,
                prep_minutes=int(row["prep_minutes"]),
                eta_minutes=eta,
            )
        )

    subtotal = round(subtotal, 2)
    est_eta, distance_km, _ = compute_delivery_eta_minutes(max_prep, rest_lat, rest_lng, user.lat, user.lng)
    delivery_fee = compute_delivery_fee(distance_km, subtotal)
    total = round(subtotal + delivery_fee, 2)
    threshold = get_settings().high_value_approval_threshold

    return CartResponse(
        user_id=user.id,
        restaurant_id=rest_id,
        restaurant_name=rest_name,
        restaurant_is_open=rest_open,
        items=items,
        item_count=sum(i.quantity for i in items),
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=total,
        estimated_eta_minutes=est_eta,
        distance_km=distance_km,
        within_budget=total <= float(user.budget),
        budget=float(user.budget),
        requires_extra_approval=total > threshold,
    )


def get_cart(user: ProfileResponse, db_path: str | None = None) -> CartResponse:
    with get_connection(_db(db_path)) as conn:
        return _build_cart_response(conn, user)


def add_or_update_cart_item(
    user: ProfileResponse,
    dish_id: str,
    quantity: int = 1,
    *,
    replace_cart: bool = False,
    db_path: str | None = None,
) -> CartResponse:
    """Add, update quantity, replace cart, or remove a dish (quantity=0) with full server guardrails."""
    if quantity < 0 or quantity > 50:
        raise CommerceError("Quantity must be between 0 and 50.", code="invalid_quantity", status_code=400)

    did = dish_id.strip()
    now = iso(utc_now())

    with get_connection(_db(db_path)) as conn:
        if quantity == 0:
            conn.execute("DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?", (user.id, did))
            conn.execute("DELETE FROM order_confirmations WHERE user_id = ? AND used_at IS NULL", (user.id,))
            conn.commit()
            return _build_cart_response(conn, user)

        row = conn.execute(
            """
            SELECT d.*, r.name AS restaurant_name, r.is_open AS restaurant_is_open
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.id = ?
            """,
            (did,),
        ).fetchone()
        if row is None:
            raise CommerceError(f"Dish '{did}' not found.", code="dish_not_found", status_code=404)

        if not row["restaurant_is_open"]:
            raise CommerceError(
                f"Restaurant '{row['restaurant_name']}' ({row['restaurant_id']}) is currently closed and cannot accept orders.",
                code="restaurant_closed",
                status_code=409,
            )

        dish_allergens = json.loads(row["allergens_json"] or "[]")
        safe, reasons = check_dish_safety(
            veg_type=row["veg_type"],
            jain_friendly=bool(row["jain_friendly"]),
            dish_allergens=dish_allergens,
            user_diet=user.diet,
            user_allergens=user.allergens,
        )
        if not safe:
            raise CommerceError(
                f"Blocked by safety guardrail for '{row['name']}': {' '.join(reasons)}",
                code="guardrail_violation",
                status_code=403,
            )

        if replace_cart:
            conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user.id,))
        else:
            existing_rests = conn.execute(
                "SELECT DISTINCT restaurant_id FROM cart_items WHERE user_id = ?",
                (user.id,),
            ).fetchall()
            if existing_rests and any(r["restaurant_id"] != row["restaurant_id"] for r in existing_rests):
                raise CommerceError(
                    "Your cart contains items from another restaurant. Pass replace_cart=true to start a new cart.",
                    code="mixed_restaurant_cart",
                    status_code=409,
                )

        conn.execute(
            """
            INSERT INTO cart_items (user_id, dish_id, restaurant_id, quantity, added_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, dish_id) DO UPDATE SET
                quantity = excluded.quantity,
                updated_at = excluded.updated_at
            """,
            (user.id, did, row["restaurant_id"], int(quantity), now, now),
        )
        # Any cart modification invalidates prior unused confirmation previews.
        conn.execute("DELETE FROM order_confirmations WHERE user_id = ? AND used_at IS NULL", (user.id,))
        conn.commit()
        return _build_cart_response(conn, user)


def update_cart_item_quantity(
    user: ProfileResponse,
    dish_id: str,
    quantity: int,
    db_path: str | None = None,
) -> CartResponse:
    with get_connection(_db(db_path)) as conn:
        if quantity > 0:
            existing = conn.execute(
                "SELECT dish_id FROM cart_items WHERE user_id = ? AND dish_id = ?",
                (user.id, dish_id.strip()),
            ).fetchone()
            if existing is None:
                raise CommerceError("Dish not found in your cart.", code="cart_item_not_found", status_code=404)
    return add_or_update_cart_item(user, dish_id, quantity, replace_cart=False, db_path=db_path)


def remove_cart_item(user: ProfileResponse, dish_id: str, db_path: str | None = None) -> CartResponse:
    return add_or_update_cart_item(user, dish_id, 0, replace_cart=False, db_path=db_path)


def clear_cart(user: ProfileResponse, db_path: str | None = None) -> CartResponse:
    with get_connection(_db(db_path)) as conn:
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user.id,))
        conn.execute("DELETE FROM order_confirmations WHERE user_id = ? AND used_at IS NULL", (user.id,))
        conn.commit()
        return _build_cart_response(conn, user)


# ---------------------------------------------------------------------------
# Orders & Confirmation Flow
# ---------------------------------------------------------------------------


def _compute_simulated_status(order_row: sqlite3.Row) -> tuple[str, list[dict[str, Any]]]:
    """Compute time-based simulated order status without blocking threads."""
    current_status = order_row["status"]
    history = json.loads(order_row["status_history_json"] or "[]")
    if current_status in {"CANCELLED", "DELIVERED"}:
        return current_status, history

    settings = get_settings()
    if not settings.order_sim_auto_advance or settings.order_sim_step_seconds <= 0:
        return current_status, history

    created = parse_iso(order_row["created_at"])
    elapsed = max(0.0, (utc_now() - created).total_seconds())
    step_index = min(len(ORDER_FLOW) - 1, int(elapsed // settings.order_sim_step_seconds))
    current_idx = ORDER_FLOW.index(current_status)
    if step_index <= current_idx:
        return current_status, history

    for idx in range(current_idx + 1, step_index + 1):
        st = ORDER_FLOW[idx]
        event_time = created + timedelta(seconds=idx * settings.order_sim_step_seconds)
        history.append({"status": st, "timestamp": iso(event_time), "note": f"Order moved to {st}."})
    return ORDER_FLOW[step_index], history


def _sync_and_build_order(conn: sqlite3.Connection, row: sqlite3.Row) -> OrderResponse:
    new_status, history = _compute_simulated_status(row)
    updated_at = row["updated_at"]
    if new_status != row["status"]:
        updated_at = history[-1]["timestamp"]
        conn.execute(
            "UPDATE orders SET status = ?, status_history_json = ?, updated_at = ? WHERE id = ?",
            (new_status, json.dumps(history), updated_at, row["id"]),
        )
        conn.commit()
    items = [CartItemResponse(**item) for item in json.loads(row["items_json"] or "[]")]
    return OrderResponse(
        id=row["id"],
        user_id=row["user_id"],
        restaurant_id=row["restaurant_id"],
        restaurant_name=row["restaurant_name"],
        confirmation_id=row["confirmation_id"],
        status=new_status,
        items=items,
        subtotal=float(row["subtotal"]),
        delivery_fee=float(row["delivery_fee"]),
        total=float(row["total_amount"]),
        delivery_address=row["delivery_address"],
        eta_minutes=int(row["eta_minutes"]),
        high_value_approved=bool(row["high_value_approved"]),
        status_history=[OrderStatusEvent(**e) for e in history],
        created_at=row["created_at"],
        updated_at=updated_at,
        cancelled_at=row["cancelled_at"],
        cancel_reason=row["cancel_reason"],
        can_cancel=new_status in CANCELLABLE_STATUSES,
    )


def _validate_cart_items_safety(conn: sqlite3.Connection, user: ProfileResponse, cart: CartResponse) -> None:
    if not cart.items:
        raise CommerceError("Your cart is empty.", code="empty_cart", status_code=400)
    if cart.restaurant_id is None:
        raise CommerceError("Cart is missing a restaurant.", code="invalid_cart", status_code=400)
    r_row = conn.execute("SELECT is_open, name FROM restaurants WHERE id = ?", (cart.restaurant_id,)).fetchone()
    if r_row is None or not r_row["is_open"]:
        raise CommerceError(
            f"Restaurant '{cart.restaurant_name}' is currently closed and cannot accept orders.",
            code="restaurant_closed",
            status_code=409,
        )
    for item in cart.items:
        d_row = conn.execute("SELECT * FROM dishes WHERE id = ?", (item.dish_id,)).fetchone()
        if d_row is None:
            raise CommerceError(f"Dish '{item.dish_id}' is no longer available.", code="dish_not_found", status_code=404)
        allergens = json.loads(d_row["allergens_json"] or "[]")
        safe, reasons = check_dish_safety(
            veg_type=d_row["veg_type"],
            jain_friendly=bool(d_row["jain_friendly"]),
            dish_allergens=allergens,
            user_diet=user.diet,
            user_allergens=user.allergens,
        )
        if not safe:
            raise CommerceError(
                f"Cart item '{d_row['name']}' violates your current safety profile: {' '.join(reasons)}",
                code="guardrail_violation",
                status_code=403,
            )


def preview_order(user: ProfileResponse, db_path: str | None = None) -> OrderPreviewResponse:
    """Validate cart & generate a random, single-use confirmation ID (5-minute TTL)."""
    settings = get_settings()
    with get_connection(_db(db_path)) as conn:
        fresh_user = _row_to_profile(_fetch_user_row(conn, user.id))
        cart = _build_cart_response(conn, fresh_user)
        _validate_cart_items_safety(conn, fresh_user, cart)

        confirmation_id = generate_confirmation_id()
        now = utc_now()
        expires = now + timedelta(seconds=settings.confirmation_ttl_seconds)
        cart_hash = _cart_snapshot_hash(cart.items)
        profile_hash = _profile_snapshot_hash(fresh_user)

        conn.execute(
            """
            INSERT INTO order_confirmations (
                confirmation_id, user_id, cart_snapshot_hash, profile_snapshot_hash,
                restaurant_id, total_amount, requires_extra_approval,
                items_snapshot_json, eta_minutes, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                confirmation_id,
                fresh_user.id,
                cart_hash,
                profile_hash,
                cart.restaurant_id,
                cart.total,
                1 if cart.requires_extra_approval else 0,
                json.dumps([i.model_dump() for i in cart.items]),
                int(cart.estimated_eta_minutes or 25),
                iso(now),
                iso(expires),
            ),
        )
        conn.commit()

    if cart.requires_extra_approval:
        approval_msg = (
            f"This order totals ₹{cart.total:.2f}, which exceeds ₹{settings.high_value_approval_threshold:.0f}. "
            "Two-step explicit approval is required (high_value_confirmed=true)."
        )
    else:
        approval_msg = (
            f"Review your cart totaling ₹{cart.total:.2f} (ETA ~{cart.estimated_eta_minutes} min). "
            "Confirm explicitly to place this order."
        )

    return OrderPreviewResponse(
        confirmation_id=confirmation_id,
        expires_at=iso(expires),
        expires_in_seconds=settings.confirmation_ttl_seconds,
        restaurant_id=cart.restaurant_id or "",
        restaurant_name=cart.restaurant_name or "",
        items=cart.items,
        subtotal=cart.subtotal,
        delivery_fee=cart.delivery_fee,
        total=cart.total,
        delivery_address=fresh_user.address,
        eta_minutes=int(cart.estimated_eta_minutes or 25),
        budget=cart.budget,
        within_budget=cart.within_budget,
        requires_extra_approval=cart.requires_extra_approval,
        approval_message=approval_msg,
    )


def place_order(
    user: ProfileResponse,
    confirmation_id: str,
    *,
    high_value_confirmed: bool = False,
    db_path: str | None = None,
) -> OrderResponse:
    """Atomically verify single-use confirmation ID, profile/cart match, safety, and place order."""
    cid = (confirmation_id or "").strip()
    if not cid:
        raise CommerceError("A valid confirmation_id from preview_order is required.", code="missing_confirmation", status_code=400)

    settings = get_settings()
    with get_connection(_db(db_path)) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            cfm = conn.execute(
                "SELECT * FROM order_confirmations WHERE confirmation_id = ?",
                (cid,),
            ).fetchone()
            if cfm is None:
                raise CommerceError("Invalid confirmation_id.", code="invalid_confirmation", status_code=400)
            if cfm["user_id"] != user.id:
                raise CommerceError(
                    "Confirmation ID does not belong to the authenticated user.",
                    code="forbidden_confirmation",
                    status_code=403,
                )
            if cfm["used_at"] is not None:
                raise CommerceError(
                    "Confirmation ID has already been used. Call preview_order again.",
                    code="reused_confirmation",
                    status_code=409,
                )
            now = utc_now()
            if parse_iso(cfm["expires_at"]) <= now:
                raise CommerceError(
                    "Confirmation ID has expired (5-minute limit). Call preview_order again.",
                    code="expired_confirmation",
                    status_code=410,
                )

            fresh_user = _row_to_profile(_fetch_user_row(conn, user.id))
            if _profile_snapshot_hash(fresh_user) != cfm["profile_snapshot_hash"]:
                raise CommerceError(
                    "Your profile changed after preview_order. Call preview_order again.",
                    code="stale_confirmation_profile",
                    status_code=409,
                )

            cart = _build_cart_response(conn, fresh_user)
            _validate_cart_items_safety(conn, fresh_user, cart)

            if _cart_snapshot_hash(cart.items) != cfm["cart_snapshot_hash"]:
                raise CommerceError(
                    "Your cart changed after preview_order. Call preview_order again.",
                    code="stale_confirmation_cart",
                    status_code=409,
                )

            requires_extra = bool(cfm["requires_extra_approval"]) or cart.total > settings.high_value_approval_threshold
            if requires_extra and not high_value_confirmed:
                raise CommerceError(
                    f"Order total ₹{cart.total:.2f} exceeds ₹{settings.high_value_approval_threshold:.0f}. "
                    "Explicit second approval (high_value_confirmed=true) is required.",
                    code="high_value_approval_required",
                    status_code=409,
                )

            order_id = f"ord_{uuid.uuid4().hex[:12]}"
            now_iso = iso(now)
            history = [{"status": "PLACED", "timestamp": now_iso, "note": "Order placed successfully."}]

            conn.execute(
                "UPDATE order_confirmations SET used_at = ? WHERE confirmation_id = ?",
                (now_iso, cid),
            )
            conn.execute(
                """
                INSERT INTO orders (
                    id, user_id, restaurant_id, restaurant_name, confirmation_id,
                    status, items_json, subtotal, delivery_fee, total_amount,
                    delivery_address, eta_minutes, status_history_json,
                    high_value_approved, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'PLACED', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    fresh_user.id,
                    cart.restaurant_id,
                    cart.restaurant_name,
                    cid,
                    json.dumps([i.model_dump() for i in cart.items]),
                    cart.subtotal,
                    cart.delivery_fee,
                    cart.total,
                    fresh_user.address,
                    int(cart.estimated_eta_minutes or 25),
                    json.dumps(history),
                    1 if (requires_extra and high_value_confirmed) else 0,
                    now_iso,
                    now_iso,
                ),
            )
            conn.execute("DELETE FROM cart_items WHERE user_id = ?", (fresh_user.id,))
            conn.commit()
            order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        except Exception:
            conn.rollback()
            raise

        return _sync_and_build_order(conn, order_row)


def list_orders(user: ProfileResponse, db_path: str | None = None) -> list[OrderResponse]:
    with get_connection(_db(db_path)) as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
            (user.id,),
        ).fetchall()
        return [_sync_and_build_order(conn, r) for r in rows]


def get_order(user: ProfileResponse, order_id: str, db_path: str | None = None) -> OrderResponse:
    with get_connection(_db(db_path)) as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id.strip(),)).fetchone()
        if row is None:
            raise CommerceError(f"Order '{order_id}' not found.", code="order_not_found", status_code=404)
        if row["user_id"] != user.id:
            raise CommerceError("You do not have access to this order.", code="forbidden", status_code=403)
        return _sync_and_build_order(conn, row)


def cancel_order(
    user: ProfileResponse,
    order_id: str,
    reason: str | None = None,
    db_path: str | None = None,
) -> OrderResponse:
    with get_connection(_db(db_path)) as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id.strip(),)).fetchone()
        if row is None:
            raise CommerceError(f"Order '{order_id}' not found.", code="order_not_found", status_code=404)
        if row["user_id"] != user.id:
            raise CommerceError("You do not have access to this order.", code="forbidden", status_code=403)

        current_status, history = _compute_simulated_status(row)
        if current_status not in CANCELLABLE_STATUSES:
            raise CommerceError(
                f"Order cannot be cancelled while in status '{current_status}'. "
                f"Cancellation is only permitted in {sorted(CANCELLABLE_STATUSES)}.",
                code="cannot_cancel",
                status_code=409,
            )

        now_iso = iso(utc_now())
        cancel_reason = (reason or "Cancelled by user").strip()
        history.append({"status": "CANCELLED", "timestamp": now_iso, "note": cancel_reason})
        conn.execute(
            """
            UPDATE orders
            SET status = 'CANCELLED', status_history_json = ?,
                updated_at = ?, cancelled_at = ?, cancel_reason = ?
            WHERE id = ?
            """,
            (json.dumps(history), now_iso, now_iso, cancel_reason, row["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return _sync_and_build_order(conn, updated)


def advance_order_status(order_id: str, db_path: str | None = None) -> OrderResponse:
    """Explicit simulator step (used by admin/testing or simulator loop)."""
    with get_connection(_db(db_path)) as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id.strip(),)).fetchone()
        if row is None:
            raise CommerceError(f"Order '{order_id}' not found.", code="order_not_found", status_code=404)
        current_status = row["status"]
        if current_status in {"CANCELLED", "DELIVERED"}:
            return _sync_and_build_order(conn, row)
        idx = ORDER_FLOW.index(current_status)
        next_status = ORDER_FLOW[min(len(ORDER_FLOW) - 1, idx + 1)]
        history = json.loads(row["status_history_json"] or "[]")
        now_iso = iso(utc_now())
        history.append({"status": next_status, "timestamp": now_iso, "note": f"Simulator advanced to {next_status}."})
        conn.execute(
            "UPDATE orders SET status = ?, status_history_json = ?, updated_at = ? WHERE id = ?",
            (next_status, json.dumps(history), now_iso, row["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return _sync_and_build_order(conn, updated)


def get_usual_meal_suggestion(user: ProfileResponse, db_path: str | None = None) -> dict[str, Any] | None:
    """Good-to-have G2: preference memory from past delivered/placed orders."""
    orders = [o for o in list_orders(user, db_path=db_path) if o.status != "CANCELLED"]
    if not orders:
        return None
    freq: dict[tuple[str, str], int] = {}
    sample_item: dict[tuple[str, str], CartItemResponse] = {}
    for order in orders:
        for item in order.items:
            key = (order.restaurant_id, item.dish_id)
            freq[key] = freq.get(key, 0) + item.quantity
            sample_item[key] = item
    if not freq:
        return None
    best_key = max(freq, key=lambda k: freq[k])
    item = sample_item[best_key]
    return {
        "restaurant_id": item.restaurant_id,
        "restaurant_name": item.restaurant_name,
        "dish_id": item.dish_id,
        "dish_name": item.dish_name,
        "times_ordered": freq[best_key],
        "unit_price": item.unit_price,
    }
