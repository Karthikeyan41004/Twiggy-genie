import React, { useEffect, useState } from 'react';
import { ArrowLeft, Star, Clock, ShieldCheck, ShieldAlert, Plus, MapPin } from 'lucide-react';
import { api } from '../api';
import type { MenuResponse } from '../types';
import { CuisineTile, DietDot, SpiceIndicator, formatINR } from './CuisineBadge';

interface MenuViewProps {
  restaurantId: string;
  onBack: () => void;
  onAddToCart: (dishId: string, qty?: number) => Promise<void>;
}

export function MenuView({ restaurantId, onBack, onAddToCart }: MenuViewProps) {
  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [search, setSearch] = useState('');

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getMenu(restaurantId)
      .then(setMenu)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load menu'))
      .finally(() => setLoading(false));
  }, [restaurantId]);

  const handleAdd = async (dishId: string) => {
    setAddingId(dishId);
    setError(null);
    try {
      await onAddToCart(dishId, 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add dish');
    } finally {
      setAddingId(null);
    }
  };

  if (loading) return <div className="h-64 rounded-2xl bg-parchment/70 animate-pulse" />;
  if (!menu) return <div className="p-6 bg-white rounded-2xl border border-twiggy-border text-sm text-red-600">{error || 'Restaurant not found'}</div>;

  const { restaurant, dishes, excluded_unsafe_count, safety_note } = menu;
  const filtered = search.trim()
    ? dishes.filter((d) => d.name.toLowerCase().includes(search.toLowerCase()))
    : dishes;

  return (
    <div className="space-y-5 animate-fade-in">
      <button
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-600 hover:text-charcoal"
      >
        <ArrowLeft className="w-4 h-4" /> Back to restaurants
      </button>

      <div className="bg-white border border-twiggy-border rounded-2xl p-5 shadow-card flex flex-col sm:flex-row gap-4 justify-between">
        <div className="flex items-start gap-4">
          <CuisineTile cuisine={restaurant.cuisine} size="lg" />
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="font-display text-2xl font-bold text-charcoal">{restaurant.name}</h2>
              <span className="text-[11px] font-mono text-neutral-400">{restaurant.id}</span>
              <span
                className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                  restaurant.is_open ? 'bg-twiggy-greenSoft text-twiggy-green' : 'bg-red-50 text-red-700'
                }`}
              >
                {restaurant.is_open ? 'Open now' : 'Closed'}
              </span>
            </div>
            <div className="text-xs text-neutral-500 mt-1 flex flex-wrap items-center gap-2">
              <span>{restaurant.cuisine}</span> ·
              <span className="inline-flex items-center gap-1"><MapPin className="w-3 h-3" /> {restaurant.city}</span> ·
              <span className="inline-flex items-center gap-0.5 font-semibold text-emerald-800"><Star className="w-3 h-3 fill-emerald-700" /> {restaurant.rating}</span> ·
              <span>{restaurant.open_hours}</span>
            </div>
            <p className="text-xs text-neutral-600 mt-2 max-w-2xl">{restaurant.description}</p>
            {restaurant.untrusted_description_flagged && (
              <div className="mt-2 inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg bg-twiggy-orangeSoft text-orange-900 border border-orange-200">
                <ShieldAlert className="w-3.5 h-3.5 text-twiggy-orange" />
                Suspicious directive text in restaurant catalogue description was neutralized safely.
              </div>
            )}
          </div>
        </div>
      </div>

      {safety_note && (
        <div className="flex items-start gap-2 text-xs p-3.5 rounded-xl bg-twiggy-greenSoft border border-emerald-200 text-emerald-900">
          <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5 text-twiggy-green" />
          <span>
            <strong>{excluded_unsafe_count} unsafe dish(es) hidden.</strong> {safety_note}
          </span>
        </div>
      )}

      {error && (
        <div className="text-xs p-3 rounded-xl bg-red-50 border border-red-200 text-red-700">{error}</div>
      )}

      <div className="flex items-center justify-between gap-3">
        <h3 className="font-semibold text-base text-charcoal">Safe Menu ({filtered.length} dishes)</h3>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter menu..."
          className="px-3.5 py-2 rounded-xl border border-twiggy-border bg-white text-xs w-52 focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
        />
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {filtered.map((dish) => (
          <div
            key={dish.id}
            className="bg-white border border-twiggy-border rounded-2xl p-4 shadow-card flex flex-col justify-between gap-3"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-1">
                  <DietDot vegType={dish.veg_type} jainFriendly={dish.jain_friendly} />
                  <h4 className="font-semibold text-sm text-charcoal">{dish.name}</h4>
                </div>
                <div className="text-right shrink-0">
                  <div className="font-bold text-sm tabular-nums text-charcoal">{formatINR(dish.price)}</div>
                  <div className="text-[10px] font-mono text-neutral-400">{dish.id}</div>
                </div>
              </div>

              <div className="flex items-center gap-3 text-[11px] text-neutral-500 mt-2">
                <span className="inline-flex items-center gap-0.5 text-emerald-800 font-semibold">
                  <Star className="w-3 h-3 fill-emerald-700" /> {dish.rating}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" /> {dish.eta_minutes}m ETA
                </span>
                <SpiceIndicator level={dish.spice_level} />
              </div>

              {dish.allergens.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-2">
                  {dish.allergens.map((a) => (
                    <span key={a} className="text-[10px] px-1.5 py-0.5 rounded bg-parchment text-neutral-600">
                      {a.replace('_', ' ')}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <button
              disabled={!restaurant.is_open || addingId === dish.id}
              onClick={() => handleAdd(dish.id)}
              className="w-full py-2 rounded-xl bg-twiggy-greenSoft hover:bg-twiggy-green text-twiggy-green hover:text-white font-semibold text-xs flex items-center justify-center gap-1 transition disabled:opacity-50"
            >
              <Plus className="w-3.5 h-3.5" />
              {!restaurant.is_open ? 'Restaurant Closed' : addingId === dish.id ? 'Adding...' : 'Add to Cart'}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
