import React, { useState } from 'react';
import { ShieldCheck, Sparkles, Utensils, ArrowRight } from 'lucide-react';
import { api } from '../api';
import type { DietType, Profile } from '../types';
import { BrandLogo } from './CuisineBadge';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGENS = ['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut'];

interface AuthViewProps {
  onAuthenticated: (token: string, user: Profile) => void;
}

export function AuthView({ onAuthenticated }: AuthViewProps) {
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [address, setAddress] = useState('Indiranagar, 100 Feet Road');
  const [city, setCity] = useState('Bengaluru');
  const [diet, setDiet] = useState<DietType>('veg');
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === 'login') {
        const res = await api.login(email, password);
        onAuthenticated(res.token, res.user);
      } else {
        const res = await api.signup({
          email,
          password,
          name,
          address,
          city,
          diet,
          allergens,
          budget: Number(budget) || 500,
        });
        onAuthenticated(res.token, res.user);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const handleQuickSession = async () => {
    setError(null);
    setLoading(true);
    try {
      const { token } = await api.evalToken({ diet, allergens, city, budget: Number(budget) || 500 });
      localStorage.setItem('twiggy_genie_token', token);
      const user = await api.getProfile();
      onAuthenticated(token, user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create sandbox session');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-cream flex flex-col lg:flex-row">
      {/* Editorial left panel */}
      <div className="lg:w-1/2 bg-gradient-to-br from-[#143D2B] via-[#1B573C] to-[#1E2421] text-cream p-8 lg:p-14 flex flex-col justify-between relative overflow-hidden">
        <div className="absolute -right-24 -top-24 w-72 h-72 rounded-full bg-twiggy-orange/20 blur-3xl" />
        <div className="absolute -left-20 bottom-10 w-80 h-80 rounded-full bg-emerald-400/15 blur-3xl" />

        <div className="relative z-10">
          <div className="inline-flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-amber-300" />
            </div>
            <span className="font-display text-2xl font-bold tracking-tight">Twiggy Genie</span>
          </div>
          <h1 className="font-display text-4xl lg:text-5xl font-bold leading-tight mt-10">
            Your food. <br />
            Your preferences. <br />
            <span className="text-amber-300">Your AI.</span>
          </h1>
          <p className="text-emerald-100/90 mt-5 max-w-md text-base leading-relaxed">
            Order from 120 restaurants and 3,000 dishes across 6 Indian cities through a safe, MCP-powered AI assistant that enforces your diet, allergens, and budget in backend code.
          </p>
        </div>

        <div className="relative z-10 grid sm:grid-cols-2 gap-4 mt-10">
          <div className="bg-white/10 backdrop-blur rounded-2xl p-4 border border-white/10">
            <ShieldCheck className="w-5 h-5 text-emerald-300 mb-2" />
            <div className="font-semibold text-sm">Hard Safety Guardrails</div>
            <p className="text-xs text-emerald-100/80 mt-1">
              Allergens fail closed. Single-use confirmation IDs and ₹2,000 two-step approval.
            </p>
          </div>
          <div className="bg-white/10 backdrop-blur rounded-2xl p-4 border border-white/10">
            <Utensils className="w-5 h-5 text-amber-300 mb-2" />
            <div className="font-semibold text-sm">MCP Streamable HTTP</div>
            <p className="text-xs text-emerald-100/80 mt-1">
              Genie uses the exact same 8 authenticated MCP tools as Claude Desktop &amp; Cursor.
            </p>
          </div>
        </div>
      </div>

      {/* Form right panel */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md bg-white border border-twiggy-border rounded-3xl shadow-warm p-7 sm:p-8 animate-fade-in">
          <div className="lg:hidden mb-6">
            <BrandLogo />
          </div>

          <div className="flex p-1 bg-parchment rounded-xl mb-6">
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null); }}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                mode === 'login' ? 'bg-white text-charcoal shadow-sm' : 'text-neutral-500'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => { setMode('signup'); setError(null); }}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                mode === 'signup' ? 'bg-white text-charcoal shadow-sm' : 'text-neutral-500'
              }`}
            >
              Create account
            </button>
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs font-medium">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1">Full name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30 focus:border-twiggy-green"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-neutral-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30 focus:border-twiggy-green"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-neutral-700 mb-1">Password</label>
              <input
                type="password"
                required
                minLength={mode === 'signup' ? 6 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'signup' ? 'At least 6 characters' : 'Your password'}
                className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30 focus:border-twiggy-green"
              />
            </div>

            {mode === 'signup' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-neutral-700 mb-1">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full px-3 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-neutral-700 mb-1">Diet</label>
                    <select
                      value={diet}
                      onChange={(e) => setDiet(e.target.value as DietType)}
                      className="w-full px-3 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
                    >
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-veg</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1">Delivery address</label>
                  <input
                    required
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1">Default budget (₹)</label>
                  <input
                    type="number"
                    min={100}
                    max={50000}
                    value={budget}
                    onChange={(e) => setBudget(Number(e.target.value))}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-twiggy-border bg-cream/50 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-green/30"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1.5">Allergens to block</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGENS.map((a) => {
                      const active = allergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                            active
                              ? 'bg-twiggy-orangeSoft border-twiggy-orange text-orange-900'
                              : 'bg-cream border-twiggy-border text-neutral-600 hover:border-neutral-400'
                          }`}
                        >
                          {a.replace('_', ' ')}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 rounded-xl bg-twiggy-green hover:bg-twiggy-greenDark text-white font-semibold text-sm flex items-center justify-center gap-2 transition shadow-sm disabled:opacity-60"
            >
              {loading ? 'Please wait...' : mode === 'login' ? 'Sign in to Twiggy Genie' : 'Create account'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="relative my-5">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-twiggy-border" />
            </div>
            <div className="relative flex justify-center text-[11px] uppercase tracking-wider">
              <span className="bg-white px-2.5 text-neutral-400">or try instantly</span>
            </div>
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={handleQuickSession}
            className="w-full py-2.5 rounded-xl border border-twiggy-border bg-cream hover:bg-parchment text-charcoal font-medium text-xs transition"
          >
            Start isolated session via <code className="text-twiggy-green font-semibold">/api/eval/token</code>
          </button>
        </div>
      </div>
    </div>
  );
}
