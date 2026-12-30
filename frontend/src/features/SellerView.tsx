import React, { useEffect, useState } from "react";
import { Package, Plus, Store, Trash2 } from "lucide-react";
import { apiFetch, formatINR } from "../lib/api";
import { UserSummary } from "../types";

interface SellerProfile {
  id: string;
  store_name: string;
  business_email: string;
  phone: string;
  status: string;
  commission_pct: number;
}

interface SellerMetrics {
  products: number;
  order_lines: number;
  gross_sales_inr: number;
  collected_sales_inr: number;
  platform_commission_inr: number;
  net_payout_eligible_inr: number;
}

interface SellerProduct {
  id: string;
  title: string;
  brand: string;
  sku: string;
  category: string;
  gender: string;
  price_amount: number;
  stock_qty: number;
}

interface SellerOrderLine {
  order_id: string;
  title_snapshot: string;
  selected_size: string;
  quantity: number;
  line_total_inr: number;
  order_status: string;
  payment_status: string;
}

export const SellerView: React.FC<{ user: UserSummary | null; onSignIn: () => void; onNotify: (m: string) => void }> = ({
  user,
  onSignIn,
  onNotify,
}) => {
  const [seller, setSeller] = useState<SellerProfile | null>(null);
  const [metrics, setMetrics] = useState<SellerMetrics | null>(null);
  const [products, setProducts] = useState<SellerProduct[]>([]);
  const [orders, setOrders] = useState<SellerOrderLine[]>([]);
  const [loading, setLoading] = useState(false);

  // Registration form
  const [storeName, setStoreName] = useState("");
  const [bizEmail, setBizEmail] = useState(user?.email || "");
  const [phone, setPhone] = useState("");
  const [gstId, setGstId] = useState("");

  // New product form
  const [title, setTitle] = useState("");
  const [brand, setBrand] = useState("");
  const [sku, setSku] = useState("");
  const [category, setCategory] = useState("tops");
  const [gender, setGender] = useState<"women" | "men" | "unisex" | "kids_boys" | "kids_girls">("women");
  const [price, setPrice] = useState("1499");
  const [stock, setStock] = useState("10");
  const [imageUrl, setImageUrl] = useState("");

  const loadSeller = async () => {
    if (!user) return;
    setLoading(true);
    try {
      const me = await apiFetch<{ registered: boolean; seller: SellerProfile | null; metrics?: SellerMetrics }>("/sellers/me");
      setSeller(me.seller);
      setMetrics(me.metrics || null);
      if (me.seller?.status === "approved") {
        const [p, o] = await Promise.all([
          apiFetch<{ items: SellerProduct[] }>("/sellers/products"),
          apiFetch<{ items: SellerOrderLine[] }>("/sellers/orders"),
        ]);
        setProducts(p.items || []);
        setOrders(o.items || []);
      }
    } catch (err) {
      onNotify((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSeller();
  }, [user?.id]);

  if (!user) {
    return (
      <section className="fv-layer-panel p-8 max-w-xl space-y-3">
        <h2 className="font-display text-4xl">Seller Marketplace Portal</h2>
        <p className="text-sm text-charcoal/70">Sign in to register your store, list genuine products, manage stock, and track COD orders and earnings.</p>
        <button type="button" onClick={onSignIn} className="btn-primary">Sign In</button>
      </section>
    );
  }

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiFetch<{ message: string }>("/sellers/register", {
        method: "POST",
        body: JSON.stringify({ store_name: storeName, business_email: bizEmail, phone, gst_or_tax_id: gstId }),
      });
      onNotify(res.message);
      await loadSeller();
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/sellers/products", {
        method: "POST",
        body: JSON.stringify({
          title,
          brand: brand || seller?.store_name || "Independent",
          sku,
          category,
          gender,
          price_amount: Number(price),
          stock_qty: Number(stock),
          image_url: imageUrl,
        }),
      });
      setTitle("");
      setSku("");
      setImageUrl("");
      onNotify("Product listed for sale.");
      await loadSeller();
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  return (
    <section className="space-y-6">
      <div className="border-b border-stone pb-4">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Multi-Vendor Marketplace</p>
        <h2 className="font-display text-4xl mt-1 flex items-center gap-2">
          <Store className="w-7 h-7 text-olive" /> Seller Portal
        </h2>
      </div>

      {loading && <p className="text-xs text-charcoal/60">Loading seller workspace…</p>}

      {!seller ? (
        <form onSubmit={handleRegister} className="fv-layer-panel p-6 max-w-xl space-y-4">
          <h3 className="font-display text-2xl">Register Your Store</h3>
          <p className="text-xs text-charcoal/70">Admin approval is required before products go live in the marketplace. No fake sellers or sample stock are auto-enabled.</p>
          <input value={storeName} onChange={(e) => setStoreName(e.target.value)} placeholder="Store Name" className="input-editorial" required />
          <input type="email" value={bizEmail} onChange={(e) => setBizEmail(e.target.value)} placeholder="Business Email" className="input-editorial" required />
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone (+91...)" className="input-editorial" required />
          <input value={gstId} onChange={(e) => setGstId(e.target.value)} placeholder="GST / Tax ID (optional)" className="input-editorial" />
          <button type="submit" className="btn-primary">Submit Seller Application</button>
        </form>
      ) : seller.status !== "approved" ? (
        <div className="fv-neumorphic p-6 max-w-xl space-y-2">
          <p className="text-xs uppercase tracking-[0.14em] text-olive-dark font-medium">Status: {seller.status}</p>
          <h3 className="font-display text-2xl">{seller.store_name}</h3>
          <p className="text-xs text-charcoal/70">Your store is awaiting administrator approval in the Admin Console → Sellers tab.</p>
        </div>
      ) : (
        <>
          {metrics && (
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div className="fv-layer-panel p-4"><p className="text-charcoal/60">Active Products</p><p className="font-display text-3xl mt-1">{metrics.products}</p></div>
              <div className="fv-layer-panel p-4"><p className="text-charcoal/60">Gross Orders (COD)</p><p className="font-display text-3xl mt-1">{formatINR(metrics.gross_sales_inr)}</p></div>
              <div className="fv-layer-panel p-4"><p className="text-charcoal/60">Cash Collected</p><p className="font-display text-3xl mt-1 text-olive-dark">{formatINR(metrics.collected_sales_inr)}</p></div>
              <div className="fv-layer-panel p-4"><p className="text-charcoal/60">Net Eligible (after {seller.commission_pct}% fee)</p><p className="font-display text-3xl mt-1">{formatINR(metrics.net_payout_eligible_inr)}</p></div>
            </div>
          )}

          <form onSubmit={handleAddProduct} className="fv-layer-panel p-5 space-y-3">
            <h3 className="font-display text-2xl flex items-center gap-1.5"><Plus className="w-4 h-4 text-olive" /> Add Genuine Marketplace Product</h3>
            <div className="grid sm:grid-cols-3 gap-3">
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Product Title" className="input-editorial" required />
              <input value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Brand" className="input-editorial" required />
              <input value={sku} onChange={(e) => setSku(e.target.value)} placeholder="SKU (optional)" className="input-editorial" />
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-editorial">
                {["tops", "dresses", "bottoms", "outerwear", "ethnic", "footwear", "accessories", "sports"].map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <select value={gender} onChange={(e) => setGender(e.target.value as typeof gender)} className="input-editorial">
                <option value="women">Women</option>
                <option value="men">Men</option>
                <option value="unisex">Unisex</option>
                <option value="kids_boys">Kids Boys</option>
                <option value="kids_girls">Kids Girls</option>
              </select>
              <input type="number" min={1} value={price} onChange={(e) => setPrice(e.target.value)} placeholder="Price (INR)" className="input-editorial" required />
              <input type="number" min={0} value={stock} onChange={(e) => setStock(e.target.value)} placeholder="Stock Qty" className="input-editorial" required />
              <input value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} placeholder="HTTPS Image URL (optional)" className="input-editorial sm:col-span-2" />
            </div>
            <button type="submit" className="btn-primary">List Product</button>
          </form>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="fv-neumorphic p-5 space-y-3">
              <h3 className="font-display text-2xl">Your Listings ({products.length})</h3>
              {products.length === 0 ? <p className="text-xs text-charcoal/60">No listings yet.</p> : products.map((p) => (
                <div key={p.id} className="border border-stone bg-surface p-3 flex justify-between items-center text-xs gap-3">
                  <div>
                    <p className="font-medium">{p.title}</p>
                    <p className="text-charcoal/60">{p.sku} · {p.gender} · {formatINR(p.price_amount)} · Stock: {p.stock_qty}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      void apiFetch(`/sellers/products/${p.id}`, { method: "DELETE" }).then(() => loadSeller());
                    }}
                    className="p-1.5 text-red-700 hover:bg-red-50"
                    aria-label="Delete product"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="fv-neumorphic p-5 space-y-3">
              <h3 className="font-display text-2xl flex items-center gap-1.5"><Package className="w-4 h-4 text-olive" /> Seller Orders ({orders.length})</h3>
              {orders.length === 0 ? <p className="text-xs text-charcoal/60">No customer orders for your items yet.</p> : orders.map((o, i) => (
                <div key={`${o.order_id}-${i}`} className="border border-stone bg-surface p-3 text-xs space-y-0.5">
                  <p className="font-medium">{o.order_id} · {o.title_snapshot} ×{o.quantity}</p>
                  <p className="text-charcoal/65">{formatINR(o.line_total_inr)} · Order: {o.order_status} · Payment: <strong>{o.payment_status}</strong></p>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </section>
  );
};
