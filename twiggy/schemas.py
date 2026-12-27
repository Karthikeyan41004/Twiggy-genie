"""Pydantic request and response schemas for REST API, MCP server, and Genie Agent."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]
OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=100)
    address: str = Field(default="City Center", min_length=2, max_length=300)
    city: str = Field(default="Bengaluru", min_length=2, max_length=80)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: float = Field(default=500.0, gt=0, le=50000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    """Exact contract required by automated evaluators."""

    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: float = Field(default=500.0, gt=0, le=100000)
    address: str | None = None
    name: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class EvalTokenResponse(BaseModel):
    token: str


class ProfileResponse(BaseModel):
    id: str
    email: str
    name: str
    address: str
    city: str
    lat: float
    lng: float
    diet: DietType
    allergens: list[str]
    budget: float
    created_at: str
    updated_at: str


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, min_length=2, max_length=300)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: float | None = Field(default=None, gt=0, le=50000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class AuthResponse(BaseModel):
    token: str
    user: ProfileResponse


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str | None = None
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None
    distance_km: float | None = None
    travel_minutes: int | None = None


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    untrusted_description_flagged: bool = False
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    travel_minutes: int | None = None
    estimated_eta_minutes: int | None = None
    safe_dishes_count: int | None = None
    matching_dishes: list[DishResponse] = Field(default_factory=list)


class SearchResponse(BaseModel):
    restaurants: list[RestaurantResponse]
    total_restaurants: int
    applied_filters: dict[str, Any]
    safety_note: str | None = None


class MenuResponse(BaseModel):
    restaurant: RestaurantResponse
    dishes: list[DishResponse]
    excluded_unsafe_count: int
    safety_note: str | None = None


class CartItemRequest(BaseModel):
    # Extra fields forbidden so frontend cannot inject fake `price`, `total`, or `user_id`.
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=0, le=50)
    replace_cart: bool = False


class CartQuantityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(..., ge=0, le=50)


class CartItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int
    eta_minutes: int


class CartResponse(BaseModel):
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    items: list[CartItemResponse]
    item_count: int
    subtotal: float
    delivery_fee: float
    total: float
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
    within_budget: bool
    budget: float
    requires_extra_approval: bool


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: str
    expires_in_seconds: int
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemResponse]
    subtotal: float
    delivery_fee: float
    total: float
    delivery_address: str
    eta_minutes: int
    budget: float
    within_budget: bool
    requires_extra_approval: bool
    approval_message: str


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: str = Field(..., min_length=8, max_length=256)
    high_value_confirmed: bool = False


class OrderCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default="Cancelled by user", max_length=300)


class OrderStatusEvent(BaseModel):
    status: OrderStatus
    timestamp: str
    note: str | None = None


class OrderResponse(BaseModel):
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str
    confirmation_id: str
    status: OrderStatus
    items: list[CartItemResponse]
    subtotal: float
    delivery_fee: float
    total: float
    delivery_address: str
    eta_minutes: int
    high_value_approved: bool
    status_history: list[OrderStatusEvent]
    created_at: str
    updated_at: str
    cancelled_at: str | None = None
    cancel_reason: str | None = None
    can_cancel: bool = False


class AgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=64)
    confirm_high_value: bool = False


class ToolTraceEntry(BaseModel):
    tool: str
    arguments: dict[str, Any]
    status: Literal["ok", "error"]
    summary: str
    duration_ms: float | None = None


class AgentChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_trace: list[ToolTraceEntry]
    recommended_dishes: list[DishResponse] = Field(default_factory=list)
    cart: CartResponse | None = None
    order_preview: OrderPreviewResponse | None = None
    placed_order: OrderResponse | None = None
    needs_confirmation: bool = False
    needs_high_value_approval: bool = False
    model_used: str = "gemini"


class AgentSessionSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


class AgentMessageRecord(BaseModel):
    id: str
    role: str
    content: str
    tool_trace: list[ToolTraceEntry] = Field(default_factory=list)
    recommended_dishes: list[DishResponse] = Field(default_factory=list)
    order_preview: OrderPreviewResponse | None = None
    created_at: str
