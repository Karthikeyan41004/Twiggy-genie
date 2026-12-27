import React, { useEffect, useState } from 'react';
import { CheckCircle2, Clock, MapPin, XCircle, ChefHat, Bike, PackageCheck, Receipt } from 'lucide-react';
import { api } from '../api';
import type { Order, OrderStatus } from '../types';
import { DietDot, formatINR } from './CuisineBadge';

const STEPS: { status: OrderStatus; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { status: 'PLACED', label: 'Order Placed', icon: Receipt },
  { status: 'ACCEPTED', label: 'Accepted', icon: CheckCircle2 },
  { status: 'PREPARING', label: 'Preparing', icon: ChefHat },
  { status: 'OUT_FOR_DELIVERY', label: 'Out for Delivery', icon: Bike },
  { status: 'DELIVERED', label: 'Delivered', icon: PackageCheck },
];

interface OrderTrackingPageProps {
  orderId: string;
  onGoHistory: () => void;
}

export function OrderTrackingPage({ orderId, onGoHistory }: OrderTrackingPageProps) {
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    let es: EventSource | null = null;
    api
      .getOrder(orderId)
      .then((initial) => {
        setOrder(initial);
        if (initial.status !== 'DELIVERED' && initial.status !== 'CANCELLED') {
          es = new EventSource(api.orderStreamUrl(orderId));
          es.addEventListener('order_status', (evt) => {
            try {
              const updated = JSON.parse((evt as MessageEvent).data) as Order;
              setOrder(updated);
            } catch {
              // ignore malformed event
            }
          });
          es.addEventListener('done', () => {
            es?.close();
          });
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Could not load order'));

    return () => {
      es?.close();
    };
  }, [orderId]);

  const handleCancel = async () => {
    if (!order) return;
    setCancelling(true);
    setError(null);
    try {
      const updated = await api.cancelOrder(order.id, 'Cancelled from Order Tracking');
      setOrder(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel order');
    } finally {
      setCancelling(false);
    }
  };

  if (!order) {
    return (
      <div className="max-w-2xl mx-auto p-6 bg-white border border-twiggy-border rounded-2xl text-sm">
        {error || 'Loading live order status...'}
      </div>
    );
  }

  const currentIdx = STEPS.findIndex((s) => s.status === order.status);
  const isCancelled = order.status === 'CANCELLED';

  return (
    <div className="max-w-2xl mx-auto space-y-5 animate-fade-in">
      <div className="bg-white border border-twiggy-border rounded-3xl shadow-warm p-6 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-xs font-mono text-neutral-400">{order.id}</div>
            <h2 className="font-display text-2xl font-bold text-charcoal mt-0.5">
              {isCancelled ? 'Order Cancelled' : order.status === 'DELIVERED' ? 'Delivered!' : 'Tracking Your Order'}
            </h2>
            <p className="text-xs text-neutral-500 mt-1 flex items-center gap-1.5">
              <span>{order.restaurant_name}</span> · <Clock className="w-3 h-3" /> {order.eta_minutes}m ETA
            </p>
          </div>
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold ${
              isCancelled
                ? 'bg-red-50 text-red-700'
                : order.status === 'DELIVERED'
                ? 'bg-twiggy-greenSoft text-twiggy-green'
                : 'bg-twiggy-orangeSoft text-orange-800'
            }`}
          >
            {order.status.replace(/_/g, ' ')}
          </span>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
        )}

        {!isCancelled ? (
          <div className="space-y-4">
            <div className="grid grid-cols-5 gap-2">
              {STEPS.map((step, idx) => {
                const Icon = step.icon;
                const active = idx <= currentIdx;
                return (
                  <div key={step.status} className="flex flex-col items-center text-center gap-1.5">
                    <div
                      className={`w-10 h-10 rounded-full flex items-center justify-center transition ${
                        active ? 'bg-twiggy-green text-white shadow-sm' : 'bg-parchment text-neutral-400'
                      }`}
                    >
                      <Icon className="w-5 h-5" />
                    </div>
                    <span className={`text-[10px] font-semibold leading-tight ${active ? 'text-charcoal' : 'text-neutral-400'}`}>
                      {step.label}
                    </span>
                  </div>
                );
              })}
            </div>
            <p className="text-[11px] text-center text-neutral-500">
              Live updates streamed automatically via SSE from the Twiggy order simulator.
            </p>
          </div>
        ) : (
          <div className="p-4 rounded-2xl bg-red-50 border border-red-200 text-red-800 text-xs flex items-center gap-2">
            <XCircle className="w-5 h-5 shrink-0" />
            <span>{order.cancel_reason || 'This order was cancelled.'}</span>
          </div>
        )}

        <div className="p-4 rounded-2xl bg-cream border border-twiggy-border space-y-2">
          <div className="flex items-center gap-1.5 text-xs text-neutral-600 pb-2 border-b border-twiggy-border">
            <MapPin className="w-3.5 h-3.5 text-twiggy-green" /> Delivering to: <strong>{order.delivery_address}</strong>
          </div>
          {order.items.map((it) => (
            <div key={it.dish_id} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-1.5">
                <DietDot vegType={it.veg_type} jainFriendly={it.jain_friendly} />
                <span>{it.quantity}× {it.dish_name}</span>
              </div>
              <span className="font-semibold tabular-nums">{formatINR(it.line_total)}</span>
            </div>
          ))}
          <div className="flex justify-between font-bold text-sm pt-2 border-t border-twiggy-border">
            <span>Total Paid</span>
            <span className="tabular-nums">{formatINR(order.total)}</span>
          </div>
        </div>

        <div className="flex gap-3">
          <button
            onClick={onGoHistory}
            className="flex-1 py-2.5 rounded-xl border border-twiggy-border bg-cream hover:bg-parchment text-charcoal font-semibold text-xs transition"
          >
            View All Orders
          </button>
          {order.can_cancel && (
            <button
              disabled={cancelling}
              onClick={handleCancel}
              className="flex-1 py-2.5 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 font-semibold text-xs transition"
            >
              {cancelling ? 'Cancelling...' : 'Cancel Order'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
