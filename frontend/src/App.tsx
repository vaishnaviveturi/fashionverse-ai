import React, { Suspense, lazy, useState } from "react";
import { Leaf, ShieldCheck, Sparkles, User, Heart, ShoppingBag, Link2, Menu, X, Download, Home, Wand2, Box, Sun, Moon, ChevronDown, PanelLeftClose, PanelLeftOpen, Search, Shirt, Package, Settings2, CreditCard, Bell, HelpCircle, LogOut, Camera, Footprints, Gem } from "lucide-react";
import { useTheme } from "./contexts/ThemeContext";
import { AnimatePresence, motion } from "framer-motion";
import { AvatarConfig, NavSection, Product, SustainabilityReport, UserSummary } from "./types";
import { apiFetch, formatINR, getToken, setToken } from "./lib/api";
import { ProductCard } from "./components/product/ProductCard";
import { AuthModal } from "./components/AuthModal";
import { StylistView } from "./features/StylistView";
import { CreatorView } from "./features/CreatorView";
import { URLImportView } from "./features/URLImportView";
import { SustainabilityModal } from "./features/SustainabilityModal";
import { AdminView } from "./features/AdminView";
import { ProfileView } from "./features/ProfileView";
import { HelpSupportView, PaymentsView, SettingsView } from "./features/AccountSections";
import { SellerView } from "./features/SellerView";
import { CompareDrawer } from "./features/CompareDrawer";
import { ErrorBoundary } from "./components/ui/ErrorBoundary";
import { ProductDetailModal } from "./components/product/ProductDetailModal";

const StudioView = lazy(() =>
  import("./features/StudioView").then((m) => ({ default: m.StudioView }))
);

interface CartEntry {
  cart_item_id: string;
  quantity: number;
  selected_size: string;
  unit_price_inr: number;
  line_total_inr: number;
  product: Product;
}

interface SavedAddress {
  id: string;
  label: string;
  recipient_name: string;
  address_line: string;
  city: string;
  state: string;
  pincode: string;
  country: string;
  phone: string;
  is_default: boolean;
}

interface RazorpayCheckoutOptions {
  key: string;
  amount: number;
  currency: string;
  name: string;
  description: string;
  order_id: string;
  prefill: { name: string; contact: string };
  handler: (response: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) => void;
  modal: { ondismiss: () => void };
  theme: { color: string };
}

declare global {
  interface Window {
    Razorpay?: new (options: RazorpayCheckoutOptions) => { open: () => void };
  }
}

const NAV_GROUPS: { id: string; label: string; icon: typeof Home; items: NavSection[] }[] = [
  { id: "experiences", label: "AI Studio & Style", icon: Sparkles, items: ["home", "studio", "stylist", "creator", "fashion-twin", "try-on", "url-import"] },
  { id: "discover", label: "Explore Fashion", icon: Search, items: ["categories", "women", "men", "kids", "clothing", "footwear", "accessories", "sustainability"] },
  { id: "account", label: "Account & Orders", icon: User, items: ["wishlist", "bag", "orders", "payments", "notifications", "seller", "profile", "settings", "help"] },
  { id: "management", label: "Management", icon: Settings2, items: ["admin"] },
];

const NAV_LABELS: Record<NavSection, string> = {
  home: "Home",
  studio: "AI Fashion Studio",
  stylist: "AI Styling Assistant",
  creator: "Create Your Outfit",
  "fashion-twin": "3D Fashion Twin",
  "try-on": "Virtual Try-On",
  categories: "Explore Fashion",
  women: "Women",
  men: "Men",
  kids: "Kids",
  clothing: "Clothing",
  footwear: "Footwear",
  accessories: "Accessories",
  sustainability: "Sustainable Fashion",
  "url-import": "Paste URL",
  new: "New Arrivals",
  trending: "Trending",
  wishlist: "Wishlist",
  bag: "Shopping Cart",
  orders: "Orders",
  payments: "Payments",
  notifications: "Notifications",
  profile: "My Profile",
  settings: "Settings",
  help: "Help & Support",
  seller: "Seller Portal",
  admin: "Admin Console",
};

const NAV_ICONS: Record<NavSection, typeof Home> = {
  home: Home,
  studio: Sparkles,
  stylist: Sparkles,
  creator: Wand2,
  "fashion-twin": Box,
  "try-on": Camera,
  categories: Search,
  women: Shirt,
  men: Shirt,
  kids: Shirt,
  clothing: Shirt,
  footwear: Footprints,
  accessories: Gem,
  sustainability: Leaf,
  "url-import": Link2,
  new: Sparkles,
  trending: Sparkles,
  wishlist: Heart,
  bag: ShoppingBag,
  orders: Package,
  payments: CreditCard,
  notifications: Bell,
  profile: User,
  settings: Settings2,
  help: HelpCircle,
  seller: Package,
  admin: ShieldCheck,
};

