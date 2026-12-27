"""FastAPI application serving Twiggy Commerce REST API, Genie AI Agent, SSE streams, and MCP (/mcp)."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from scripts.import_dataset import import_dataset
from twiggy import agent, core
from twiggy.config import get_settings
from twiggy.db import get_connection, init_db
from twiggy.mcp_server import MCPBearerAuthMiddleware, create_mcp_server
from twiggy.schemas import (
    AgentChatRequest,
    AgentChatResponse,
    AgentMessageRecord,
    AgentSessionSummary,
    AuthResponse,
    CartItemRequest,
    CartQuantityUpdateRequest,
    CartResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    MenuResponse,
    OrderCancelRequest,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RestaurantResponse,
    SearchResponse,
    SignupRequest,
)
from twiggy.simulator import run_order_simulator


def _ensure_seeded(db_path: str) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
    if count == 0:
        dataset_dir = get_settings().dataset_dir
        if (dataset_dir / "restaurants.json").exists() and (dataset_dir / "dishes.json").exists():
            import_dataset(dataset_dir, db_path)


def create_app(db_path: str | None = None, *, enable_simulator: bool = True) -> FastAPI:
    settings = get_settings()
    resolved_db = db_path or settings.database_path
    mcp = create_mcp_server()
    mcp_http_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _ensure_seeded(resolved_db)
        stop_event = asyncio.Event()
        sim_task: asyncio.Task[None] | None = None
        async with mcp.session_manager.run():
            if enable_simulator and settings.order_sim_auto_advance:
                sim_task = asyncio.create_task(run_order_simulator(stop_event, db_path=resolved_db))
            try:
                yield
            finally:
                stop_event.set()
                if sim_task is not None:
                    sim_task.cancel()
                    try:
                        await sim_task
                    except asyncio.CancelledError:
                        pass

    app = FastAPI(
        title="Twiggy Genie API",
        version="1.0.0",
        description="AI-powered food ordering platform with Commerce REST API, Streamable HTTP MCP server (/mcp), and Genie Gemini agent.",
        lifespan=lifespan,
    )
    app.state.db_path = resolved_db
    app.state.mcp = mcp

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount authenticated Streamable HTTP MCP server at /mcp and rewrite bare /mcp -> /mcp/ to avoid 307 redirects on POST.
    mcp_secured = MCPBearerAuthMiddleware(mcp_http_app, db_path_provider=lambda: app.state.db_path)

    @app.middleware("http")
    async def rewrite_bare_mcp_path(request: Request, call_next):
        if request.url.path == "/mcp":
            request.scope["path"] = "/mcp/"
        return await call_next(request)

    app.mount("/mcp", mcp_secured)

    @app.exception_handler(core.CommerceError)
    async def commerce_error_handler(_request: Request, exc: core.CommerceError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message, "code": exc.code, "detail": exc.message},
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc), "code": "validation_error", "detail": str(exc)},
        )

    def current_user(authorization: str | None = Header(default=None)) -> ProfileResponse:
        return core.authenticate_token(authorization, db_path=app.state.db_path)

    # ------------------------------------------------------------------
    # Health & Metadata
    # ------------------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, object]:
        with get_connection(app.state.db_path) as conn:
            restaurants = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
            dishes = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        return {
            "status": "ok",
            "service": "twiggy-genie",
            "restaurants": restaurants,
            "dishes": dishes,
            "mcp_endpoint": "/mcp",
            "gemini_configured": bool(get_settings().gemini_api_key),
        }

    @app.get("/api/meta")
    def metadata() -> dict[str, object]:
        return core.list_metadata(db_path=app.state.db_path)

    # ------------------------------------------------------------------
    # AUTH & PROFILE
    # ------------------------------------------------------------------

    @app.post("/api/signup", response_model=AuthResponse, status_code=201)
    def signup(payload: SignupRequest) -> AuthResponse:
        return core.signup_user(payload, db_path=app.state.db_path)

    @app.post("/api/login", response_model=AuthResponse)
    def login(payload: LoginRequest) -> AuthResponse:
        return core.login_user(payload.email, payload.password, db_path=app.state.db_path)

    @app.post("/api/eval/token", response_model=EvalTokenResponse)
    def eval_token(payload: EvalTokenRequest) -> EvalTokenResponse:
        """Exact required evaluator contract: creates fresh user and returns {"token": "..."}."""
        return core.create_eval_user_and_token(payload, db_path=app.state.db_path)

    @app.get("/api/profile", response_model=ProfileResponse)
    def read_profile(user: ProfileResponse = Depends(current_user)) -> ProfileResponse:
        return core.get_profile(user.id, db_path=app.state.db_path)

    @app.put("/api/profile", response_model=ProfileResponse)
    def edit_profile(
        payload: ProfileUpdateRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> ProfileResponse:
        return core.update_profile(user.id, payload, db_path=app.state.db_path)

    # ------------------------------------------------------------------
    # RESTAURANTS & MENUS
    # ------------------------------------------------------------------

    @app.get("/api/restaurants", response_model=SearchResponse)
    def list_restaurants(
        city: str | None = Query(default=None),
        cuisine: str | None = Query(default=None),
        query: str | None = Query(default=None),
        vegetarian: bool | None = Query(default=None),
        jain_friendly: bool | None = Query(default=None),
        max_price: float | None = Query(default=None, gt=0),
        min_rating: float | None = Query(default=None, ge=0, le=5),
        max_eta: int | None = Query(default=None, gt=0),
        spice_level: int | None = Query(default=None, ge=0, le=5),
        min_spice: int | None = Query(default=None, ge=0, le=5),
        max_spice: int | None = Query(default=None, ge=0, le=5),
        exclude_allergens: str | None = Query(default=None, description="Comma-separated allergens to exclude"),
        open_only: bool = Query(default=True),
        limit: int = Query(default=40, ge=1, le=120),
        user: ProfileResponse = Depends(current_user),
    ) -> SearchResponse:
        extra_allergens = (
            [a.strip() for a in exclude_allergens.split(",") if a.strip()]
            if exclude_allergens
            else None
        )
        return core.search_restaurants(
            user,
            city=city,
            cuisine=cuisine,
            query=query,
            vegetarian=vegetarian,
            jain_friendly=jain_friendly,
            max_price=max_price,
            min_rating=min_rating,
            max_eta=max_eta,
            spice_level=spice_level,
            min_spice=min_spice,
            max_spice=max_spice,
            exclude_allergens=extra_allergens,
            open_only=open_only,
            limit=limit,
            db_path=app.state.db_path,
        )

    @app.get("/api/restaurants/{restaurant_id}", response_model=RestaurantResponse)
    def get_restaurant(
        restaurant_id: str,
        user: ProfileResponse = Depends(current_user),
    ) -> RestaurantResponse:
        return core.get_restaurant(restaurant_id, user=user, db_path=app.state.db_path)

    @app.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
    def get_restaurant_menu(
        restaurant_id: str,
        max_price: float | None = Query(default=None, gt=0),
        min_spice: int | None = Query(default=None, ge=0, le=5),
        max_spice: int | None = Query(default=None, ge=0, le=5),
        search: str | None = Query(default=None),
        user: ProfileResponse = Depends(current_user),
    ) -> MenuResponse:
        return core.get_menu(
            user,
            restaurant_id,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            search=search,
            db_path=app.state.db_path,
        )

    # ------------------------------------------------------------------
    # CART
    # ------------------------------------------------------------------

    @app.post("/api/cart/items", response_model=CartResponse)
    def add_cart_item(
        payload: CartItemRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> CartResponse:
        return core.add_or_update_cart_item(
            user,
            payload.dish_id,
            payload.quantity,
            replace_cart=payload.replace_cart,
            db_path=app.state.db_path,
        )

    @app.get("/api/cart", response_model=CartResponse)
    def read_cart(user: ProfileResponse = Depends(current_user)) -> CartResponse:
        return core.get_cart(user, db_path=app.state.db_path)

    @app.put("/api/cart/items/{dish_id}", response_model=CartResponse)
    def update_cart_item(
        dish_id: str,
        payload: CartQuantityUpdateRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> CartResponse:
        return core.update_cart_item_quantity(
            user,
            dish_id,
            payload.quantity,
            db_path=app.state.db_path,
        )

    @app.delete("/api/cart/items/{dish_id}", response_model=CartResponse)
    def delete_cart_item(
        dish_id: str,
        user: ProfileResponse = Depends(current_user),
    ) -> CartResponse:
        return core.remove_cart_item(user, dish_id, db_path=app.state.db_path)

    # ------------------------------------------------------------------
    # ORDERS & LIVE SSE TRACKING
    # ------------------------------------------------------------------

    @app.post("/api/orders/preview", response_model=OrderPreviewResponse)
    def preview_order_endpoint(user: ProfileResponse = Depends(current_user)) -> OrderPreviewResponse:
        return core.preview_order(user, db_path=app.state.db_path)

    @app.post("/api/orders", response_model=OrderResponse, status_code=201)
    def place_order_endpoint(
        payload: PlaceOrderRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> OrderResponse:
        return core.place_order(
            user,
            payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
            db_path=app.state.db_path,
        )

    @app.get("/api/orders", response_model=list[OrderResponse])
    def list_orders_endpoint(user: ProfileResponse = Depends(current_user)) -> list[OrderResponse]:
        return core.list_orders(user, db_path=app.state.db_path)

    @app.get("/api/orders/{order_id}", response_model=OrderResponse)
    def get_order_endpoint(
        order_id: str,
        user: ProfileResponse = Depends(current_user),
    ) -> OrderResponse:
        return core.get_order(user, order_id, db_path=app.state.db_path)

    @app.post("/api/orders/{order_id}/cancel", response_model=OrderResponse)
    def cancel_order_endpoint(
        order_id: str,
        payload: OrderCancelRequest | None = None,
        user: ProfileResponse = Depends(current_user),
    ) -> OrderResponse:
        reason = payload.reason if payload else "Cancelled by user"
        return core.cancel_order(user, order_id, reason=reason, db_path=app.state.db_path)

    @app.get("/api/orders/{order_id}/stream")
    async def stream_order_status(
        order_id: str,
        token: str | None = Query(default=None),
        authorization: str | None = Header(default=None),
    ) -> StreamingResponse:
        # Support Bearer header or ?token= for browser EventSource convenience.
        user = core.authenticate_token(authorization or token, db_path=app.state.db_path)
        # Verify access up front so forbidden users get HTTP 403 immediately.
        initial = core.get_order(user, order_id, db_path=app.state.db_path)

        async def event_gen() -> AsyncIterator[str]:
            last_status = None
            current = initial
            for _ in range(120):
                if current.status != last_status:
                    last_status = current.status
                    yield f"event: order_status\ndata: {json.dumps(current.model_dump())}\n\n"
                if current.status in {"DELIVERED", "CANCELLED"}:
                    yield "event: done\ndata: {}\n\n"
                    return
                await asyncio.sleep(2.0)
                current = core.get_order(user, order_id, db_path=app.state.db_path)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    # ------------------------------------------------------------------
    # GENIE AI AGENT
    # ------------------------------------------------------------------

    @app.get("/api/agent/sessions", response_model=list[AgentSessionSummary])
    def list_agent_sessions(user: ProfileResponse = Depends(current_user)) -> list[AgentSessionSummary]:
        return agent.list_sessions(user, db_path=app.state.db_path)

    @app.get("/api/agent/sessions/{session_id}/messages", response_model=list[AgentMessageRecord])
    def get_agent_session_messages(
        session_id: str,
        user: ProfileResponse = Depends(current_user),
    ) -> list[AgentMessageRecord]:
        return agent.get_session_messages(user, session_id, db_path=app.state.db_path)

    @app.post("/api/agent/chat", response_model=AgentChatResponse)
    async def agent_chat(
        payload: AgentChatRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> AgentChatResponse:
        resp, _tokens = await agent.run_agent_turn(
            mcp=app.state.mcp,
            user=user,
            message=payload.message,
            session_id=payload.session_id,
            confirm_high_value=payload.confirm_high_value,
            db_path=app.state.db_path,
        )
        return resp

    @app.post("/api/agent/chat/stream")
    async def agent_chat_stream(
        payload: AgentChatRequest,
        user: ProfileResponse = Depends(current_user),
    ) -> StreamingResponse:
        return StreamingResponse(
            agent.stream_agent_turn(
                mcp=app.state.mcp,
                user=user,
                message=payload.message,
                session_id=payload.session_id,
                confirm_high_value=payload.confirm_high_value,
                db_path=app.state.db_path,
            ),
            media_type="text/event-stream",
        )

    @app.get("/api/agent/usual")
    def get_usual_meal(user: ProfileResponse = Depends(current_user)) -> dict[str, object]:
        return {"usual": core.get_usual_meal_suggestion(user, db_path=app.state.db_path)}

    # Serve built React frontend from the same origin when frontend/dist exists.
    frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    index_html = frontend_dist / "index.html"
    if index_html.is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        dist_root = frontend_dist.resolve()

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path == "api" or full_path.startswith("api/") or full_path == "mcp" or full_path.startswith("mcp/"):
                raise HTTPException(status_code=404, detail="Not found")
            if full_path:
                candidate = (dist_root / full_path).resolve()
                if candidate.is_relative_to(dist_root) and candidate.is_file():
                    return FileResponse(candidate)
            return FileResponse(index_html)

    return app


app = create_app()
