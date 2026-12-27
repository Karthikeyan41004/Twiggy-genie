import React, { useEffect, useState } from 'react';
import { Clock, ChevronRight, Receipt } from 'lucide-react';
import { api } from '../api';
import type { Order } from '../types';
import { formatINR } from './CuisineBadge';

interface OrderHistoryPageProps {
  onTrackOrder: (orderId: string) => void;
}

export function OrderHistoryPage({ onTrackOrder }: OrderHistoryPageProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listOrders()
      .then(setOrders)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="h-48 rounded-2xl bg-parchment/70 animate-pulse" />;

  return (
    <div className="max-w-3xl mx-auto space-y-4 animate-fade-in">
      <div>
        <h2 className="font-display text-2xl font-bold text-charcoal">Order History</h2>
        <p className="text-sm text-neutral-500 mt-0.5">All past and active orders isolated to your account.</p>
      </div>

      {orders.length === 0 ? (
        <div className="bg-white border border-twiggy-border rounded-2xl p-10 text-center">
          <Receipt className="w-8 h-8 mx-auto text-neutral-300 mb-2" />
          <p className="font-semibold text-charcoal text-sm">No orders yet</p>
          <p className="text-xs text-neutral-500 mt-1">Place your first order with Genie or from a restaurant menu.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {orders.map((order) => (
            <button
              key={order.id}
              onClick={() => onTrackOrder(order.id)}
              className="w-full text-left bg-white border border-twiggy-border rounded-2xl p-4 shadow-card hover:border-twiggy-green/50 transition flex items-center justify-between gap-4"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-semibold text-sm text-charcoal">{order.restaurant_name}</span>
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                      order.status === 'CANCELLED'
                        ? 'bg-red-50 text-red-700'
                        : order.status === 'DELIVERED'
                        ? 'bg-twiggy-greenSoft text-twiggy-green'
                        : 'bg-twiggy-orangeSoft text-orange-800'
                    }`}
                  >
                    {order.status.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="text-xs text-neutral-500 mt-1 truncate">
                  {order.items.map((i) => `${i.quantity}× ${i.dish_name}`).join(', ')}
                </div>
                <div className="text-[11px] text-neutral-400 mt-1 inline-flex items-center gap-1.5">
                  <Clock className="w-3 h-3" /> {new Date(order.created_at).toLocaleString()} · {order.id}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="font-bold text-sm tabular-nums text-charcoal">{formatINR(order.total)}</span>
                <ChevronRight className="w-4 h-4 text-neutral-400" />
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
