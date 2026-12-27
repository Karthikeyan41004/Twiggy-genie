import type {
  AgentMessageRecord,
  AgentSessionSummary,
  Cart,
  DietType,
  MenuResponse,
  MetaInfo,
  Order,
  OrderPreview,
  Profile,
  Restaurant,
  SearchResponse,
} from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const TOKEN_KEY = 'twiggy_genie_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code: string | undefined;
    try {
      const data = await res.json();
      msg = data.error || data.detail || msg;
      code = data.code;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(msg, res.status, code);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    request<{ status: string; restaurants: number; dishes: number; gemini_configured: boolean }>('/api/health'),

  meta: () => request<MetaInfo>('/api/meta'),

  signup: (payload: {
    email: string;
    password: string;
    name: string;
    address: string;
    city: string;
    diet: DietType;
    allergens: string[];
    budget: number;
  }) => request<{ token: string; user: Profile }>('/api/signup', { method: 'POST', body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    request<{ token: string; user: Profile }>('/api/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  evalToken: (profile: { diet: DietType; allergens: string[]; city: string; budget: number }) =>
    request<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(profile),
    }),

  getProfile: () => request<Profile>('/api/profile'),

  updateProfile: (updates: Partial<Pick<Profile, 'name' | 'address' | 'city' | 'diet' | 'allergens' | 'budget'>>) =>
    request<Profile>('/api/profile', { method: 'PUT', body: JSON.stringify(updates) }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    return request<SearchResponse>(`/api/restaurants?${qs.toString()}`);
  },

  getRestaurant: (id: string) => request<Restaurant>(`/api/restaurants/${encodeURIComponent(id)}`),

  getMenu: (id: string, params?: { max_price?: number; min_spice?: number; max_spice?: number; search?: string }) => {
    const qs = new URLSearchParams();
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
      });
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<MenuResponse>(`/api/restaurants/${encodeURIComponent(id)}/menu${suffix}`);
  },

  getCart: () => request<Cart>('/api/cart'),

  addToCart: (dish_id: string, quantity = 1, replace_cart = false) =>
    request<Cart>('/api/cart/items', {
      method: 'POST',
      body: JSON.stringify({ dish_id, quantity, replace_cart }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: 'PUT',
      body: JSON.stringify({ quantity }),
    }),

  removeCartItem: (dish_id: string) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: 'DELETE' }),

  previewOrder: () => request<OrderPreview>('/api/orders/preview', { method: 'POST' }),

  placeOrder: (confirmation_id: string, high_value_confirmed = false) =>
    request<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),

  listOrders: () => request<Order[]>('/api/orders'),

  getOrder: (orderId: string) => request<Order>(`/api/orders/${encodeURIComponent(orderId)}`),

  cancelOrder: (orderId: string, reason = 'Cancelled by user') =>
    request<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  orderStreamUrl: (orderId: string) => {
    const token = getStoredToken() || '';
    return `${API_BASE}/api/orders/${encodeURIComponent(orderId)}/stream?token=${encodeURIComponent(token)}`;
  },

  listSessions: () => request<AgentSessionSummary[]>('/api/agent/sessions'),

  getSessionMessages: (sessionId: string) =>
    request<AgentMessageRecord[]>(`/api/agent/sessions/${encodeURIComponent(sessionId)}/messages`),

  getUsualMeal: () =>
    request<{ usual: { restaurant_id: string; restaurant_name: string; dish_id: string; dish_name: string; times_ordered: number; unit_price: number } | null }>(
      '/api/agent/usual'
    ),

  async streamAgentChat(
    payload: { message: string; session_id?: string | null; confirm_high_value?: boolean },
    onEvent: (event: string, data: unknown) => void
  ): Promise<void> {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/api/agent/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok || !res.body) {
      throw new ApiError(`Agent stream error (${res.status})`, res.status);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const chunks = buffer.split('\n\n');
      buffer = chunks.pop() || '';
      for (const chunk of chunks) {
        const lines = chunk.split('\n');
        let eventName = 'message';
        let dataStr = '';
        for (const line of lines) {
          if (line.startsWith('event:')) eventName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataStr += line.slice(5).trim();
        }
        if (dataStr) {
          try {
            onEvent(eventName, JSON.parse(dataStr));
          } catch {
            onEvent(eventName, { text: dataStr });
          }
        }
      }
    }
  },
};
