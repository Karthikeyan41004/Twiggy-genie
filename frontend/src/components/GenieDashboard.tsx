import React, { useEffect, useRef, useState } from 'react';
import {
  Send,
  Sparkles,
  Plus,
  MessageSquare,
  Wrench,
  CheckCircle2,
  AlertCircle,
  Clock,
  ChevronDown,
  ChevronUp,
  ShoppingBag,
  ShieldCheck,
  AlertTriangle,
} from 'lucide-react';
import { api } from '../api';
import type {
  AgentChatResponse,
  AgentMessageRecord,
  AgentSessionSummary,
  Cart,
  Dish,
  Order,
  OrderPreview,
  Profile,
  ToolTraceEntry,
} from '../types';
import { DietDot, SpiceIndicator, formatINR } from './CuisineBadge';
import { CartPanel } from './CartPanel';

const SUGGESTED_PROMPTS = [
  'Find spicy food under ₹300',
  'Show Jain-friendly restaurants',
  'Find food without peanuts',
  'Order my usual meal',
];

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: 'Searching restaurants',
  get_menu: 'Checking menu',
  add_to_cart: 'Updating cart',
  view_cart: 'Reviewing cart',
  preview_order: 'Generating order preview',
  place_order: 'Placing order',
  track_order: 'Tracking order',
  cancel_order: 'Cancelling order',
};

interface GenieDashboardProps {
  user: Profile;
  cart: Cart | null;
  cartLoading: boolean;
  onAddToCart: (dishId: string, qty?: number) => Promise<void>;
  onUpdateQty: (dishId: string, qty: number) => Promise<void>;
  onRemoveItem: (dishId: string) => Promise<void>;
  onRefreshCart: () => Promise<void>;
  onGoConfirm: () => void;
  onOrderPlaced: (order: Order) => void;
}

