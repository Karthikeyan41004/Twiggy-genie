import React, { useState } from 'react';
import { ShieldCheck, Save, CheckCircle2 } from 'lucide-react';
import { api } from '../api';
import type { DietType, Profile } from '../types';

const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune'];
const ALLERGENS = ['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut'];

interface ProfilePageProps {
  user: Profile;
  onUpdated: (user: Profile) => void;
}

export function ProfilePage({ user, onUpdated }: ProfilePageProps) {
  const [name, setName] = useState(user.name);
  const [address, setAddress] = useState(user.address);
  const [city, setCity] = useState(user.city);
  const [diet, setDiet] = useState<DietType>(user.diet);
  const [allergens, setAllergens] = useState<string[]>(user.allergens);
  const [budget, setBudget] = useState(user.budget);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const updated = await api.updateProfile({
        name,
        address,
        city,
        diet,
        allergens,
        budget: Number(budget),
      });
      onUpdated(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save profile');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-5 animate-fade-in">
      <div>
        <h2 className="font-display text-2xl font-bold text-charcoal">Profile &amp; Dietary Safety</h2>
        <p className="text-sm text-neutral-500 mt-0.5">
          Every change immediately updates backend guardrails and invalidates stale order previews.
        </p>
      </div>

      <form onSubmit={handleSave} className="bg-white border border-twiggy-border rounded-3xl shadow-warm p-6 space-y-5">
        <div className="flex items-center gap-2 p-3 rounded-xl bg-twiggy-greenSoft border border-emerald-200 text-xs text-emerald-900">
          <ShieldCheck className="w-4 h-4 text-twiggy-green shrink-0" />
          <span>Signed in as <strong>{user.email}</strong> · Account ID: <code>{user.id}</code></span>
        </div>

        {error && <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">{error}</div>}
        {saved && (
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" /> Preferences saved and guardrails updated!
          </div>
        )}

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-neutral-700 mb-1">Display name</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-neutral-700 mb-1">City</label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            >
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-neutral-700 mb-1">Delivery address</label>
          <input
            required
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
          />
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-neutral-700 mb-1">Dietary preference</label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as DietType)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain (strict veg + jain_friendly)</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-neutral-700 mb-1">Default budget (₹)</label>
            <input
              type="number"
              min={100}
              max={50000}
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
              className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-neutral-700 mb-2">Blocked allergens (enforced server-side)</label>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => {
              const active = allergens.includes(a);
              return (
                <button
                  key={a}
                  type="button"
                  onClick={() => toggleAllergen(a)}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
                    active
                      ? 'bg-twiggy-orangeSoft border-twiggy-orange text-orange-950'
                      : 'bg-cream border-twiggy-border text-neutral-600 hover:border-neutral-400'
                  }`}
                >
                  {active ? '✕ ' : ''}{a.replace('_', ' ')}
                </button>
              );
            })}
          </div>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="px-5 py-2.5 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-sm inline-flex items-center gap-2 transition"
        >
          <Save className="w-4 h-4" /> {saving ? 'Saving...' : 'Save Preferences'}
        </button>
      </form>
    </div>
  );
}
