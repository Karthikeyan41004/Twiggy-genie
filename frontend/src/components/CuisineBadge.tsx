import React from 'react';
import {
  Flame,
  Leaf,
  Soup,
  UtensilsCrossed,
  CakeSlice,
  Salad,
  Fish,
  Cookie,
  ChefHat,
  Sparkles,
} from 'lucide-react';

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="w-9 h-9 rounded-xl bg-twiggy-green text-white flex items-center justify-center shadow-sm">
        <Sparkles className="w-5 h-5" />
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="font-display font-bold text-lg tracking-tight text-charcoal">
            Twiggy <span className="text-twiggy-green">Genie</span>
          </div>
          <div className="text-[11px] text-neutral-500 -mt-0.5">
            Your food. Your preferences. Your AI.
          </div>
        </div>
      )}
    </div>
  );
}

export function DietDot({ vegType, jainFriendly }: { vegType: string; jainFriendly?: boolean }) {
  const color =
    vegType === 'veg'
      ? 'border-emerald-700 text-emerald-700'
      : vegType === 'egg'
      ? 'border-amber-600 text-amber-600'
      : 'border-red-600 text-red-600';
  const fill =
    vegType === 'veg'
      ? 'bg-emerald-700'
      : vegType === 'egg'
      ? 'bg-amber-600'
      : 'bg-red-600';
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`w-3.5 h-3.5 rounded-[3px] border-[1.5px] flex items-center justify-center ${color}`}
        title={vegType}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${fill}`} />
      </span>
      {jainFriendly && (
        <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
          <Leaf className="w-2.5 h-2.5" /> Jain
        </span>
      )}
    </span>
  );
}

export function SpiceIndicator({ level }: { level: number }) {
  if (level <= 0) {
    return <span className="text-[11px] text-neutral-400 font-medium">No spice</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5" title={`Spice level ${level}/5`}>
      {Array.from({ length: 5 }).map((_, i) => (
        <Flame
          key={i}
          className={`w-3 h-3 ${i < level ? 'text-twiggy-orange fill-twiggy-orange' : 'text-neutral-200'}`}
        />
      ))}
    </span>
  );
}

export function CuisineTile({ cuisine, size = 'md' }: { cuisine: string; size?: 'sm' | 'md' | 'lg' }) {
  const c = cuisine.toLowerCase();
  let bg = 'from-emerald-50 to-amber-50 text-twiggy-green';
  let Icon = UtensilsCrossed;
  if (c.includes('biryani')) {
    bg = 'from-amber-100 to-orange-50 text-amber-800';
    Icon = Soup;
  } else if (c.includes('dessert')) {
    bg = 'from-rose-50 to-amber-50 text-rose-700';
    Icon = CakeSlice;
  } else if (c.includes('healthy')) {
    bg = 'from-emerald-100 to-lime-50 text-emerald-800';
    Icon = Salad;
  } else if (c.includes('seafood')) {
    bg = 'from-sky-100 to-teal-50 text-sky-800';
    Icon = Fish;
  } else if (c.includes('street')) {
    bg = 'from-orange-100 to-yellow-50 text-orange-800';
    Icon = Cookie;
  } else if (c.includes('north') || c.includes('south')) {
    bg = 'from-stone-100 to-amber-50 text-emerald-900';
    Icon = ChefHat;
  }

  const dims =
    size === 'sm' ? 'w-11 h-11 rounded-xl' : size === 'lg' ? 'w-16 h-16 rounded-2xl' : 'w-12 h-12 rounded-xl';
  const iconDims = size === 'sm' ? 'w-5 h-5' : size === 'lg' ? 'w-8 h-8' : 'w-6 h-6';

  return (
    <div className={`${dims} bg-gradient-to-br ${bg} flex items-center justify-center shrink-0 border border-black/5`}>
      <Icon className={iconDims} strokeWidth={1.75} />
    </div>
  );
}

export function formatINR(value: number): string {
  return `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}
