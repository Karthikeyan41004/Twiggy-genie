export type DietType = 'veg' | 'jain' | 'eggetarian' | 'nonveg';

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED';

export interface Profile {
  id: string;
  email: string;
  name: string;
  address: string;
  city: string;
  lat: number;
  lng: number;
  diet: DietType;
  allergens: string[];
  budget: number;
  created_at: string;
  updated_at: string;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string;
  name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  eta_minutes?: number;
  distance_km?: number;
  travel_minutes?: number;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  untrusted_description_flagged: boolean;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km?: number;
  travel_minutes?: number;
  estimated_eta_minutes?: number;
  safe_dishes_count?: number;
  matching_dishes: Dish[];
}

export interface SearchResponse {
  restaurants: Restaurant[];
  total_restaurants: number;
  applied_filters: Record<string, unknown>;
  safety_note?: string;
}

export interface MenuResponse {
  restaurant: Restaurant;
  dishes: Dish[];
  excluded_unsafe_count: number;
  safety_note?: string;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
  eta_minutes: number;
}

export interface Cart {
  user_id: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  restaurant_is_open?: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  total: number;
  estimated_eta_minutes?: number | null;
  distance_km?: number | null;
  within_budget: boolean;
  budget: number;
  requires_extra_approval: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  expires_in_seconds: number;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  delivery_address: string;
  eta_minutes: number;
  budget: number;
  within_budget: boolean;
  requires_extra_approval: boolean;
  approval_message: string;
}

export interface OrderStatusEvent {
  status: OrderStatus;
  timestamp: string;
  note?: string;
}

export interface Order {
  id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string;
  confirmation_id: string;
  status: OrderStatus;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  delivery_address: string;
  eta_minutes: number;
  high_value_approved: boolean;
  status_history: OrderStatusEvent[];
  created_at: string;
  updated_at: string;
  cancelled_at?: string | null;
  cancel_reason?: string | null;
  can_cancel: boolean;
}

export interface ToolTraceEntry {
  tool: string;
  arguments: Record<string, unknown>;
  status: 'ok' | 'error';
  summary: string;
  duration_ms?: number;
}

export interface AgentSessionSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface AgentMessageRecord {
  id: string;
  role: 'user' | 'assistant' | 'tool';
  content: string;
  tool_trace: ToolTraceEntry[];
  recommended_dishes: Dish[];
  order_preview?: OrderPreview | null;
  created_at: string;
}

export interface AgentChatResponse {
  session_id: string;
  reply: string;
  tool_trace: ToolTraceEntry[];
  recommended_dishes: Dish[];
  cart?: Cart | null;
  order_preview?: OrderPreview | null;
  placed_order?: Order | null;
  needs_confirmation: boolean;
  needs_high_value_approval: boolean;
  model_used: string;
}

export interface MetaInfo {
  cities: string[];
  cuisines: string[];
  allergens: string[];
  diets: DietType[];
}

export type PageKey =
  | 'genie'
  | 'discover'
  | 'menu'
  | 'cart'
  | 'confirm'
  | 'tracking'
  | 'history'
  | 'profile';
