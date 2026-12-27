import React, { useEffect, useState } from 'react';
import { Search, Star, Clock, ShieldAlert, MapPin, SlidersHorizontal, ChevronRight } from 'lucide-react';
import { api } from '../api';
import type { MetaInfo, Profile, Restaurant } from '../types';
import { CuisineTile, formatINR } from './CuisineBadge';

interface DiscoveryViewProps {
  user: Profile;
  onSelectRestaurant: (restaurantId: string) => void;
}

export function DiscoveryView({ user, onSelectRestaurant }: DiscoveryViewProps) {
  const [meta, setMeta] = useState<MetaInfo | null>(null);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [safetyNote, setSafetyNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [city, setCity] = useState(user.city);
  const [cuisine, setCuisine] = useState('');
  const [query, setQuery] = useState('');
  const [vegetarian, setVegetarian] = useState(false);
  const [jainFriendly, setJainFriendly] = useState(false);
  const [maxPrice, setMaxPrice] = useState('');
  const [minRating, setMinRating] = useState('');
  const [maxEta, setMaxEta] = useState('');
  const [minSpice, setMinSpice] = useState('');
  const [openOnly, setOpenOnly] = useState(true);
  const [showFilters, setShowFilters] = useState(true);

  useEffect(() => {
    api.meta().then(setMeta).catch(() => {});
  }, []);

  const fetchList = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.searchRestaurants({
        city: city || undefined,
        cuisine: cuisine || undefined,
        query: query || undefined,
        vegetarian: vegetarian || undefined,
        jain_friendly: jainFriendly || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        min_rating: minRating ? Number(minRating) : undefined,
        max_eta: maxEta ? Number(maxEta) : undefined,
        min_spice: minSpice !== '' ? Number(minSpice) : undefined,
        open_only: openOnly,
        limit: 60,
      });
      setRestaurants(res.restaurants);
      setSafetyNote(res.safety_note || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load restaurants');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchList();
  }, [city, cuisine, vegetarian, jainFriendly, openOnly]);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h2 className="font-display text-2xl font-bold text-charcoal">Discover Restaurants</h2>
          <p className="text-sm text-neutral-500 mt-0.5">
            Automatically filtered for your <strong>{user.diet}</strong> diet and allergen profile.
          </p>
        </div>
        <button
          onClick={() => setShowFilters((v) => !v)}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-twiggy-border text-xs font-semibold hover:bg-parchment/60 transition self-start"
        >
          <SlidersHorizontal className="w-3.5 h-3.5" /> {showFilters ? 'Hide filters' : 'Show filters'}
        </button>
      </div>

      {showFilters && (
        <div className="bg-white border border-twiggy-border rounded-2xl p-4 shadow-card space-y-3">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="relative">
              <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-2.5" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && void fetchList()}
                placeholder="Search dish or restaurant"
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
              />
            </div>

            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="px-3 py-2 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            >
              <option value="">All cities</option>
              {(meta?.cities || ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>

            <select
              value={cuisine}
              onChange={(e) => setCuisine(e.target.value)}
              className="px-3 py-2 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            >
              <option value="">All cuisines</option>
              {(meta?.cuisines || []).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>

            <button
              onClick={() => void fetchList()}
              className="py-2 px-4 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white text-sm font-semibold transition"
            >
              Apply Filters
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <input
              type="number"
              min={50}
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              placeholder="Max price (₹)"
              className="px-3 py-1.5 rounded-xl border border-twiggy-border bg-cream/50 text-xs"
            />
            <input
              type="number"
              step={0.1}
              min={0}
              max={5}
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              placeholder="Min rating (e.g. 4.2)"
              className="px-3 py-1.5 rounded-xl border border-twiggy-border bg-cream/50 text-xs"
            />
            <input
              type="number"
              min={10}
              value={maxEta}
              onChange={(e) => setMaxEta(e.target.value)}
              placeholder="Max ETA (mins)"
              className="px-3 py-1.5 rounded-xl border border-twiggy-border bg-cream/50 text-xs"
            />
            <select
              value={minSpice}
              onChange={(e) => setMinSpice(e.target.value)}
              className="px-3 py-1.5 rounded-xl border border-twiggy-border bg-cream/50 text-xs"
            >
              <option value="">Any spice</option>
              <option value="0">Mild+ (0+)</option>
              <option value="2">Medium+ (2+)</option>
              <option value="3">Spicy (3+)</option>
              <option value="4">Very spicy (4+)</option>
            </select>
          </div>

          <div className="flex flex-wrap gap-3 text-xs">
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={vegetarian} onChange={(e) => setVegetarian(e.target.checked)} className="accent-twiggy-green" />
              Vegetarian only
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={jainFriendly} onChange={(e) => setJainFriendly(e.target.checked)} className="accent-twiggy-green" />
              Jain-friendly
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} className="accent-twiggy-green" />
              Open now only
            </label>
          </div>
        </div>
      )}

      {safetyNote && (
        <div className="text-xs px-3.5 py-2.5 rounded-xl bg-twiggy-greenSoft border border-emerald-200 text-emerald-900">
          {safetyNote}
        </div>
      )}

      {error && (
        <div className="text-xs px-3.5 py-2.5 rounded-xl bg-red-50 border border-red-200 text-red-700">{error}</div>
      )}

      {loading ? (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-44 rounded-2xl bg-parchment/70 animate-pulse" />
          ))}
        </div>
      ) : restaurants.length === 0 ? (
        <div className="bg-white border border-twiggy-border rounded-2xl p-10 text-center">
          <p className="font-semibold text-charcoal">No matching restaurants found</p>
          <p className="text-xs text-neutral-500 mt-1">Try relaxing your price, spice, or ETA filters.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {restaurants.map((r) => (
            <button
              key={r.id}
              onClick={() => onSelectRestaurant(r.id)}
              className="text-left bg-white border border-twiggy-border rounded-2xl p-4 shadow-card hover:shadow-warm hover:border-twiggy-green/50 transition group flex flex-col justify-between gap-3"
            >
              <div className="flex items-start gap-3">
                <CuisineTile cuisine={r.cuisine} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold text-sm text-charcoal group-hover:text-twiggy-green transition truncate">
                      {r.name}
                    </h3>
                    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-lg bg-emerald-50 text-emerald-800 text-xs font-bold shrink-0">
                      <Star className="w-3 h-3 fill-emerald-700 text-emerald-700" /> {r.rating}
                    </span>
                  </div>
                  <div className="text-xs text-neutral-500 mt-0.5 flex items-center gap-1.5">
                    <span>{r.cuisine}</span> · <MapPin className="w-3 h-3 inline" /> {r.city}
                  </div>
                  <p className="text-[11px] text-neutral-500 mt-1.5 line-clamp-2">{r.description}</p>
                </div>
              </div>

              {r.untrusted_description_flagged && (
                <div className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-1 rounded-lg bg-twiggy-orangeSoft text-orange-900 border border-orange-200 self-start">
                  <ShieldAlert className="w-3 h-3 text-twiggy-orange" />
                  Untrusted prompt text stripped safely
                </div>
              )}

              <div className="flex items-center justify-between pt-2.5 border-t border-dashed border-twiggy-border text-xs">
                <div className="flex items-center gap-2.5 text-neutral-600">
                  <span className={`font-semibold ${r.is_open ? 'text-twiggy-green' : 'text-red-600'}`}>
                    {r.is_open ? 'Open' : 'Closed'}
                  </span>
                  {r.estimated_eta_minutes && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {r.estimated_eta_minutes}m
                    </span>
                  )}
                  {r.matching_dishes[0] && (
                    <span className="text-neutral-500">
                      from {formatINR(Math.min(...r.matching_dishes.map((d) => d.price)))}
                    </span>
                  )}
                </div>
                <span className="text-twiggy-green font-semibold inline-flex items-center gap-0.5">
                  Menu <ChevronRight className="w-3.5 h-3.5" />
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
