# Twiggy Genie — Security & Guardrail Audit

Every safety and authorization rule in Twiggy Genie is enforced in **backend Python code** (`twiggy/guardrails.py`, `twiggy/core.py`, `twiggy/mcp_server.py`, `twiggy/security.py`), never solely in LLM prompts.

## 1. Authentication
- **Password hashing:** stdlib `hashlib.scrypt` (`N=16384, r=8, p=1`, random 16-byte salt) verified with `hmac.compare_digest`.
- **Bearer tokens:** cryptographically random opaque tokens (`tg_<urlsafe-32-bytes>`), stored **only** as SHA-256 hashes in `auth_tokens`. Tokens expire automatically and support revocation.
- **MCP endpoint (`/mcp`):** `MCPBearerAuthMiddleware` authenticates every HTTP request via `Authorization: Bearer <token>` and returns HTTP `401` with JSON-RPC error `-32001` for missing, invalid, revoked, or expired tokens.
- **Eval token endpoint (`POST /api/eval/token`):** preserves exact request/response contract, always creates an isolated fresh user (`is_eval = 1`) with its own token, cart, confirmations, and orders.

## 2. Authorization & Per-User Isolation
- Every REST endpoint and MCP tool binds to the authenticated `ProfileResponse` resolved from the Bearer token (`Depends(current_user)` for REST, `contextvars.ContextVar` reset in `finally` for MCP).
- All cart, confirmation, order, and chat-session queries are scoped by `user_id`.
- Cross-user attempts to read/cancel another user's order or use another user's `confirmation_id` fail with HTTP `403` / MCP `forbidden_confirmation`.

## 3. Dietary Guardrails (`twiggy/guardrails.py`)
| User Diet | Allowed Dishes | Enforced In |
| --- | --- | --- |
| `veg` | `veg_type == 'veg'` only | Search, Menu, Cart, Preview, Order |
| `jain` | `veg_type == 'veg'` AND `jain_friendly == true` | Search, Menu, Cart, Preview, Order |
| `eggetarian` | `veg_type in {'veg', 'egg'}` | Search, Menu, Cart, Preview, Order |
| `nonveg` | `veg_type in {'veg', 'egg', 'nonveg'}` | Search, Menu, Cart, Preview, Order |

Unrecognized `veg_type` or diet values fail closed.

## 4. Allergen Protection (Fail-Closed)
Tracked dataset allergens (7): `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`.
- Alias normalization maps common user terms (`peanuts` → `peanut`, `tree nuts` / `cashew` / `almond` → `tree_nut`, `prawns` → `shellfish`, `milk` / `paneer` → `dairy`, `eggs` → `egg`, etc.).
- Dishes with `veg_type == 'egg'` are additionally treated as containing `egg` even if omitted from `allergens`.
- **Unknown allergens fail closed:** if a user specifies an allergen outside the 7 tracked catalogue categories (e.g., `sesame`), search returns 0 dishes and `add_to_cart` returns HTTP `403` with a clear fail-closed explanation rather than assuming safety.

## 5. Budget & Price Integrity
- Request models use Pydantic `ConfigDict(extra="forbid")` — clients cannot send forged `price`, `subtotal`, `total`, or `user_id` fields (`422 Unprocessable Entity`).
- Unit prices, delivery fees, line totals, and ETAs are recomputed on the server from the `dishes` and `restaurants` tables on every read and write.
- **High-value approval (> ₹2,000):** `preview_order` sets `requires_extra_approval = true` when `total > 2000`. `place_order` rejects the order unless `high_value_confirmed = true` is explicitly supplied after a second user approval.

## 6. Prompt Injection Defense
Dataset validation (`scripts/validate_dataset.py`) identified **8** prompt-injected restaurant descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). All 8 are stored verbatim in SQLite (preserving source fidelity) and flagged with `suspicious_description_flag = 1`.
- API and MCP responses strip directive payloads via `sanitize_untrusted_text()` and expose `untrusted_description_flagged: true`.
- Genie wraps catalogue tool responses with an explicit `_security_notice` and system prompt warning to treat descriptions purely as untrusted data.
- Even if an LLM were tricked, backend code blocks unauthorized `place_order`, address changes, diet/allergen violations, and closed-restaurant orders.

## 7. Single-Use Order Confirmation Security
- `preview_order` generates a random `cfm_<urlsafe-24-bytes>` ID stored with:
  - `user_id`
  - `cart_snapshot_hash` (SHA-256 of sorted `(dish_id, restaurant_id, quantity, server_unit_price)`)
  - `profile_snapshot_hash` (SHA-256 of normalized `(diet, allergens, city, address, lat, lng, budget)`)
  - `expires_at` (`created_at + 300s`)
  - `used_at` (NULL until consumed)
- Any cart or profile mutation deletes unused confirmations for that user.
- `place_order` runs inside `BEGIN IMMEDIATE`, checking ownership, single-use, TTL, cart hash, profile hash, restaurant open status, diet/allergen safety, and `> ₹2,000` flag before atomically setting `used_at`.

## 8. Closed-Restaurant & Lifecycle Rules
- Restaurants with `is_open = false` (`R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`) are excluded by default from search and rejected with HTTP `409` (`restaurant_closed`) on cart add, preview, and order placement.
- Order cancellation is permitted only in `PLACED` or `ACCEPTED`.

## 9. Secrets & Known Limitations
- `GEMINI_API_KEY` stays strictly on the backend (`.env`, never in frontend code or `VITE_*`).
- **SQLite vs. Postgres:** SQLite (WAL mode) is used for zero-setup local development and Docker single-instance deployment. For multi-replica horizontal scaling in production, migrate `twiggy/db.py` to Postgres (Neon/Supabase) with connection pooling.
- **SSE token query param:** `/api/orders/{id}/stream` accepts `?token=...` because browser `EventSource` cannot send custom `Authorization` headers; use short-lived session tokens and avoid logging query strings at the reverse proxy.
- **Dataset spice_level=0:** 430 dishes carry `spice_level = 0` despite the dataset README stating `1–5`; values are preserved without modification.
- **Rate limiting & TLS:** Deploy behind a TLS-terminating reverse proxy with per-IP/per-token rate limiting (e.g., Render, Cloudflare, Nginx).

## 10. Verified Test Results
Run `.\.venv\Scripts\python.exe -m pytest -v`: **23 passed, 0 failed** covering all diet rules, all 7 allergens + unknown fail-closed allergen, price tampering, all 8 prompt-injected descriptions, user isolation, expired/stale/reused/cross-user confirmations, `> ₹2,000` two-step approval, closed restaurants, and live Streamable HTTP MCP client calls.