export default function App() {
  const { theme, toggleTheme } = useTheme();
  const [section, setSection] = useState<NavSection>("home");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [navCollapsed, setNavCollapsed] = useState(() => localStorage.getItem("fv_nav_collapsed") === "1");
  const [recentlyViewed, setRecentlyViewed] = useState<Product[]>([]);
  const [couponInput, setCouponInput] = useState("");
  const [appliedCoupon, setAppliedCoupon] = useState<{ code: string; discount_inr: number } | null>(null);
  const [couponError, setCouponError] = useState<string | null>(null);
  const [openNavGroups, setOpenNavGroups] = useState<string[]>(["discover", "experiences"]);
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<{ slug: string; name: string }[]>([]);
  const [brands, setBrands] = useState<{ name: string }[]>([]);
  const [selectedCat, setSelectedCat] = useState("all");
  const [selectedBrand, setSelectedBrand] = useState("all");
  const [selectedOccasion, setSelectedOccasion] = useState("all");
  const [selectedMaterial, setSelectedMaterial] = useState("all");
  const [selectedSize, setSelectedSize] = useState("all");
  const [certOnly, setCertOnly] = useState(false);
  const [includeUnisex, setIncludeUnisex] = useState(false);
  const [kidsGroup, setKidsGroup] = useState<"kids" | "kids_boys" | "kids_girls">("kids");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("featured");
  const [user, setUser] = useState<UserSummary | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [wishlist, setWishlist] = useState<Product[]>([]);
  const [compareList, setCompareList] = useState<Product[]>([]);
  const [detailProduct, setDetailProduct] = useState<Product | null>(null);
  const [studioProduct, setStudioProduct] = useState<Product | null>(null);
  const [bag, setBag] = useState<{ items: CartEntry[]; subtotal_inr: number }>({ items: [], subtotal_inr: 0 });
  const [addresses, setAddresses] = useState<SavedAddress[]>([]);
  const [selectedAddressId, setSelectedAddressId] = useState("");
  const [newAddress, setNewAddress] = useState({
    label: "Home", recipient_name: "", address_line: "", city: "", state: "", pincode: "", country: "India", phone: "",
  });
  const [savingAddress, setSavingAddress] = useState(false);
  const [editingAddressId, setEditingAddressId] = useState<string | null>(null);
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [installPrompt, setInstallPrompt] = useState<{ prompt: () => Promise<void> } | null>(null);
  const [auditReport, setAuditReport] = useState<SustainabilityReport | null>(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [checkoutDone, setCheckoutDone] = useState<string | null>(null);
  const [avatarConfig, setAvatarConfig] = useState<AvatarConfig>({
    height_cm: 170,
    shoulder_scale: 1,
    waist_scale: 1,
    hip_scale: 1,
    skin_tone_hex: "#D8B192",
    hair_colour_hex: "#2A2420",
    outfit_top_hex: "#EFEAE0",
    outfit_bottom_hex: "#2C2C2A",
    outfit_layer_hex: "#6B705C",
    runway_walk: true,
  });

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3200);
  };

  const loadCatalog = async () => {
    const params = new URLSearchParams();
    if (section === "women") {
      params.set("gender", "women");
      params.set("include_unisex", String(includeUnisex));
    }
    if (section === "men") {
      params.set("gender", "men");
      params.set("include_unisex", String(includeUnisex));
    }
    if (section === "kids") params.set("gender", kidsGroup);
    if (section === "new") params.set("new_arrival", "true");
    if (section === "trending") params.set("trending", "true");
    if (section === "clothing") params.set("category", "dresses,tops,bottoms,outerwear,ethnic,sports");
    else if (section === "footwear") params.set("category", "footwear");
    else if (section === "accessories") params.set("category", "accessories");
    else if (selectedCat !== "all") params.set("category", selectedCat);
    if (selectedBrand !== "all") params.set("brand", selectedBrand);
    if (selectedOccasion !== "all") params.set("occasion", selectedOccasion);
    if (selectedMaterial !== "all") params.set("material", selectedMaterial);
    if (selectedSize !== "all") params.set("size", selectedSize);
    if (certOnly || section === "sustainability") params.set("has_cert", "true");
    if (search.trim()) params.set("q", search.trim());
    params.set("sort", sort);
    const res = await apiFetch<{ items: Product[] }>(`/catalog/products?${params.toString()}`);
    setProducts(res.items);
  };

  const loadUserCollections = async () => {
    if (!getToken()) return;
    try {
      const [me, wl, ct, addressData, rvData] = await Promise.all([
        apiFetch<UserSummary>("/auth/me"),
        apiFetch<{ items: Product[] }>("/wishlist"),
        apiFetch<{ items: CartEntry[]; subtotal_inr: number }>("/cart"),
        apiFetch<{ items: SavedAddress[] }>("/addresses"),
        apiFetch<{ items: Product[] }>("/recently-viewed").catch(() => ({ items: [] })),
      ]);
      setUser(me);
      setWishlist(wl.items);
      setBag(ct);
      setAddresses(addressData.items);
      setRecentlyViewed(rvData.items);
      setSelectedAddressId((previous) => previous || addressData.items.find((address) => address.is_default)?.id || addressData.items[0]?.id || "");
    } catch {
      setToken(null);
      setUser(null);
    }
  };

  React.useEffect(() => {
    void apiFetch<{ slug: string; name: string }[]>("/catalog/categories").then(setCategories).catch(() => {});
    void apiFetch<{ name: string }[]>("/catalog/brands").then(setBrands).catch(() => {});
    void loadUserCollections();
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as unknown as { prompt: () => Promise<void> });
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => window.removeEventListener("beforeinstallprompt", onBeforeInstall);
  }, []);

  React.useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
    void loadCatalog().catch(() => {});
  }, [section, selectedCat, selectedBrand, selectedOccasion, selectedMaterial, selectedSize, certOnly, includeUnisex, kidsGroup, sort]);

  const handleAddToBag = async (product: Product, chosenSize?: string) => {
    if (!user) {
      setAuthOpen(true);
      notify("Sign in to add items to your shopping bag.");
      return;
    }
    try {
      await apiFetch("/cart", {
        method: "POST",
        body: JSON.stringify({
          product_id: product.id,
          selected_size: chosenSize || product.sizes[0] || "M",
          quantity: 1,
        }),
      });
      const ct = await apiFetch<{ items: CartEntry[]; subtotal_inr: number }>("/cart");
      setBag(ct);
      notify(`Added "${product.title}" to bag.`);
    } catch (err) {
      notify((err as Error).message);
    }
  };

  const handleToggleWishlist = async (product: Product) => {
    if (!user) {
      setAuthOpen(true);
      return;
    }
    const res = await apiFetch<{ saved: boolean }>(`/wishlist/${product.id}`, { method: "POST" });
    const wl = await apiFetch<{ items: Product[] }>("/wishlist");
    setWishlist(wl.items);
    notify(res.saved ? "Saved to wishlist." : "Removed from wishlist.");
  };

  const handleAudit = async (product: Product) => {
    setAuditLoading(true);
    setAuditReport(null);
    try {
      const r = await apiFetch<SustainabilityReport>(`/sustainability/audit/${product.id}`);
      setAuditReport(r);
    } finally {
      setAuditLoading(false);
    }
  };

  const handleTryOn3D = (product: Product) => {
    setStudioProduct(product);
    setAvatarConfig((prev) => ({
      ...prev,
      outfit_top_hex: product.category === "tops" ? product.swatch_hex : prev.outfit_top_hex,
      outfit_layer_hex:
        product.category === "outerwear" || product.category === "dresses" || product.category === "ethnic" || product.category === "tops"
          ? product.swatch_hex
          : prev.outfit_layer_hex,
      outfit_bottom_hex: product.category === "bottoms" ? product.swatch_hex : prev.outfit_bottom_hex,
      runway_walk: true,
    }));
    setSection("studio");
    notify(`Loaded "${product.title}" inside Photorealistic Model Studio.`);
  };

  const handleToggleCompare = (product: Product) => {
    setCompareList((prev) => {
      if (prev.some((p) => p.id === product.id)) return prev.filter((p) => p.id !== product.id);
      if (prev.length >= 4) {
        notify("You can compare up to 4 products at a time.");
        return prev;
      }
      return [...prev, product];
    });
  };

  const handleCheckout = async () => {
    if (!selectedAddressId) {
      setCheckoutError("Save and select a shipping address before checkout.");
      return;
    }
    setCheckoutLoading(true);
    setCheckoutError(null);
    setCheckoutDone(null);
    try {
      const res = await apiFetch<{
        order_id: string;
        total_inr: number;
        payment_status: string;
        tracking_code: string;
      }>("/orders/cod-checkout", {
        method: "POST",
        body: JSON.stringify({
          address_id: selectedAddressId,
          coupon_code: appliedCoupon?.code ?? null,
          idempotency_key: crypto.randomUUID().replace(/-/g, ""),
        }),
      });
      setCheckoutDone(
        `COD order ${res.order_id} confirmed! Payable on delivery: ${formatINR(res.total_inr)} · Payment Status: ${res.payment_status} · Tracking: ${res.tracking_code}.`
      );
      setBag({ items: [], subtotal_inr: 0 });
      setAppliedCoupon(null);
      setCouponInput("");
      notify(`Order ${res.order_id} placed (Cash on Delivery).`);
    } catch (error) {
      setCheckoutError(error instanceof Error ? error.message : "COD checkout failed.");
    } finally {
      setCheckoutLoading(false);
    }
  };

  const handleSaveAddress = async () => {
    setSavingAddress(true);
    setCheckoutError(null);
    try {
      let targetId = editingAddressId;
      if (editingAddressId) {
        await apiFetch(`/addresses/${editingAddressId}`, {
          method: "PUT",
          body: JSON.stringify({ ...newAddress, is_default: false }),
        });
      } else {
        const created = await apiFetch<{ address_id: string }>("/addresses", {
          method: "POST",
          body: JSON.stringify({ ...newAddress, is_default: addresses.length === 0 }),
        });
        targetId = created.address_id;
      }
      const result = await apiFetch<{ items: SavedAddress[] }>("/addresses");
      setAddresses(result.items);
      if (targetId) setSelectedAddressId(targetId);
      setEditingAddressId(null);
      setNewAddress({ label: "Home", recipient_name: "", address_line: "", city: "", state: "", pincode: "", country: "India", phone: "" });
      notify(editingAddressId ? "Shipping address updated." : "Shipping address saved.");
    } catch (error) {
      setCheckoutError(error instanceof Error ? error.message : "Address could not be saved.");
    } finally {
      setSavingAddress(false);
    }
  };

  const handleDeleteAddress = async (id: string) => {
    try {
      await apiFetch(`/addresses/${id}`, { method: "DELETE" });
      const result = await apiFetch<{ items: SavedAddress[] }>("/addresses");
      setAddresses(result.items);
      setSelectedAddressId(result.items.find((a) => a.is_default)?.id || result.items[0]?.id || "");
      if (editingAddressId === id) setEditingAddressId(null);
      notify("Address deleted.");
    } catch (error) {
      setCheckoutError(error instanceof Error ? error.message : "Could not delete address.");
    }
  };

  const openProductDetail = (product: Product) => {
    setDetailProduct(product);
    if (getToken()) {
      void apiFetch(`/recently-viewed/${product.id}`, { method: "POST" }).catch(() => {});
    }
    setRecentlyViewed((prev) => [product, ...prev.filter((p) => p.id !== product.id)].slice(0, 4));
  };

  const handleUpdateQty = async (cartItemId: string, qty: number) => {
    if (qty < 1) {
      await apiFetch(`/cart/${cartItemId}`, { method: "DELETE" });
    } else {
      await apiFetch(`/cart/${cartItemId}`, { method: "PATCH", body: JSON.stringify({ quantity: qty }) });
    }
    const ct = await apiFetch<{ items: CartEntry[]; subtotal_inr: number }>("/cart");
    setBag(ct);
  };

  const handleApplyCoupon = async () => {
    setCouponError(null);
    if (!couponInput.trim()) return;
    try {
      const res = await apiFetch<{ code: string; discount_inr: number }>("/coupons/validate", {
        method: "POST",
        body: JSON.stringify({ code: couponInput.trim(), subtotal_inr: bag.subtotal_inr }),
      });
      setAppliedCoupon({ code: res.code, discount_inr: res.discount_inr });
      notify(`Coupon ${res.code} applied (−${formatINR(res.discount_inr)}).`);
    } catch (err) {
      setAppliedCoupon(null);
      setCouponError((err as Error).message);
    }
  };

  const isCatalogView = ["home", "women", "men", "kids", "clothing", "footwear", "accessories", "new", "trending", "categories", "sustainability"].includes(section);
  const [profileTab, setProfileTab] = useState<"prefs" | "orders" | "notifications" | "privacy">("prefs");
  const signOutUser = () => {
    setToken(null);
    setUser(null);
    setWishlist([]);
    setBag({ items: [], subtotal_inr: 0 });
    setRecentlyViewed([]);
    setSection("home");
    notify("Signed out.");
  };
  const savedIds = new Set(wishlist.map((w) => w.id));
  const canManage = user?.role === "admin" || user?.role === "super_admin";
  const visibleNavGroups = NAV_GROUPS.filter((group) => group.id !== "management" || canManage);
  const toggleNavGroup = (id: string) => {
    setOpenNavGroups((previous) =>
      previous.includes(id) ? previous.filter((item) => item !== id) : [...previous, id]
    );
  };

  return (
    <div className="min-h-screen flex flex-col bg-cream text-charcoal relative overflow-x-clip">
      {/* Ambient Fashion-Tech Bubbles (subtle Cream/Olive/Sand glow) */}
      <div aria-hidden="true" className="fixed inset-0 pointer-events-none overflow-hidden -z-10">
        <div className="fv-bubble absolute -top-24 -right-24 w-80 h-80 bg-olive/15" />
        <div className="fv-bubble-slow absolute top-1/3 -left-28 w-72 h-72 bg-sand/20" />
      </div>
      {/* Top Bar */}
      <header className="sticky top-0 z-40 fv-glass border-b border-stone">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              aria-label={navCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={navCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setNavCollapsed((value) => {
                const next = !value;
                localStorage.setItem("fv_nav_collapsed", next ? "1" : "0");
                return next;
              })}
              className="hidden lg:inline-flex p-2 border border-stone bg-surface hover:border-olive transition-colors"
            >
              {navCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
            </button>
            <button onClick={() => setSection("home")} className="text-left">
              <span className="font-display text-2xl tracking-[0.06em] block leading-none">
                FASHIONVERSE <span className="text-olive">AI</span>
              </span>
              <span className="text-[9px] uppercase tracking-[0.22em] text-charcoal/55 hidden sm:block">
                Shop · Create · Visualize · Understand
              </span>
            </button>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <button
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
              className="p-2 border border-stone bg-surface hover:border-olive transition-colors"
            >
              {theme === "dark" ? <Sun className="w-4 h-4 text-sand" /> : <Moon className="w-4 h-4 text-charcoal" />}
            </button>
            <button onClick={() => setSection("wishlist")} aria-label="Wishlist" className="relative p-2 hover:bg-ivory">
              <Heart className="w-4 h-4" />
              {wishlist.length > 0 && (
                <span className="absolute top-1 right-1 w-3.5 h-3.5 rounded-full bg-olive text-cream text-[9px] flex items-center justify-center">
                  {wishlist.length}
                </span>
              )}
            </button>
            <button onClick={() => setSection("bag")} aria-label="Shopping Bag" className="relative p-2 hover:bg-ivory">
              <ShoppingBag className="w-4 h-4" />
              {bag.items.length > 0 && (
                <span className="absolute top-1 right-1 w-3.5 h-3.5 rounded-full bg-charcoal text-cream text-[9px] flex items-center justify-center">
                  {bag.items.length}
                </span>
              )}
            </button>
            {installPrompt && (
              <button
                onClick={() => {
                  void installPrompt.prompt();
                  setInstallPrompt(null);
                }}
                className="hidden sm:inline-flex items-center gap-1 text-[10px] uppercase tracking-[0.14em] px-2.5 py-1.5 border border-olive text-olive-dark hover:bg-olive-soft"
              >
                <Download className="w-3.5 h-3.5" /> Install App
              </button>
            )}
            {canManage && (
              <button onClick={() => setSection("admin")} className="hidden md:inline-flex items-center gap-1 text-[10px] uppercase tracking-[0.14em] px-2.5 py-1.5 border border-stone hover:border-charcoal">
                <ShieldCheck className="w-3.5 h-3.5 text-olive" /> Admin
              </button>
            )}
            {user ? (
              <button onClick={() => setSection("profile")} className="inline-flex items-center gap-1.5 text-[11px] uppercase tracking-[0.12em] px-3 py-1.5 bg-charcoal text-cream">
                <User className="w-3.5 h-3.5" /> {user.full_name.split(" ")[0]}
              </button>
            ) : (
              <button onClick={() => setAuthOpen(true)} className="btn-primary !py-2 !px-3.5">
                Sign In
              </button>
            )}
            <button onClick={() => setMobileMenu(!mobileMenu)} aria-label="Toggle navigation menu" className="lg:hidden p-2">
              {mobileMenu ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer Menu */}
        {mobileMenu && (
          <div className="lg:hidden border-t border-stone bg-cream px-4 py-4 space-y-2 shadow-md max-h-[75vh] overflow-y-auto">
            {visibleNavGroups.map((group) => {
              const GroupIcon = group.icon;
              const open = openNavGroups.includes(group.id);
              return (
                <div key={group.id} className="border border-stone bg-surface/80">
                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() => toggleNavGroup(group.id)}
                    className="w-full flex items-center justify-between gap-3 px-3 py-2.5 text-[10px] uppercase tracking-[0.16em] text-charcoal"
                  >
                    <span className="flex items-center gap-2"><GroupIcon className="w-4 h-4 text-olive" />{group.label}</span>
                    <ChevronDown className={`w-3.5 h-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
                  </button>
                  {open && (
                    <div className="grid grid-cols-2 gap-2 px-2 pb-2">
                      {group.items.map((id) => {
                        const ItemIcon = NAV_ICONS[id];
                        return (
                          <button
                            key={id}
                            type="button"
                            aria-current={section === id ? "page" : undefined}
                            onClick={() => { setSection(id); setMobileMenu(false); }}
                            className={`text-left flex items-center gap-2 px-3 py-2 text-[10px] uppercase tracking-[0.1em] border transition-colors ${
                              section === id ? "bg-charcoal text-cream border-charcoal" : "bg-cream border-stone text-charcoal hover:border-olive"
                            }`}
                          >
                            <ItemIcon className="w-3.5 h-3.5 shrink-0" />{NAV_LABELS[id]}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
            {installPrompt && (
              <button
                onClick={() => {
                  void installPrompt.prompt();
                  setInstallPrompt(null);
                  setMobileMenu(false);
                }}
                className="btn-primary w-full !py-2 mt-2"
              >
                <Download className="w-3.5 h-3.5" /> Install App
              </button>
            )}
          </div>
        )}

      </header>

      <div className="flex-1 w-full max-w-[1600px] mx-auto flex min-w-0">
        <aside
          aria-label="Main navigation"
          className={`hidden lg:flex flex-col shrink-0 sticky top-16 self-start h-[calc(100vh-4rem)] border-r border-stone fv-glass transition-[width] duration-200 ${navCollapsed ? "w-[4.75rem]" : "w-64"}`}
        >
          <div className={`flex items-center border-b border-stone/80 p-3 ${navCollapsed ? "justify-center" : "justify-between"}`}>
            {!navCollapsed && <span className="text-[10px] uppercase tracking-[0.18em] text-charcoal/55">Workspace</span>}
            <button
              type="button"
              aria-label={navCollapsed ? "Expand navigation" : "Collapse navigation"}
              aria-expanded={!navCollapsed}
              title={navCollapsed ? "Expand navigation" : "Collapse navigation"}
              onClick={() => setNavCollapsed((value) => {
                const next = !value;
                localStorage.setItem("fv_nav_collapsed", next ? "1" : "0");
                return next;
              })}
              className="p-2 border border-stone bg-surface hover:border-olive transition-colors"
            >
              {navCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
            </button>
          </div>
          <nav className="flex-1 overflow-y-auto p-2 space-y-2">
            {visibleNavGroups.map((group) => {
              const GroupIcon = group.icon;
              const open = openNavGroups.includes(group.id);
              const activeGroup = group.items.includes(section);
              return (
                <div key={group.id}>
                  <button
                    type="button"
                    aria-expanded={open}
                    aria-label={navCollapsed ? group.label : undefined}
                    title={navCollapsed ? group.label : undefined}
                    onClick={() => toggleNavGroup(group.id)}
                    className={`w-full flex items-center gap-2 px-2.5 py-2 text-[10px] uppercase tracking-[0.14em] transition-colors ${
                      activeGroup ? "text-olive-dark" : "text-charcoal/60 hover:text-charcoal"
                    } ${navCollapsed ? "justify-center" : "justify-between"}`}
                  >
                    <span className="flex items-center gap-2"><GroupIcon className="w-4 h-4 shrink-0" />{!navCollapsed && group.label}</span>
                    {!navCollapsed && <ChevronDown className={`w-3 h-3 transition-transform ${open ? "rotate-180" : ""}`} />}
                  </button>
                  {open && (
                    <div className={`space-y-1 ${navCollapsed ? "mt-1" : "pl-2"}`}>
                      {group.items.map((id) => {
                        const ItemIcon = NAV_ICONS[id];
                        const active = section === id;
                        return (
                          <button
                            key={id}
                            type="button"
                            aria-current={active ? "page" : undefined}
                            title={navCollapsed ? NAV_LABELS[id] : undefined}
                            onClick={() => setSection(id)}
                            className={`w-full flex items-center gap-2.5 px-2.5 py-2 text-left text-[10px] uppercase tracking-[0.1em] border transition-colors ${
                              active ? "bg-charcoal text-cream border-charcoal shadow-sm" : "border-transparent text-charcoal/70 hover:bg-surface hover:border-stone"
                            } ${navCollapsed ? "justify-center" : ""}`}
                          >
                            <ItemIcon className="w-4 h-4 shrink-0" />{!navCollapsed && <span className="truncate">{NAV_LABELS[id]}</span>}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
          {!navCollapsed && (
            <div className="border-t border-stone p-3 space-y-2">
              {user ? (
                <>
                  <p className="truncate text-[10px] uppercase tracking-[0.1em] text-charcoal/55">Signed in · {user.role.replace("_", " ")}</p>
                  <button
                    type="button"
                    onClick={signOutUser}
                    className="btn-secondary w-full !py-2"
                  >
                    <LogOut className="w-3.5 h-3.5" /> Logout
                  </button>
                </>
              ) : (
                <button type="button" onClick={() => setAuthOpen(true)} className="btn-secondary w-full !py-2">Sign in to save</button>
              )}
            </div>
          )}
        </aside>

      <main className="flex-1 min-w-0 max-w-7xl w-full px-4 sm:px-6 py-8 md:py-10">
        <AnimatePresence mode="wait">
          <motion.div
            key={section}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            {section === "home" && (
              <div className="mb-12 grid lg:grid-cols-12 gap-6 items-center border-b border-stone pb-12">
                <div className="lg:col-span-7 space-y-5">
                  <p className="text-[11px] uppercase tracking-[0.24em] text-olive-dark">
                    Intelligent Editorial Ecosystem
                  </p>
                  <h1 className="font-display text-5xl md:text-7xl leading-[1.02] tracking-tight">
                    Shop. Create. Visualize. <br />
                    <span className="italic text-olive-dark">Choose Sustainably.</span>
                  </h1>
                  <p className="text-sm md:text-base text-charcoal/70 max-w-xl leading-relaxed">
                    Discover curated apparel, generate original AI outfit concepts matched to real options, preview looks on a 360° interactive 3D runway, and audit sustainability claims with cited Corrective RAG.
                  </p>
                  <div className="flex flex-wrap gap-3 pt-2">
                    <button onClick={() => setSection("stylist")} className="btn-primary">
                      <Sparkles className="w-4 h-4" /> Ask AI Stylist
                    </button>
                    <button onClick={() => setSection("creator")} className="btn-secondary">
                      Create an Outfit
                    </button>
                    <button onClick={() => setSection("url-import")} className="btn-secondary">
                      <Link2 className="w-4 h-4" /> Paste Product URL
                    </button>
                  </div>
                </div>
                <div className="lg:col-span-5 grid grid-cols-2 gap-3">
                  <div className="bg-olive text-cream p-6 flex flex-col justify-between aspect-[4/5]">
                    <Leaf className="w-6 h-6" />
                    <div>
                      <p className="font-display text-2xl leading-tight">RAG Audited</p>
                      <p className="text-[11px] text-cream/80 mt-1">Verified, Estimated & Unknown clearly separated.</p>
                    </div>
                  </div>
                  <div className="bg-ivory border border-stone p-6 flex flex-col justify-between aspect-[4/5]">
                    <span className="text-[10px] uppercase tracking-[0.18em] text-olive-dark">Three.js</span>
                    <div>
                      <p className="font-display text-2xl leading-tight">AI Model Studio</p>
                      <p className="text-[11px] text-charcoal/65 mt-1">Photorealistic adult human models in your outfit.</p>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {section === "home" && user && (
              <div className="mb-8 fv-layer-panel p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark">Welcome back</p>
                  <p className="font-display text-2xl">{user.full_name}</p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  <button type="button" onClick={() => setSection("wishlist")} className="px-3 py-1.5 border border-stone bg-surface hover:border-olive">
                    Wishlist: <strong>{wishlist.length}</strong>
                  </button>
                  <button type="button" onClick={() => setSection("bag")} className="px-3 py-1.5 border border-stone bg-surface hover:border-olive">
                    Cart: <strong>{bag.items.length}</strong>
                  </button>
                  <button type="button" onClick={() => { setProfileTab("orders"); setSection("orders"); }} className="px-3 py-1.5 border border-stone bg-surface hover:border-olive">
                    Orders & Tracking
                  </button>
                  <button type="button" onClick={() => setSection("creator")} className="btn-primary !py-1.5 !px-3">
                    Create Outfit
                  </button>
                </div>
              </div>
            )}

            {isCatalogView && (
              <section className="space-y-6">
                <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone pb-4">
                  <div>
                    <p className="text-[11px] uppercase tracking-[0.18em] text-olive-dark">
                      {section === "sustainability" ? "Sustainability-First Edit" : "Curated Sample Catalog"}
                    </p>
                    <h2 className="font-display text-4xl capitalize">
                      {section === "home" ? "Featured Collection" : section.replace("-", " ")}
                    </h2>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <input
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && void loadCatalog()}
                      placeholder="Search fabric, brand, style…"
                      className="input-editorial !w-52 !py-2"
                    />
                    <select value={selectedCat} onChange={(e) => setSelectedCat(e.target.value)} className="input-editorial !w-44 !py-2">
                      <option value="all">All Categories</option>
                      {categories.map((c) => (
                        <option key={c.slug} value={c.slug}>{c.name}</option>
                      ))}
                    </select>
                    <select value={sort} onChange={(e) => setSort(e.target.value)} className="input-editorial !w-40 !py-2">
                      <option value="featured">Featured</option>
                      <option value="price_asc">Price: Low–High</option>
                      <option value="price_desc">Price: High–Low</option>
                      <option value="rating">Highest Rated</option>
                    </select>
                    <button onClick={() => void loadCatalog()} className="btn-secondary !py-2">Filter</button>
                  </div>
                </div>
                {/* Strict Audience & Multi-Facet Filter Bar */}
                <div className="flex flex-wrap gap-2 items-center bg-surface border border-stone p-3 text-xs">
                  {section === "kids" && (
                    <div className="flex gap-1 mr-2">
                      {([["kids", "All Kids"], ["kids_boys", "Boys"], ["kids_girls", "Girls"]] as const).map(([val, lbl]) => (
                        <button
                          key={val}
                          onClick={() => setKidsGroup(val)}
                          className={`px-2.5 py-1 border text-[10px] uppercase tracking-[0.1em] ${kidsGroup === val ? "bg-charcoal text-cream border-charcoal" : "border-stone"}`}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                  )}
                  <select value={selectedBrand} onChange={(e) => setSelectedBrand(e.target.value)} className="input-editorial !w-auto !py-1.5 !text-xs">
                    <option value="all">All Brands</option>
                    {brands.map((b) => <option key={b.name} value={b.name}>{b.name}</option>)}
                  </select>
                  <select value={selectedOccasion} onChange={(e) => setSelectedOccasion(e.target.value)} className="input-editorial !w-auto !py-1.5 !text-xs">
                    <option value="all">All Occasions</option>
                    {["college", "office", "casual", "weddings", "receptions", "festivals", "parties", "vacations", "sports", "formal"].map((o) => (
                      <option key={o} value={o}>{o}</option>
                    ))}
                  </select>
                  <select value={selectedMaterial} onChange={(e) => setSelectedMaterial(e.target.value)} className="input-editorial !w-auto !py-1.5 !text-xs">
                    <option value="all">All Materials</option>
                    {["Linen", "Organic Cotton", "Hemp", "Lyocell", "Polyester", "Recycled"].map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                  <select value={selectedSize} onChange={(e) => setSelectedSize(e.target.value)} className="input-editorial !w-auto !py-1.5 !text-xs">
                    <option value="all">All Sizes</option>
                    {["XS", "S", "M", "L", "XL", "XXL", "4-5Y", "6-7Y", "8-9Y", "10-12Y"].map((sz) => (
                      <option key={sz} value={sz}>{sz}</option>
                    ))}
                  </select>
                  <label className="inline-flex items-center gap-1.5 px-2 text-[11px] text-charcoal/75">
                    <input type="checkbox" checked={certOnly} onChange={(e) => setCertOnly(e.target.checked)} className="accent-olive" />
                    Certified Ref. Only
                  </label>
                  {(section === "women" || section === "men") && (
                    <label className="inline-flex items-center gap-1.5 px-2 text-[11px] text-charcoal/75">
                      <input type="checkbox" checked={includeUnisex} onChange={(e) => setIncludeUnisex(e.target.checked)} className="accent-olive" />
                      Include Unisex
                    </label>
                  )}
                </div>
                <p className="text-[11px] text-charcoal/55">
                  Honesty notice: Items tagged <strong>Sample Seed</strong> use curated representative Pexels fashion photography for demo purposes — not live merchant SKU inventory.
                </p>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
                  {products.map((p) => (
                    <ProductCard
                      key={p.id}
                      product={p}
                      isSaved={savedIds.has(p.id)}
                      isCompared={compareList.some((c) => c.id === p.id)}
                      onAddToBag={(prod) => void handleAddToBag(prod)}
                      onToggleWishlist={(prod) => void handleToggleWishlist(prod)}
                      onAudit={(prod) => void handleAudit(prod)}
                      onTryOn3D={handleTryOn3D}
                      onCompare={handleToggleCompare}
                      onOpenDetail={openProductDetail}
                    />
                  ))}
                </div>
              </section>
            )}

            {section === "home" && recentlyViewed.length > 0 && (
              <section className="mt-12 pt-8 border-t border-stone space-y-4">
                <h3 className="font-display text-3xl">Recently Viewed</h3>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
                  {recentlyViewed.map((p) => (
                    <ProductCard
                      key={`rv-${p.id}`}
                      product={p}
                      isSaved={savedIds.has(p.id)}
                      onAddToBag={(prod) => void handleAddToBag(prod)}
                      onToggleWishlist={(prod) => void handleToggleWishlist(prod)}
                      onAudit={(prod) => void handleAudit(prod)}
                      onTryOn3D={handleTryOn3D}
                      onOpenDetail={openProductDetail}
                    />
                  ))}
                </div>
              </section>
            )}

            {section === "stylist" && (
              <StylistView onAddToBag={(p) => void handleAddToBag(p)} onAudit={(p) => void handleAudit(p)} />
            )}

            {section === "creator" && (
              <CreatorView onAddToBag={(p) => void handleAddToBag(p)} onAudit={(p) => void handleAudit(p)} />
            )}

            {section === "url-import" && (
              user ? (
                <URLImportView
                  onProductImported={() => {
                    setSection("new");
                    void loadCatalog();
                    notify("Catalog refreshed with validated product.");
                  }}
                />
              ) : (
                <section className="editorial-card p-8 max-w-xl space-y-3">
                  <h2 className="font-display text-3xl">Import a product URL</h2>
                  <p className="text-sm text-charcoal/65">Sign in to securely extract product details and keep your import history private.</p>
                  <button onClick={() => setAuthOpen(true)} className="btn-primary">Sign in to continue</button>
                </section>
              )
            )}

            {(section === "studio" || section === "fashion-twin" || section === "try-on") && (
              <ErrorBoundary fallbackTitle="AI Fashion Studio could not initialize">
                <Suspense
                  fallback={
                    <div className="editorial-card p-16 text-center text-sm text-charcoal/65">
                      Loading AI Fashion Studio…
                    </div>
                  }
                >
                  <StudioView
                    config={avatarConfig}
                    selectedProduct={studioProduct}
                    initialFocus={
                      section === "fashion-twin"
                        ? "twin"
                        : section === "try-on"
                          ? "try-on"
                          : "model"
                    }
                    onAddToBag={(prod) => void handleAddToBag(prod)}
                    onChange={setAvatarConfig}
                    onSave={
                      user
                        ? () => {
                            void apiFetch("/virtual-studio/avatar", {
                              method: "PUT",
                              body: JSON.stringify(avatarConfig),
                            }).then(() => notify("Model preferences saved."));
                          }
                        : undefined
                    }
                  />
                </Suspense>
              </ErrorBoundary>
            )}

            {section === "wishlist" && (
              <section className="space-y-6">
                <h2 className="font-display text-4xl border-b border-stone pb-4">Wishlist ({wishlist.length})</h2>
                {wishlist.length === 0 ? (
                  <p className="text-sm text-charcoal/60">No saved items yet. Tap the heart icon on any item to save it here.</p>
                ) : (
                  <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
                    {wishlist.map((p) => (
                      <ProductCard
                        key={p.id}
                        product={p}
                        isSaved
                        onAddToBag={(prod) => void handleAddToBag(prod)}
                        onToggleWishlist={(prod) => void handleToggleWishlist(prod)}
                        onAudit={(prod) => void handleAudit(prod)}
                        onTryOn3D={handleTryOn3D}
                      />
                    ))}
                  </div>
                )}
              </section>
            )}

            {section === "bag" && (
              <section className="space-y-6 max-w-3xl">
                <h2 className="font-display text-4xl border-b border-stone pb-4">Shopping Bag</h2>
                {checkoutDone && (
                  <div className="p-4 bg-olive-soft border border-olive text-sm text-olive-dark">{checkoutDone}</div>
                )}
                {checkoutError && (
                  <div role="alert" className="p-4 border border-red-300 bg-red-50 text-sm text-red-800">{checkoutError}</div>
                )}
                {bag.items.length === 0 ? (
                  <p className="text-sm text-charcoal/60">Your bag is empty.</p>
                ) : (
                  <div className="space-y-4">
                    {bag.items.map((item) => (
                      <div key={item.cart_item_id} className="fv-layer-panel p-4 flex flex-wrap justify-between items-center gap-4">
                        <div className="min-w-0 flex-1">
                          <p className="font-display text-xl">{item.product.title}</p>
                          <p className="text-xs text-charcoal/65">
                            Size {item.selected_size} · {formatINR(item.unit_price_inr)} each
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5 text-xs">
                          <button type="button" aria-label="Decrease quantity" onClick={() => void handleUpdateQty(item.cart_item_id, item.quantity - 1)} className="px-2 py-1 border border-stone bg-surface hover:border-olive">−</button>
                          <span className="w-6 text-center">{item.quantity}</span>
                          <button type="button" aria-label="Increase quantity" onClick={() => void handleUpdateQty(item.cart_item_id, item.quantity + 1)} className="px-2 py-1 border border-stone bg-surface hover:border-olive">+</button>
                          <button type="button" onClick={() => void handleUpdateQty(item.cart_item_id, 0)} className="ml-2 text-[10px] uppercase underline text-red-700">Remove</button>
                        </div>
                        <span className="font-semibold text-sm">{formatINR(item.line_total_inr)}</span>
                      </div>
                    ))}
                    <div className="fv-layer-panel p-4 space-y-2">
                      <div className="flex gap-2">
                        <input value={couponInput} onChange={(e) => setCouponInput(e.target.value)} placeholder="Promo coupon code" className="input-editorial !py-2 !text-xs" />
                        <button type="button" onClick={() => void handleApplyCoupon()} className="btn-secondary !py-2 !px-4">Apply</button>
                      </div>
                      {couponError && <p className="text-xs text-red-700">{couponError}</p>}
                      {appliedCoupon && <p className="text-xs text-olive-dark">Applied <strong>{appliedCoupon.code}</strong> (−{formatINR(appliedCoupon.discount_inr)}).</p>}
                    </div>
                    <div className="editorial-card p-5 space-y-4">
                      <div>
                        <p className="font-display text-2xl">Shipping address</p>
                        {addresses.length > 0 && (
                          <label className="block mt-3 text-sm text-charcoal/75">
                            Saved address
                            <select
                              value={selectedAddressId}
                              onChange={(event) => setSelectedAddressId(event.target.value)}
                              className="mt-1 w-full rounded border border-stone bg-cream px-3 py-2"
                            >
                              {addresses.map((address) => (
                                <option key={address.id} value={address.id}>
                                  {address.label}: {address.recipient_name}, {address.city}, {address.pincode}
                                </option>
                              ))}
                            </select>
                          </label>
                        )}
                      </div>
                      <div className="grid sm:grid-cols-2 gap-3">
                        {([
                          ["label", "Label"], ["recipient_name", "Recipient name"], ["address_line", "Street address"],
                          ["city", "City"], ["state", "State"], ["pincode", "PIN code"], ["phone", "Phone"],
                        ] as const).map(([field, label]) => (
                          <label key={field} className="text-xs text-charcoal/70">
                            {label}
                            <input
                              value={newAddress[field]}
                              onChange={(event) => setNewAddress((current) => ({ ...current, [field]: event.target.value }))}
                              className="mt-1 w-full rounded border border-stone bg-white px-3 py-2 text-sm text-charcoal"
                              autoComplete={field === "recipient_name" ? "name" : field === "address_line" ? "street-address" : field === "city" ? "address-level2" : field === "state" ? "address-level1" : field === "pincode" ? "postal-code" : field === "phone" ? "tel" : "off"}
                            />
                          </label>
                        ))}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button onClick={() => void handleSaveAddress()} disabled={savingAddress} className="btn-secondary">
                          {savingAddress ? "Saving…" : editingAddressId ? "Update address" : "Save shipping address"}
                        </button>
                        {selectedAddressId && (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                const cur = addresses.find((a) => a.id === selectedAddressId);
                                if (!cur) return;
                                setEditingAddressId(cur.id);
                                setNewAddress({
                                  label: cur.label,
                                  recipient_name: cur.recipient_name,
                                  address_line: cur.address_line,
                                  city: cur.city,
                                  state: cur.state,
                                  pincode: cur.pincode,
                                  country: cur.country,
                                  phone: cur.phone,
                                });
                              }}
                              className="btn-secondary !py-2 !text-xs"
                            >
                              Edit selected
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDeleteAddress(selectedAddressId)}
                              className="px-3 py-2 text-xs border border-red-300 text-red-700 hover:bg-red-50"
                            >
                              Delete selected
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="editorial-card p-5 flex items-center justify-between">
                      <div>
                        <p className="text-xs uppercase tracking-[0.14em] text-charcoal/60">Cash on Delivery Total{appliedCoupon ? " (after coupon)" : ""}</p>
                        <p className="font-display text-3xl">{formatINR(Math.max(0, bag.subtotal_inr - (appliedCoupon?.discount_inr || 0)))}</p>
                      </div>
                      <button onClick={() => void handleCheckout()} disabled={checkoutLoading || !selectedAddressId} className="btn-primary disabled:opacity-50">
                        {checkoutLoading ? "Placing COD order…" : "Place Cash on Delivery Order"}
                      </button>
                    </div>
                    <p className="text-xs text-charcoal/55">Cash on Delivery ONLY. Payment status starts as <strong>PENDING</strong> and changes to <strong>COLLECTED</strong> after cash is received.</p>
                  </div>
                )}
              </section>
            )}

            {(section === "profile" || section === "orders" || section === "notifications") && (
              user ? (
                <ProfileView
                  user={user}
                  initialTab={
                    section === "orders"
                      ? "orders"
                      : section === "notifications"
                        ? "notifications"
                        : profileTab
                  }
                  onNotify={notify}
                  onSignOut={signOutUser}
                />
              ) : (
                <section className="editorial-card p-8 max-w-md space-y-3">
                  <h2 className="font-display text-4xl capitalize">{section === "profile" ? "Profile & Privacy" : section}</h2>
                  <p className="text-sm text-charcoal/70">Sign in to manage your fashion profile, optional body measurements, orders, notifications, and privacy consents.</p>
                  <button onClick={() => setAuthOpen(true)} className="btn-primary">Sign In</button>
                </section>
              )
            )}

            {section === "payments" && (
              <PaymentsView user={user} onSignIn={() => setAuthOpen(true)} />
            )}

            {section === "settings" && (
              <SettingsView
                navCollapsed={navCollapsed}
                onToggleSidebar={() => setNavCollapsed((value) => {
                  const next = !value;
                  localStorage.setItem("fv_nav_collapsed", next ? "1" : "0");
                  return next;
                })}
                onOpenProfile={() => { setProfileTab("prefs"); setSection("profile"); }}
                onOpenPrivacy={() => { setProfileTab("privacy"); setSection("profile"); }}
                user={user}
                onSignIn={() => setAuthOpen(true)}
              />
            )}

            {section === "help" && <HelpSupportView />}

            {section === "seller" && (
              <SellerView user={user} onSignIn={() => setAuthOpen(true)} onNotify={notify} />
            )}

            {section === "admin" && <AdminView />}
          </motion.div>
        </AnimatePresence>
      </main>
      </div>

      <footer className="border-t border-stone bg-ivory py-8 mt-12 pb-20 sm:pb-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-wrap justify-between gap-4 text-xs text-charcoal/65">
          <span>
            <strong className="font-display text-base text-charcoal">FASHIONVERSE AI</strong> — Shop. Create. Visualize. Understand. Choose Sustainably.
          </span>
          <span>Built with React · TypeScript · Three.js · FastAPI · Supabase pgvector · Corrective RAG</span>
        </div>
      </footer>

      {/* Mobile Bottom Quick-Nav (PWA app feel) */}
      <nav className="sm:hidden fixed bottom-0 left-0 right-0 z-30 bg-cream/95 backdrop-blur border-t border-stone grid grid-cols-5 text-[9px] uppercase tracking-[0.08em]">
        {([
          ["home", "Home", Home],
          ["stylist", "Stylist", Sparkles],
          ["creator", "Create", Wand2],
          ["studio", "3D", Box],
          ["bag", "Bag", ShoppingBag],
        ] as const).map(([id, label, Icon]) => (
          <button
            key={id}
            onClick={() => setSection(id)}
            className={`py-2.5 flex flex-col items-center gap-0.5 ${
              section === id ? "text-olive-dark font-semibold" : "text-charcoal/60"
            }`}
          >
            <Icon className="w-4 h-4" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onAuthenticated={(u) => {
          setUser(u);
          void loadUserCollections();
          notify(`Welcome, ${u.full_name}!`);
        }}
      />

      <SustainabilityModal
        report={auditReport}
        loading={auditLoading}
        onClose={() => setAuditReport(null)}
      />

      <CompareDrawer
        items={compareList}
        onRemove={(id) => setCompareList((prev) => prev.filter((p) => p.id !== id))}
        onClear={() => setCompareList([])}
        onAudit={(prod) => void handleAudit(prod)}
      />

      <ProductDetailModal
        product={detailProduct}
        isSaved={detailProduct ? savedIds.has(detailProduct.id) : false}
        onClose={() => setDetailProduct(null)}
        onAddToBag={(prod, size) => void handleAddToBag(prod, size)}
        onToggleWishlist={(prod) => void handleToggleWishlist(prod)}
        onAudit={(prod) => void handleAudit(prod)}
        onTryOn3D={(prod) => {
          setDetailProduct(null);
          handleTryOn3D(prod);
        }}
      />

      {toast && (
        <div className="fixed bottom-5 right-5 z-50 bg-charcoal text-cream px-4 py-3 text-xs tracking-[0.06em] shadow-lg border border-olive">
          {toast}
        </div>
      )}
    </div>
  );
}