export function GenieDashboard({
  user,
  cart,
  cartLoading,
  onAddToCart,
  onUpdateQty,
  onRemoveItem,
  onRefreshCart,
  onGoConfirm,
  onOrderPlaced,
}: GenieDashboardProps) {
  const [sessions, setSessions] = useState<AgentSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AgentMessageRecord[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [streamingReply, setStreamingReply] = useState('');
  const [liveTools, setLiveTools] = useState<ToolTraceEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [expandedTrace, setExpandedTrace] = useState<Record<string, boolean>>({});
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [hvApprovedMap, setHvApprovedMap] = useState<Record<string, boolean>>({});
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const loadSessions = async () => {
    try {
      const list = await api.listSessions();
      setSessions(list);
    } catch {
      // ignore initial list failure
    }
  };

  useEffect(() => {
    void loadSessions();
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingReply, liveTools]);

  const openSession = async (sessionId: string) => {
    setActiveSessionId(sessionId);
    setError(null);
    try {
      const msgs = await api.getSessionMessages(sessionId);
      setMessages(msgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load chat history');
    }
  };

  const startNewChat = () => {
    setActiveSessionId(null);
    setMessages([]);
    setStreamingReply('');
    setLiveTools([]);
    setError(null);
  };

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;
    setError(null);
    setInput('');
    setSending(true);
    setStreamingReply('');
    setLiveTools([]);

    const optimisticUser: AgentMessageRecord = {
      id: `local_${Date.now()}`,
      role: 'user',
      content: text,
      tool_trace: [],
      recommended_dishes: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      let acc = '';
      await api.streamAgentChat({ message: text, session_id: activeSessionId }, (event, data) => {
        if (event === 'tool') {
          setLiveTools((prev) => [...prev, data as ToolTraceEntry]);
        } else if (event === 'delta') {
          const chunk = (data as { text?: string }).text || '';
          acc += chunk;
          setStreamingReply(acc);
        } else if (event === 'error') {
          const errPayload = data as { error?: string };
          setError(errPayload.error || 'Genie encountered an error.');
        } else if (event === 'done') {
          const done = data as AgentChatResponse;
          setActiveSessionId(done.session_id);
          const assistantMsg: AgentMessageRecord = {
            id: `asst_${Date.now()}`,
            role: 'assistant',
            content: done.reply,
            tool_trace: done.tool_trace || [],
            recommended_dishes: done.recommended_dishes || [],
            order_preview: done.order_preview || null,
            created_at: new Date().toISOString(),
          };
          setMessages((prev) => [...prev, assistantMsg]);
          setStreamingReply('');
          setLiveTools([]);
          void onRefreshCart();
          void loadSessions();
          if (done.placed_order) {
            onOrderPlaced(done.placed_order);
          }
        }
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach Genie AI');
    } finally {
      setSending(false);
    }
  };

  const handleConfirmPreview = async (preview: OrderPreview) => {
    setConfirmingId(preview.confirmation_id);
    setError(null);
    try {
      const hvChecked = Boolean(hvApprovedMap[preview.confirmation_id]);
      const order = await api.placeOrder(preview.confirmation_id, hvChecked);
      await onRefreshCart();
      onOrderPlaced(order);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not place order');
    } finally {
      setConfirmingId(null);
    }
  };

  return (
    <div className="flex h-[calc(100vh-4.5rem)] gap-4">
      {/* Left sidebar: new chat + history */}
      <aside className="hidden md:flex w-60 shrink-0 flex-col bg-white border border-twiggy-border rounded-2xl shadow-card overflow-hidden">
        <div className="p-3 border-b border-twiggy-border">
          <button
            onClick={startNewChat}
            className="w-full py-2.5 px-3 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white text-sm font-semibold flex items-center justify-center gap-2 transition"
          >
            <Plus className="w-4 h-4" /> New Chat
          </button>
        </div>
        <div className="px-3 pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
          Chat History
        </div>
        <div className="flex-1 overflow-y-auto px-2 pb-3 space-y-1">
          {sessions.length === 0 ? (
            <p className="text-xs text-neutral-400 px-2 py-4 text-center">
              Your conversations will appear here.
            </p>
          ) : (
            sessions.map((s) => (
              <button
                key={s.id}
                onClick={() => openSession(s.id)}
                className={`w-full text-left px-2.5 py-2 rounded-xl text-xs transition flex items-start gap-2 ${
                  activeSessionId === s.id
                    ? 'bg-twiggy-greenSoft text-twiggy-greenDark font-semibold'
                    : 'text-neutral-700 hover:bg-parchment/70'
                }`}
              >
                <MessageSquare className="w-3.5 h-3.5 shrink-0 mt-0.5 opacity-70" />
                <span className="truncate">{s.title}</span>
              </button>
            ))
          )}
        </div>
        <div className="p-3 border-t border-twiggy-border bg-cream/70 text-[11px] text-neutral-600 space-y-1">
          <div className="flex items-center gap-1.5 font-semibold text-twiggy-green">
            <ShieldCheck className="w-3.5 h-3.5" /> Guardrails Active
          </div>
          <div>Diet: <strong className="capitalize">{user.diet}</strong></div>
          <div>
            Blocked:{' '}
            <strong>{user.allergens.length > 0 ? user.allergens.join(', ') : 'none'}</strong>
          </div>
          <div>Budget: <strong>{formatINR(user.budget)}</strong></div>
        </div>
      </aside>

      {/* Main chat pane */}
      <section className="flex-1 min-w-0 flex flex-col bg-white border border-twiggy-border rounded-2xl shadow-card overflow-hidden">
        <div className="px-4 py-3 border-b border-twiggy-border flex items-center justify-between bg-cream/40">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-twiggy-greenSoft text-twiggy-green flex items-center justify-center">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <h2 className="font-semibold text-sm text-charcoal">Genie AI Ordering Assistant</h2>
              <p className="text-[11px] text-neutral-500">
                Using 8 authenticated MCP tools · {user.city} · {user.diet}
              </p>
            </div>
          </div>
          <button
            onClick={() => setMobileCartOpen(true)}
            className="xl:hidden inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-twiggy-greenSoft text-twiggy-green text-xs font-semibold"
          >
            <ShoppingBag className="w-3.5 h-3.5" />
            Cart ({cart?.item_count || 0})
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
          {messages.length === 0 && !sending && (
            <div className="max-w-xl mx-auto text-center py-10 animate-fade-in">
              <div className="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-twiggy-green to-emerald-700 text-white flex items-center justify-center shadow-warm mb-4">
                <Sparkles className="w-7 h-7" />
              </div>
              <h3 className="font-display text-2xl font-bold text-charcoal">
                What are you craving, {user.name.split(' ')[0]}?
              </h3>
              <p className="text-sm text-neutral-500 mt-2">
                Ask naturally — I’ll check safe menus, track your budget, show a cart preview, and wait for your confirmation before ordering.
              </p>
              <div className="grid sm:grid-cols-2 gap-2.5 mt-6">
                {SUGGESTED_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    onClick={() => sendMessage(prompt)}
                    className="text-left px-4 py-3 rounded-xl border border-twiggy-border bg-cream hover:bg-twiggy-greenSoft hover:border-twiggy-green/40 text-sm font-medium text-charcoal transition"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex flex-col gap-2 animate-fade-in ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
            >
              {msg.tool_trace && msg.tool_trace.length > 0 && (
                <div className="max-w-2xl w-full">
                  <button
                    onClick={() =>
                      setExpandedTrace((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }))
                    }
                    className="inline-flex items-center gap-1.5 text-[11px] font-medium text-neutral-500 hover:text-charcoal px-2.5 py-1 rounded-full bg-parchment/80 border border-twiggy-border transition"
                  >
                    <Wrench className="w-3 h-3 text-twiggy-green" />
                    {msg.tool_trace.length} MCP tool call{msg.tool_trace.length > 1 ? 's' : ''}
                    {expandedTrace[msg.id] ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                  </button>
                  {expandedTrace[msg.id] && (
                    <div className="mt-2 space-y-1.5 pl-2 border-l-2 border-twiggy-green/30">
                      {msg.tool_trace.map((t, idx) => (
                        <div
                          key={idx}
                          className="text-xs bg-cream border border-twiggy-border rounded-xl px-3 py-2 flex items-start justify-between gap-2"
                        >
                          <div>
                            <div className="font-semibold text-charcoal flex items-center gap-1.5">
                              {t.status === 'ok' ? (
                                <CheckCircle2 className="w-3.5 h-3.5 text-twiggy-green" />
                              ) : (
                                <AlertCircle className="w-3.5 h-3.5 text-red-600" />
                              )}
                              <span>{TOOL_LABELS[t.tool] || t.tool}</span>
                              <code className="text-[10px] text-neutral-500 font-normal">({t.tool})</code>
                            </div>
                            <div className="text-[11px] text-neutral-600 mt-0.5">{t.summary}</div>
                          </div>
                          {t.duration_ms !== undefined && (
                            <span className="text-[10px] text-neutral-400 shrink-0">{t.duration_ms}ms</span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div
                className={`max-w-2xl px-4 py-3 rounded-2xl text-sm leading-relaxed whitespace-pre-wrap ${
                  msg.role === 'user'
                    ? 'bg-twiggy-green text-white rounded-br-sm'
                    : 'bg-cream border border-twiggy-border text-charcoal rounded-bl-sm'
                }`}
              >
                {msg.content}
              </div>

              {msg.recommended_dishes && msg.recommended_dishes.length > 0 && (
                <div className="grid sm:grid-cols-2 gap-2.5 max-w-2xl w-full mt-1">
                  {msg.recommended_dishes.slice(0, 4).map((d: Dish) => (
                    <div
                      key={d.id}
                      className="bg-white border border-twiggy-border rounded-xl p-3 shadow-card hover:border-twiggy-green/50 transition flex flex-col justify-between gap-2"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            <DietDot vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                            <span className="font-semibold text-xs text-charcoal">{d.name}</span>
                          </div>
                          <span className="font-bold text-xs tabular-nums text-charcoal shrink-0">
                            {formatINR(d.price)}
                          </span>
                        </div>
                        <div className="text-[11px] text-neutral-500 mt-1">
                          {d.restaurant_name} · ★ {d.rating} · {d.eta_minutes}m ETA
                        </div>
                      </div>
                      <div className="flex items-center justify-between">
                        <SpiceIndicator level={d.spice_level} />
                        <button
                          onClick={() => onAddToCart(d.id, 1)}
                          className="text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-twiggy-greenSoft hover:bg-twiggy-green text-twiggy-green hover:text-white transition"
                        >
                          + Add
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {msg.order_preview && (
                <div className="max-w-lg w-full bg-cream border-2 border-twiggy-green/40 rounded-2xl p-4 space-y-3 mt-1">
                  <div className="flex items-center justify-between">
                    <div className="font-semibold text-sm text-charcoal">Order Preview Ready</div>
                    <span className="inline-flex items-center gap-1 text-[11px] text-neutral-600">
                      <Clock className="w-3 h-3" /> {msg.order_preview.eta_minutes}m ETA
                    </span>
                  </div>
                  <div className="text-xs text-neutral-600 space-y-1">
                    {msg.order_preview.items.map((it) => (
                      <div key={it.dish_id} className="flex justify-between">
                        <span>{it.quantity}× {it.dish_name}</span>
                        <span className="tabular-nums font-medium">{formatINR(it.line_total)}</span>
                      </div>
                    ))}
                    <div className="flex justify-between font-bold text-charcoal pt-2 border-t border-twiggy-border">
                      <span>Total</span>
                      <span className="tabular-nums">{formatINR(msg.order_preview.total)}</span>
                    </div>
                  </div>
                  {msg.order_preview.requires_extra_approval && (
                    <label className="flex items-start gap-2 p-2.5 rounded-xl bg-twiggy-orangeSoft border border-orange-200 text-xs text-orange-900 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(hvApprovedMap[msg.order_preview.confirmation_id])}
                        onChange={(e) =>
                          setHvApprovedMap((prev) => ({
                            ...prev,
                            [msg.order_preview!.confirmation_id]: e.target.checked,
                          }))
                        }
                        className="mt-0.5 accent-twiggy-orange"
                      />
                      <span>
                        <AlertTriangle className="w-3.5 h-3.5 inline mr-1 text-twiggy-orange" />
                        I explicitly approve this order exceeding ₹2,000.
                      </span>
                    </label>
                  )}
                  <button
                    disabled={
                      confirmingId === msg.order_preview.confirmation_id ||
                      (msg.order_preview.requires_extra_approval && !hvApprovedMap[msg.order_preview.confirmation_id])
                    }
                    onClick={() => handleConfirmPreview(msg.order_preview!)}
                    className="w-full py-2.5 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-xs transition disabled:opacity-50"
                  >
                    {confirmingId === msg.order_preview.confirmation_id ? 'Placing order...' : 'Confirm Order'}
                  </button>
                </div>
              )}
            </div>
          ))}

          {sending && (
            <div className="space-y-2 animate-fade-in">
              {liveTools.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {liveTools.map((t, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded-full bg-twiggy-greenSoft text-twiggy-green"
                    >
                      <Wrench className="w-3 h-3" /> {TOOL_LABELS[t.tool] || t.tool}
                    </span>
                  ))}
                </div>
              )}
              <div className="max-w-2xl px-4 py-3 rounded-2xl rounded-bl-sm bg-cream border border-twiggy-border text-sm text-charcoal">
                {streamingReply || (
                  <span className="inline-flex items-center gap-2 text-neutral-500">
                    <Sparkles className="w-4 h-4 animate-pulse text-twiggy-green" /> Genie is checking safe menus...
                  </span>
                )}
              </div>
            </div>
          )}

          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}
          <div ref={scrollRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage();
          }}
          className="p-3.5 border-t border-twiggy-border bg-cream/40 flex items-center gap-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask Genie: e.g. spicy vegetarian under ₹300, no peanuts..."
            className="flex-1 px-4 py-2.5 rounded-xl bg-white border border-twiggy-border text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30 focus:border-twiggy-green"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="px-4 py-2.5 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-sm flex items-center gap-1.5 transition disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
            <span className="hidden sm:inline">Send</span>
          </button>
        </form>
      </section>

      {/* Desktop live cart sidebar */}
      <aside className="hidden xl:block w-80 shrink-0">
        <CartPanel
          cart={cart}
          loading={cartLoading}
          onUpdateQty={onUpdateQty}
          onRemove={onRemoveItem}
          onProceed={onGoConfirm}
          compact
        />
      </aside>

      {/* Mobile cart drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 xl:hidden flex justify-end bg-black/40 backdrop-blur-[1px]">
          <div className="w-full max-w-sm bg-cream h-full p-4 flex flex-col">
            <div className="flex justify-end mb-2">
              <button
                onClick={() => setMobileCartOpen(false)}
                className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-white border border-twiggy-border"
              >
                Close
              </button>
            </div>
            <div className="flex-1 min-h-0">
              <CartPanel
                cart={cart}
                loading={cartLoading}
                onUpdateQty={onUpdateQty}
                onRemove={onRemoveItem}
                onProceed={() => {
                  setMobileCartOpen(false);
                  onGoConfirm();
                }}
                compact
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
