import React from 'react';
import { Minus, Plus, ShoppingBag, Trash2, AlertTriangle, ArrowRight, Clock } from 'lucide-react';
import type { Cart } from '../types';
import { DietDot, formatINR } from './CuisineBadge';

interface CartPanelProps {
  cart: Cart | null;
  loading?: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onRemove: (dishId: string) => void;
  onProceed: () => void;
  compact?: boolean;
}

export function CartPanel({ cart, loading, onUpdateQty, onRemove, onProceed, compact }: CartPanelProps) {
  const isEmpty = !cart || cart.items.length === 0;
  const budgetPct = cart && cart.budget > 0 ? Math.min(100, Math.round((cart.total / cart.budget) * 100)) : 0;

  return (
    <div className={`bg-white border border-twiggy-border rounded-2xl shadow-card flex flex-col ${compact ? 'h-full' : ''}`}>
      <div className="px-4 py-3.5 border-b border-twiggy-border flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-twiggy-greenSoft text-twiggy-green flex items-center justify-center">
            <ShoppingBag className="w-4 h-4" />
          </div>
          <div>
            <h3 className="font-semibold text-sm text-charcoal">Live Cart</h3>
            {cart?.restaurant_name && (
              <p className="text-[11px] text-neutral-500 truncate max-w-[165px]">{cart.restaurant_name}</p>
            )}
          </div>
        </div>
        {cart && cart.item_count > 0 && (
          <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-twiggy-green text-white">
            {cart.item_count}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {isEmpty ? (
          <div className="text-center py-10 px-4">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-parchment flex items-center justify-center text-neutral-400 mb-3">
              <ShoppingBag className="w-6 h-6" />
            </div>
            <p className="text-sm font-medium text-neutral-700">Your cart is empty</p>
            <p className="text-xs text-neutral-500 mt-1">
              Ask Genie to recommend safe dishes or browse restaurants.
            </p>
          </div>
        ) : (
          cart!.items.map((item) => (
            <div
              key={item.dish_id}
              className="flex flex-col gap-2 pb-3 border-b border-dashed border-twiggy-border last:border-0 last:pb-0"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <DietDot vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                    <span className="text-sm font-medium text-charcoal truncate">{item.dish_name}</span>
                  </div>
                  <div className="text-[11px] text-neutral-500 mt-0.5">
                    {formatINR(item.unit_price)} each · {item.eta_minutes}m ETA
                  </div>
                </div>
                <button
                  onClick={() => onRemove(item.dish_id)}
                  className="text-neutral-400 hover:text-red-600 p-1 rounded-md transition"
                  aria-label={`Remove ${item.dish_name}`}
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex items-center justify-between">
                <div className="inline-flex items-center border border-twiggy-border rounded-lg bg-cream">
                  <button
                    disabled={loading}
                    onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                    className="p-1.5 hover:bg-parchment rounded-l-lg transition"
                    aria-label="Decrease quantity"
                  >
                    <Minus className="w-3 h-3" />
                  </button>
                  <span className="px-2.5 text-xs font-semibold tabular-nums">{item.quantity}</span>
                  <button
                    disabled={loading}
                    onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                    className="p-1.5 hover:bg-parchment rounded-r-lg transition"
                    aria-label="Increase quantity"
                  >
                    <Plus className="w-3 h-3" />
                  </button>
                </div>
                <span className="text-sm font-semibold tabular-nums text-charcoal">
                  {formatINR(item.line_total)}
                </span>
              </div>
            </div>
          ))
        )}
      </div>

      {!isEmpty && cart && (
        <div className="p-4 border-t border-twiggy-border bg-cream/60 rounded-b-2xl space-y-3">
          {cart.requires_extra_approval && (
            <div className="flex items-start gap-2 p-2.5 rounded-xl bg-twiggy-orangeSoft border border-orange-200 text-orange-900 text-xs">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-twiggy-orange" />
              <span>Total exceeds ₹2,000. Two-step approval required before placing order.</span>
            </div>
          )}

          <div>
            <div className="flex justify-between text-[11px] text-neutral-500 mb-1">
              <span>Default budget ({formatINR(cart.budget)})</span>
              <span className={cart.within_budget ? 'text-twiggy-green font-medium' : 'text-twiggy-orange font-medium'}>
                {cart.within_budget ? 'Within budget' : 'Over budget'}
              </span>
            </div>
            <div className="h-1.5 bg-parchment rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${
                  cart.within_budget ? 'bg-twiggy-green' : 'bg-twiggy-orange'
                }`}
                style={{ width: `${budgetPct}%` }}
              />
            </div>
          </div>

          <div className="space-y-1 text-xs text-neutral-600">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span className="tabular-nums">{formatINR(cart.subtotal)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery fee</span>
              <span className="tabular-nums">{cart.delivery_fee === 0 ? 'FREE' : formatINR(cart.delivery_fee)}</span>
            </div>
            {cart.estimated_eta_minutes && (
              <div className="flex justify-between items-center">
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" /> Estimated delivery
                </span>
                <span>{cart.estimated_eta_minutes} mins</span>
              </div>
            )}
            <div className="flex justify-between text-sm font-bold text-charcoal pt-2 border-t border-twiggy-border">
              <span>Total</span>
              <span className="tabular-nums">{formatINR(cart.total)}</span>
            </div>
          </div>

          <button
            onClick={onProceed}
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-sm flex items-center justify-center gap-2 transition shadow-sm"
          >
            Review &amp; Confirm <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      )}
    </div>
  );
}
