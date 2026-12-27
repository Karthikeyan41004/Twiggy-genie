# Twiggy Genie

**Your food. Your preferences. Your AI.**

Twiggy Genie is an AI-powered food ordering platform across 6 Indian cities (120 restaurants, 3,000 dishes) combining:
1. **Twiggy Commerce REST API** (FastAPI + SQLite WAL, single source of truth in `twiggy/core.py`)
2. **Hardened Remote MCP Server** (official Python MCP SDK, Streamable HTTP at `/mcp`, Bearer token auth per user, 8 typed tools)
3. **Genie AI Agent** (Google Gemini tool-calling over the same 8 MCP tools, multi-turn sessions, code-level confirmation gating, SSE streaming)
4. **React + Vite + TypeScript Web App** (warm cream & emerald food-tech UI, live cart drawer, MCP tool-call trace, order confirmation & SSE tracking)

---

## Features

- **Auth & Per-User Isolation:** Signup, login, profile management (city, address, diet, allergens, default budget), scrypt password hashing, SHA-256 hashed opaque bearer tokens, exact `POST /api/eval/token` contract.
- **Hard Backend Guardrails:** Strict `veg` / `jain` / `eggetarian` / `nonveg` enforcement, 7 tracked allergens + **fail-closed** unknown allergen handling, closed-restaurant blocking (`409`), price-tampering rejection (`extra="forbid"`), prompt-injection flagging & stripping (all 8 injected restaurant descriptions flagged).
- **Dynamic ETA & Order Simulator:** `ETA = prep_minutes + travel_minutes` (Haversine distance), lifecycle `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, cancellation permitted in `PLACED`/`ACCEPTED`.
- **Single-Use Confirmation Security:** `preview_order` issues a random 5-minute `cfm_*` confirmation ID bound to cart & profile SHA-256 snapshots. Orders exceeding **₹2,000** require a second explicit approval (`high_value_confirmed=true`).
- **Live Streaming UX & Preference Memory:** SSE chat streaming with readable MCP tool-call trace, live order tracking SSE (`/api/orders/{id}/stream`), and usual-meal memory (`/api/agent/usual`).

---

## Technology Stack

- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLite (WAL), Uvicorn
- **MCP:** Official Python MCP SDK (`mcp>=1.6.0`, Streamable HTTP, `FastMCP`)
- **AI Agent:** Google Gemini (`google-genai`, default `gemini-2.5-flash`)
- **Frontend:** React 18, Vite 6, TypeScript, Tailwind CSS, Lucide Icons
- **Testing:** pytest, pytest-asyncio, official MCP SDK `streamablehttp_client`

---

## Quick Start

### 1. Backend Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Add your GEMINI_API_KEY in .env for live Genie AI responses & live evals
```

### 2. Validate & Import the Dataset

The official dataset is stored untouched in `data/twiggy_genie_v1/`. See [docs/DATASET.md](docs/DATASET.md) for the full validation report.

```powershell
python scripts/validate_dataset.py --json-out docs/dataset_validation_report.json
python scripts/import_dataset.py
```

Verified counts: **120 restaurants** (`R001`–`R120`, 111 open / 9 closed), **3,000 dishes** (`D0001`–`D3000`), **0 missing/invalid/orphan records**, **8 prompt-injected descriptions flagged**.

### 3. Start the Backend (REST + Agent + MCP)

```powershell
uvicorn twiggy.server:app --reload --host 127.0.0.1 --port 8000
```

- REST API docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`
- MCP endpoint: `http://127.0.0.1:8000/mcp` (Streamable HTTP, Bearer token required)

### 4. Start the React Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/mcp` to `http://127.0.0.1:8000` automatically.

---

## Environment Variables

See [.env.example](.env.example):

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(required for live AI)* | Backend-only Gemini API key (never exposed to frontend) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `DATABASE_PATH` | `data/twiggy_genie.db` | SQLite DB path |
| `DATASET_DIR` | `data/twiggy_genie_v1` | Official dataset directory |
| `ORDER_SIM_AUTO_ADVANCE` | `true` | Enable background order lifecycle progression |
| `ORDER_SIM_STEP_SECONDS` | `15` | Seconds per lifecycle status transition |
| `CONFIRMATION_TTL_SECONDS` | `300` | Single-use confirmation ID TTL (5 minutes) |
| `HIGH_VALUE_APPROVAL_THRESHOLD` | `2000` | INR threshold requiring second explicit approval |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed browser origins |

---

## Obtaining an Evaluation Token (`POST /api/eval/token`)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Response:
```json
{"token": "tg_..."}
```

This token works identically for REST `/api/*` and MCP `/mcp` Bearer authentication.

---

## Connecting MCP Inspector to `/mcp`

1. Start the backend server (`uvicorn twiggy.server:app --port 8000`).
2. Generate a fresh user token using `POST /api/eval/token` above.
3. Launch MCP Inspector:
   ```bash
   npx @modelcontextprotocol/inspector
   ```
4. Configure:
   - **Transport Type:** `Streamable HTTP`
   - **URL:** `http://127.0.0.1:8000/mcp`
   - **Authentication / Header:** `Authorization: Bearer <YOUR_TOKEN>`
5. Click **Connect** and invoke all 8 tools:
   `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

---

## Running Tests & Evaluations

### Automated Test Suite (REST, MCP Streamable HTTP, Security, Agent Orchestration)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Latest verified result:** `23 passed, 0 failed` (includes live `streamablehttp_client` connection to uvicorn `/mcp`).

### End-to-End LLM Evaluations (Official 40 Intents)

```powershell
# Requires GEMINI_API_KEY in .env
.\.venv\Scripts\python.exe evaluations/run_evals.py --limit 25
```

Reports are saved to `evaluations/reports/latest_eval.json` and `evaluations/reports/latest_eval.md`.

> **Honest status:** `GEMINI_API_KEY` is **not set** in this local build environment, so live Gemini evaluations have **not** been executed yet. No evaluation metrics have been fabricated or mocked. Set `GEMINI_API_KEY` in `.env` and run the command above to record real task success, violation counts, latency, tool calls, and estimated API cost.

---

## Deployment

Production Docker & Render configs are included:
- [Dockerfile](Dockerfile)
- [docker-compose.yml](docker-compose.yml)
- [render.yaml](render.yaml)

For frontend deployment (Vercel / Netlify), build `frontend/dist` with `npm run build` and set `VITE_API_BASE_URL` to your deployed backend URL.

- **Deployment Links:** *Not deployed yet — ready for you to deploy and publish in a new public GitHub repository.*

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — system design, MCP architecture, tool-calling flow, confirmation ID rationale
- [SECURITY.md](SECURITY.md) — auth, isolation, diet/allergen/budget guardrails, prompt injection defenses
- [docs/DATASET.md](docs/DATASET.md) — complete dataset validation report & flagged prompt-injection table
