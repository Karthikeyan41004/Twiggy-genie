import React, { useEffect, useState } from 'react';
import {
  Sparkles,
  Store,
  ShoppingBag,
  History,
  UserCircle,
  LogOut,
  AlertCircle,
} from 'lucide-react';
import { api, getStoredToken, setStoredToken } from './api';
import type { Cart, Order, PageKey, Profile } from './types';
import { AuthView } from './components/AuthView';
import { BrandLogo } from './components/CuisineBadge';
import { GenieDashboard } from './components/GenieDashboard';
import { DiscoveryView } from './components/DiscoveryView';
import { MenuView } from './components/MenuView';
import { CartPanel } from './components/CartPanel';
import { ConfirmOrderPage } from './components/ConfirmOrderPage';
import { OrderTrackingPage } from './components/OrderTrackingPage';
import { OrderHistoryPage } from './components/OrderHistoryPage';
import { ProfilePage } from './components/ProfilePage';

export function App() {
  const [user, setUser] = useState<Profile | null>(null);
  const [booting, setBooting] = useState(true);
  const [page, setPage] = useState<PageKey>('genie');
  const [selectedRestaurantId, setSelectedRestaurantId] = useState<string>('R001');
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const showToast = (text: string, type: 'ok' | 'err' = 'ok') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3500);
  };

  const refreshCart = async () => {
    try {
      const c = await api.getCart();
      setCart(c);
    } catch {
      // ignore if signed out
    }
  };

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .getProfile()
      .then(async (p) => {
        setUser(p);
        await refreshCart();
      })
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setBooting(false));
  }, []);

  const handleAuthenticated = async (token: string, profile: Profile) => {
    setStoredToken(token);
    setUser(profile);
    setPage('genie');
    await refreshCart();
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setCart(null);
    setPage('genie');
  };

  const handleAddToCart = async (dishId: string, qty = 1) => {
    setCartLoading(true);
    try {
      const updated = await api.addToCart(dishId, qty, false);
      setCart(updated);
      showToast('Added to cart');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to add item';
      if (msg.toLowerCase().includes('another restaurant')) {
        const confirmReplace = window.confirm(
          'Your cart has items from another restaurant. Replace your cart with this item?'
        );
        if (confirmReplace) {
          const updated = await api.addToCart(dishId, qty, true);
          setCart(updated);
          showToast('Cart replaced with new item');
          return;
        }
      }
      showToast(msg, 'err');
    } finally {
      setCartLoading(false);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    setCartLoading(true);
    try {
      const updated = qty <= 0 ? await api.removeCartItem(dishId) : await api.updateCartItem(dishId, qty);
      setCart(updated);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to update cart', 'err');
    } finally {
      setCartLoading(false);
    }
  };

  const handleRemoveItem = async (dishId: string) => {
    setCartLoading(true);
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to remove item', 'err');
    } finally {
      setCartLoading(false);
    }
  };

  const handleOrderPlaced = (order: Order) => {
    setActiveOrderId(order.id);
    setPage('tracking');
    void refreshCart();
    showToast(`Order ${order.id} placed!`);
  };

  if (booting) {
    return (
      <div className="min-h-screen bg-cream flex items-center justify-center">
        <BrandLogo />
      </div>
    );
  }

  if (!user) {
    return <AuthView onAuthenticated={handleAuthenticated} />;
  }

  const navItems: { key: PageKey; label: string; icon: React.ComponentType<{ className?: string }>; badge?: number }[] = [
    { key: 'genie', label: 'Genie AI', icon: Sparkles },
    { key: 'discover', label: 'Restaurants', icon: Store },
    { key: 'cart', label: 'Cart', icon: ShoppingBag, badge: cart?.item_count || undefined },
    { key: 'history', label: 'Orders', icon: History },
    { key: 'profile', label: 'Profile', icon: UserCircle },
  ];

  return (
    <div className="min-h-screen bg-cream text-charcoal flex flex-col">
      {/* Top header */}
      <header className="sticky top-0 z-40 h-16 bg-cream/90 backdrop-blur border-b border-twiggy-border px-4 sm:px-6 flex items-center justify-between gap-4">
        <button onClick={() => setPage('genie')} className="text-left">
          <BrandLogo />
        </button>

        <nav className="hidden md:flex items-center gap-1 bg-white border border-twiggy-border rounded-full p-1 shadow-card">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              page === item.key ||
              (item.key === 'discover' && page === 'menu') ||
              (item.key === 'cart' && page === 'confirm') ||
              (item.key === 'history' && page === 'tracking');
            return (
              <button
                key={item.key}
                onClick={() => setPage(item.key)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-semibold flex items-center gap-1.5 transition ${
                  active ? 'bg-twiggy-green text-white shadow-sm' : 'text-neutral-600 hover:text-charcoal hover:bg-parchment/60'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{item.label}</span>
                {item.badge !== undefined && item.badge > 0 && (
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded-full ${
                      active ? 'bg-white text-twiggy-green' : 'bg-twiggy-orange text-white'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <span className="hidden lg:inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-white border border-twiggy-border text-neutral-600">
            <span className="w-2 h-2 rounded-full bg-twiggy-green" />
            {user.city} · <span className="capitalize font-medium">{user.diet}</span>
          </span>
          <button
            onClick={handleLogout}
            className="p-2 rounded-xl border border-twiggy-border bg-white hover:bg-parchment text-neutral-600 hover:text-charcoal transition"
            title="Sign out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main view */}
      <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 sm:px-6 py-4 pb-20 md:pb-6">
        {page === 'genie' && (
          <GenieDashboard
            user={user}
            cart={cart}
            cartLoading={cartLoading}
            onAddToCart={handleAddToCart}
            onUpdateQty={handleUpdateQty}
            onRemoveItem={handleRemoveItem}
            onRefreshCart={refreshCart}
            onGoConfirm={() => setPage('confirm')}
            onOrderPlaced={handleOrderPlaced}
          />
        )}

        {page === 'discover' && (
          <DiscoveryView
            user={user}
            onSelectRestaurant={(rid) => {
              setSelectedRestaurantId(rid);
              setPage('menu');
            }}
          />
        )}

        {page === 'menu' && (
          <MenuView
            restaurantId={selectedRestaurantId}
            onBack={() => setPage('discover')}
            onAddToCart={handleAddToCart}
          />
        )}

        {page === 'cart' && (
          <div className="max-w-lg mx-auto animate-fade-in">
            <h2 className="font-display text-2xl font-bold text-charcoal mb-4">Your Shopping Cart</h2>
            <CartPanel
              cart={cart}
              loading={cartLoading}
              onUpdateQty={handleUpdateQty}
              onRemove={handleRemoveItem}
              onProceed={() => setPage('confirm')}
            />
          </div>
        )}

        {page === 'confirm' && (
          <ConfirmOrderPage
            onBackToCart={() => setPage('cart')}
            onOrderPlaced={handleOrderPlaced}
          />
        )}

        {page === 'tracking' && activeOrderId && (
          <OrderTrackingPage orderId={activeOrderId} onGoHistory={() => setPage('history')} />
        )}

        {page === 'history' && (
          <OrderHistoryPage
            onTrackOrder={(oid) => {
              setActiveOrderId(oid);
              setPage('tracking');
            }}
          />
        )}

        {page === 'profile' && (
          <ProfilePage
            user={user}
            onUpdated={(updated) => {
              setUser(updated);
              void refreshCart();
            }}
          />
        )}
      </main>

      {/* Mobile bottom navigation */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-white border-t border-twiggy-border px-2 py-1.5 flex items-center justify-around">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = page === item.key;
          return (
            <button
              key={item.key}
              onClick={() => setPage(item.key)}
              className={`flex flex-col items-center gap-0.5 px-3 py-1 rounded-xl text-[10px] font-semibold relative ${
                active ? 'text-twiggy-green' : 'text-neutral-500'
              }`}
            >
              <Icon className="w-5 h-5" />
              {item.label}
              {item.badge !== undefined && item.badge > 0 && (
                <span className="absolute top-0 right-1 w-4 h-4 rounded-full bg-twiggy-orange text-white text-[9px] flex items-center justify-center">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Toast notifications */}
      {toast && (
        <div
          className={`fixed bottom-20 md:bottom-6 right-6 z-50 px-4 py-2.5 rounded-xl shadow-warm text-xs font-semibold flex items-center gap-2 animate-fade-in ${
            toast.type === 'err' ? 'bg-red-700 text-white' : 'bg-charcoal text-cream'
          }`}
        >
          {toast.type === 'err' && <AlertCircle className="w-4 h-4" />}
          {toast.text}
        </div>
      )}
    </div>
  );
}

export default App;
