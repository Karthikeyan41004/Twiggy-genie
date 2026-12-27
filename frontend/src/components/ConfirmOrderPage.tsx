import React, { useEffect, useState } from 'react';
import { ShieldCheck, Clock, MapPin, AlertTriangle, CheckCircle2, ArrowLeft } from 'lucide-react';
import { api } from '../api';
import type { Order, OrderPreview } from '../types';
import { DietDot, formatINR } from './CuisineBadge';

interface ConfirmOrderPageProps {
  onBackToCart: () => void;
  onOrderPlaced: (order: Order) => void;
}

export function ConfirmOrderPage({ onBackToCart, onOrderPlaced }: ConfirmOrderPageProps) {
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [placing, setPlacing] = useState(false);
  const [hvApproved, setHvApproved] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(300);
  const [error, setError] = useState<string | null>(null);

  const loadPreview = async () => {
    setLoading(true);
    setError(null);
    try {
      const p = await api.previewOrder();
      setPreview(p);
      setSecondsLeft(p.expires_in_seconds);
      setHvApproved(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to generate order preview');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadPreview();
  }, []);

  useEffect(() => {
    if (!preview) return;
    const t = setInterval(() => {
      setSecondsLeft((s) => Math.max(0, s - 1));
    }, 1000);
    return () => clearInterval(t);
  }, [preview]);

  const handleConfirm = async () => {
    if (!preview) return;
    setPlacing(true);
    setError(null);
    try {
      const order = await api.placeOrder(preview.confirmation_id, hvApproved);
      onOrderPlaced(order);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Order placement failed');
    } finally {
      setPlacing(false);
    }
  };

  if (loading) return <div className="h-72 rounded-2xl bg-parchment/70 animate-pulse" />;

  const mins = Math.floor(secondsLeft / 60);
  const secs = String(secondsLeft % 60).padStart(2, '0');
  const expired = secondsLeft === 0;

  return (
    <div className="max-w-2xl mx-auto space-y-5 animate-fade-in">
      <button onClick={onBackToCart} className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-600 hover:text-charcoal">
        <ArrowLeft className="w-4 h-4" /> Back to cart
      </button>

      <div className="bg-white border border-twiggy-border rounded-3xl shadow-warm p-6 space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-2xl font-bold text-charcoal">Confirm Your Order</h2>
            <p className="text-xs text-neutral-500 mt-1">
              Review every item carefully before clicking Confirm Order.
            </p>
          </div>
          {preview && (
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                expired ? 'bg-red-50 text-red-700' : 'bg-twiggy-greenSoft text-twiggy-green'
              }`}
            >
              {expired ? 'Preview expired' : `Valid ${mins}:${secs}`}
            </span>
          )}
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>
        )}

        {preview && (
          <>
            <div className="p-4 rounded-2xl bg-cream border border-twiggy-border space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-charcoal text-sm">{preview.restaurant_name}</span>
                <span className="inline-flex items-center gap-1 text-neutral-600">
                  <Clock className="w-3.5 h-3.5" /> {preview.eta_minutes} mins ETA
                </span>
              </div>
              <div className="flex items-center gap-1.5 text-neutral-600">
                <MapPin className="w-3.5 h-3.5 text-twiggy-green" />
                {preview.delivery_address}
              </div>
              <div className="flex items-center gap-1.5 text-emerald-800 pt-1">
                <ShieldCheck className="w-3.5 h-3.5" />
                Single-use Confirmation ID: <code className="font-mono text-[11px]">{preview.confirmation_id}</code>
              </div>
            </div>

            <div className="space-y-2.5">
              {preview.items.map((item) => (
                <div key={item.dish_id} className="flex items-center justify-between text-sm pb-2 border-b border-dashed border-twiggy-border">
                  <div className="flex items-center gap-2">
                    <DietDot vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                    <span>{item.quantity}× {item.dish_name}</span>
                  </div>
                  <span className="font-semibold tabular-nums">{formatINR(item.line_total)}</span>
                </div>
              ))}
              <div className="flex justify-between text-xs text-neutral-600 pt-1">
                <span>Subtotal</span>
                <span className="tabular-nums">{formatINR(preview.subtotal)}</span>
              </div>
              <div className="flex justify-between text-xs text-neutral-600">
                <span>Delivery Fee</span>
                <span className="tabular-nums">{preview.delivery_fee === 0 ? 'FREE' : formatINR(preview.delivery_fee)}</span>
              </div>
              <div className="flex justify-between text-lg font-bold text-charcoal pt-2 border-t border-twiggy-border">
                <span>Total Payable</span>
                <span className="tabular-nums">{formatINR(preview.total)}</span>
              </div>
            </div>

            {preview.requires_extra_approval && (
              <label className="flex items-start gap-2.5 p-3.5 rounded-2xl bg-twiggy-orangeSoft border border-orange-300 text-orange-950 text-xs cursor-pointer">
                <input
                  type="checkbox"
                  checked={hvApproved}
                  onChange={(e) => setHvApproved(e.target.checked)}
                  className="mt-0.5 accent-twiggy-orange w-4 h-4"
                />
                <span>
                  <strong className="flex items-center gap-1">
                    <AlertTriangle className="w-4 h-4 text-twiggy-orange" /> High-Value Order Approval Required (&gt; ₹2,000)
                  </strong>
                  <span className="block mt-0.5 text-orange-900/90">
                    {preview.approval_message}
                  </span>
                </span>
              </label>
            )}

            <div className="flex gap-3">
              {expired ? (
                <button
                  onClick={loadPreview}
                  className="flex-1 py-3 rounded-xl bg-twiggy-orange text-white font-semibold text-sm transition"
                >
                  Refresh Preview
                </button>
              ) : (
                <button
                  disabled={placing || (preview.requires_extra_approval && !hvApproved)}
                  onClick={handleConfirm}
                  className="flex-1 py-3 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-sm flex items-center justify-center gap-2 transition shadow-sm disabled:opacity-50"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  {placing ? 'Placing order...' : `Confirm Order · ${formatINR(preview.total)}`}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
