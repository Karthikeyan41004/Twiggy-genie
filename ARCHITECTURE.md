# Twiggy Genie — Architecture

## 1. High-Level Overview

```mermaid
flowchart LR
  User["Web User / Mobile"] --> FE["React + Vite Frontend"]
  Ext["External MCP Client\n(Claude Desktop, Cursor, Inspector)"] -->|"Bearer Token\nStreamable HTTP /mcp"| MCP["MCP Server\n(twiggy/mcp_server.py)"]
  Eval["Automated Eval Harness"] -->|"POST /api/eval/token"| API["FastAPI Backend\n(twiggy/server.py)"]
  FE -->|"Bearer Token\nREST + SSE /api/*"| API
  API --> Agent["Genie AI Agent\n(twiggy/agent.py + Gemini)"]
  Agent -->|"Same 8 MCP Tools"| MCP
  API --> Core["Commerce Core\n(twiggy/core.py)"]
  MCP --> Core
  Core --> Guard["Guardrails & Security\n(guardrails.py / security.py)"]
  Core --> DB[("SQLite (WAL)\nrestaurants, dishes, users,\ncarts, confirmations, orders")]
  Sim["Order Simulator\n(twiggy/simulator.py)"] --> DB
```

## 2. Component Responsibilities

| Module | Responsibility |
| --- | --- |
| `twiggy/core.py` | **Single source of truth** for auth, profile, search, menus, carts, ETA math, order previews, atomic order placement, cancellation, and preference memory (`get_usual_meal_suggestion`). |
| `twiggy/guardrails.py` | Pure functions enforcing diet rules, allergen exclusions (fail-closed for unknown allergens), Haversine distance + travel ETA, and server-authoritative delivery fees. |
| `twiggy/security.py` | Scrypt password hashing, opaque token generation + SHA-256 hashing, confirmation IDs, deterministic snapshot hashing, and prompt-injection detection/sanitization. |
| `twiggy/db.py` | SQLite WAL schema initialization and connection management with foreign-key enforcement. |
| `twiggy/simulator.py` | Configurable order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`). |
| `twiggy/mcp_server.py` | Official Python MCP SDK (`FastMCP`) Streamable HTTP server mounted at `/mcp`, secured by `MCPBearerAuthMiddleware`, exposing 8 typed tools. |
| `twiggy/agent.py` | Google Gemini (`google-genai`) tool-calling orchestrator using the exact same 8 MCP tools, code-level confirmation gating, persistent multi-turn chat sessions, and SSE streaming. |
| `twiggy/server.py` | FastAPI application mounting REST `/api/*`, Agent `/api/agent/*`, SSE `/api/orders/{id}/stream`, and MCP `/mcp`. |
| `frontend/` | React 18 + Vite + TypeScript + Tailwind CSS web app (9 pages, live cart drawer, streaming tool trace, order confirmation, SSE tracking). |
| `evaluations/` | Reproducible evaluation suite running official sample intents against isolated users via `/api/eval/token`. |

## 3. Data Flow & ETA Calculation

- All source dataset IDs (`R001`–`R120`, `D0001`–`D3000`) are imported verbatim by `scripts/import_dataset.py`.
- Delivery ETA is computed dynamically per user location:
  - `distance_km = haversine_km(restaurant.lat, restaurant.lng, user.lat, user.lng)`
  - `travel_minutes = max(5, round(4 + distance_km * 3.0))`
  - `eta_minutes = dish.prep_minutes + travel_minutes`
- Both REST (`GET /api/restaurants`, `GET /api/restaurants/{id}/menu`) and MCP (`search_restaurants`, `get_menu`) call `twiggy/core.py` directly so there is zero duplicated commerce logic.

## 4. MCP Architecture (`/mcp`)

- Transport: **Streamable HTTP** (`stateless_http=True`, `json_response=True`).
- Auth: `MCPBearerAuthMiddleware` validates `Authorization: Bearer <token>` on every request and binds the authenticated `ProfileResponse` into a `ContextVar`.
- Tools (8):
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`

## 5. AI Tool-Calling & Confirmation Flow

```mermaid
sequenceDiagram
  participant U as User
  participant G as Genie Agent
  participant M as MCP Server (/mcp)
  participant C as Commerce Core

  U->>G: "Find spicy veg under ₹300, no peanuts"
  G->>M: search_restaurants(min_spice=3, max_price=300)
  M->>C: filter by diet=veg, allergen!=peanut, ETA
  C-->>G: Safe restaurants & dishes (descriptions sanitized)
  G-->>U: Recommendations + dish cards

  U->>G: "Make it two"
  G->>M: add_to_cart(dish_id, quantity=2)
  G->>M: view_cart()
  G->>M: preview_order()
  M->>C: Generate single-use cfm_... (TTL 5m, snapshot hashes)
  C-->>G: Preview + confirmation_id
  G-->>U: Show cart breakdown & ask "Confirm?"

  Note over G: Code blocks place_order if user did not explicitly confirm

  U->>G: "Yes, place the order"
  G->>M: place_order(confirmation_id)
  M->>C: Atomic verify (owner, unused, TTL, hashes, safety, >₹2000 rule)
  C-->>G: Order PLACED
  G-->>U: Order confirmation + live tracking
```

## 6. Why the Confirmation ID Lives in Code

LLM prompts are probabilistic—an injected restaurant description or ambiguous phrasing ("looks good") could otherwise trigger an unintended real order. Storing a cryptographically random, single-use, 5-minute `confirmation_id` bound to both `cart_snapshot_hash` and `profile_snapshot_hash` in SQLite makes order placement **deterministically impossible** without:
1. A prior server-side `preview_order` call,
2. Zero modifications to the cart or dietary profile since preview,
3. Ownership by the same authenticated user,
4. Unused, unexpired status, and
5. A second explicit `high_value_confirmed=true` flag whenever `total > ₹2,000`.
