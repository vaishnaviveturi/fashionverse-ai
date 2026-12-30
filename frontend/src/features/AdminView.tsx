import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { apiFetch, formatINR } from "../lib/api";
import { Product } from "../types";

interface OverviewResponse {
  stats: Record<string, number>;
  integrations: Record<string, boolean>;
  database_mode: string;
  notification_adapters: { channel: string; configured: boolean }[];
}

interface IntegrationItem {
  provider: string;
  display_name: string;
  category: string;
  enabled: number;
  key_hint: string;
  model_name: string;
  rate_limit_per_min: number;
  last_status: string;
  last_checked_at: string | null;
}

export const AdminView: React.FC = () => {
  const [tab, setTab] = useState<"overview" | "products" | "sellers" | "orders" | "payments" | "coupons" | "categories" | "integrations" | "users" | "extractions" | "jobs" | "logs">("overview");
  const [sellers, setSellers] = useState<{ id: string; store_name: string; user_email: string; status: string; commission_pct: number }[]>([]);
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<{ slug: string; name: string }[]>([]);
  const [subcategories, setSubcategories] = useState<{ slug: string; category_slug: string; name: string; audience: string }[]>([]);
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [users, setUsers] = useState<{ id: string; full_name: string; email: string; role: string; created_at: string }[]>([]);
  const [extractions, setExtractions] = useState<{ id: string; source_url: string; status: string; error_message: string | null; created_at: string }[]>([]);
  const [jobs, setJobs] = useState<{ id: string; job_type: string; status: string; error_message: string | null; created_at: string }[]>([]);
  const [logs, setLogs] = useState<{ id: string; action: string; resource: string; created_at: string }[]>([]);
  const [adminOrders, setAdminOrders] = useState<{ id: string; status: string; total_inr: number; payment_mode: string; payment_status?: string; created_at: string }[]>([]);
  const [paymentsList, setPaymentsList] = useState<{ id: string; order_id: string; provider_order_id: string; provider_payment_id: string | null; amount_paise: number; status: string; created_at: string }[]>([]);
  const [coupons, setCoupons] = useState<{ code: string; discount_type: string; discount_value: number; minimum_order_inr: number; enabled: number }[]>([]);
  const [analytics, setAnalytics] = useState<{ captured_payment_revenue_inr: number; low_stock_products: { id: string; title: string; stock_qty: number }[] } | null>(null);
  const [couponCode, setCouponCode] = useState("WELCOME10");
  const [couponVal, setCouponVal] = useState("10");
  const [couponType, setCouponType] = useState<"percent" | "fixed">("percent");
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  // Add product form
  const [title, setTitle] = useState("");
  const [brand, setBrand] = useState("Kora Atelier");
  const [category, setCategory] = useState("tops");
  const [gender, setGender] = useState("women");
  const [price, setPrice] = useState("2490");
  const [materials, setMaterials] = useState("100% Linen");
  const [stockDrafts, setStockDrafts] = useState<Record<string, string>>({});

  // Add category/subcategory
  const [catSlug, setCatSlug] = useState("");
  const [catName, setCatName] = useState("");
  const [subSlug, setSubSlug] = useState("");
  const [subCatSlug, setSubCatSlug] = useState("tops");
  const [subName, setSubName] = useState("");
  const [subAud, setSubAud] = useState("women");

  const loadAdmin = async () => {
    try {
      const [ov, prods, cats, subs, ints, usrs, exts, jbs, lg, ords, slrs, pays, cpns, anl] = await Promise.all([
        apiFetch<OverviewResponse>("/admin/overview"),
        apiFetch<{ items: Product[] }>("/catalog/products?page_size=60"),
        apiFetch<{ slug: string; name: string }[]>("/catalog/categories"),
        apiFetch<{ slug: string; category_slug: string; name: string; audience: string }[]>("/catalog/subcategories"),
        apiFetch<{ items: IntegrationItem[] }>("/integrations"),
        apiFetch<{ items: { id: string; full_name: string; email: string; role: string; created_at: string }[] }>("/admin/users"),
        apiFetch<{ items: { id: string; source_url: string; status: string; error_message: string | null; created_at: string }[] }>("/admin/extractions"),
        apiFetch<{ items: { id: string; job_type: string; status: string; error_message: string | null; created_at: string }[] }>("/admin/jobs"),
        apiFetch<{ items: { id: string; action: string; resource: string; created_at: string }[] }>("/admin/audit-logs"),
        apiFetch<{ items: { id: string; status: string; total_inr: number; payment_mode: string; payment_status?: string; created_at: string }[] }>("/admin/orders"),
        apiFetch<{ items: { id: string; store_name: string; user_email: string; status: string; commission_pct: number }[] }>("/admin/sellers").catch(() => ({ items: [] })),
        apiFetch<{ items: { id: string; order_id: string; provider_order_id: string; provider_payment_id: string | null; amount_paise: number; status: string; created_at: string }[] }>("/admin/payments").catch(() => ({ items: [] })),
        apiFetch<{ items: { code: string; discount_type: string; discount_value: number; minimum_order_inr: number; enabled: number }[] }>("/admin/coupons"),
        apiFetch<{ captured_payment_revenue_inr: number; low_stock_products: { id: string; title: string; stock_qty: number }[] }>("/admin/analytics"),
      ]);
      setData(ov);
      setProducts(prods.items);
      setCategories(cats);
      setSubcategories(subs);
      setIntegrations(ints.items);
      setUsers(usrs.items);
      setExtractions(exts.items);
      setJobs(jbs.items);
      setLogs(lg.items);
      setAdminOrders(ords.items);
      setSellers(slrs.items);
      setPaymentsList(pays.items);
      setCoupons(cpns.items);
      setAnalytics(anl);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  useEffect(() => {
    void loadAdmin();
  }, []);

  const createProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/admin/products", {
      method: "POST",
      body: JSON.stringify({
        title,
        brand,
        category,
        gender,
        price_amount: Number(price),
        stock_qty: 0,
        materials: materials.split(",").map((m) => m.trim()).filter(Boolean),
      }),
    });
    setTitle("");
    setMsg("Product added to catalog.");
    void loadAdmin();
  };

  const deleteProduct = async (id: string) => {
    await apiFetch(`/admin/products/${id}`, { method: "DELETE" });
    setMsg("Product deleted.");
    void loadAdmin();
  };

  const saveProductStock = async (product: Product) => {
    const quantity = Number(stockDrafts[product.id] ?? product.stock_qty ?? 0);
    await apiFetch(`/admin/products/${product.id}/stock`, {
      method: "PATCH",
      body: JSON.stringify({ stock_qty: quantity, reason: "admin_stock_adjustment" }),
    });
    setMsg(`Inventory updated for ${product.title}.`);
    void loadAdmin();
  };

  const saveIntegration = async (item: IntegrationItem, nextEnabled?: boolean) => {
    const draft = keyDrafts[item.provider];
    const res = await apiFetch<{ last_status: string }>(`/integrations/${item.provider}`, {
      method: "PUT",
      body: JSON.stringify({
        enabled: nextEnabled !== undefined ? nextEnabled : Boolean(item.enabled),
        api_key: draft !== undefined ? draft : undefined,
        model_name: item.model_name,
        rate_limit_per_min: item.rate_limit_per_min,
      }),
    });
    setKeyDrafts((prev) => {
      const copy = { ...prev };
      delete copy[item.provider];
      return copy;
    });
    setMsg(`Saved ${item.display_name} (status: ${res.last_status}).`);
    void loadAdmin();
  };

  const validateIntegration = async (provider: string) => {
    const res = await apiFetch<{ message: string; status: string }>(`/integrations/${provider}/validate`, {
      method: "POST",
    });
    setMsg(`${provider}: ${res.status} — ${res.message}`);
    void loadAdmin();
  };

  const refundPayment = async (paymentId: string) => {
    const result = await apiFetch<{ status: string }>(`/admin/payments/${paymentId}/refund`, {
      method: "POST",
      body: JSON.stringify({ reason: "Administrator initiated refund", idempotency_key: crypto.randomUUID().replace(/-/g, "") }),
    });
    setMsg(`Refund status: ${result.status}.`);
    void loadAdmin();
  };

  if (error) {
    return (
      <div className="editorial-card p-10 text-center space-y-2">
        <ShieldAlert className="w-8 h-8 mx-auto text-olive" />
        <h3 className="font-display text-3xl">Admin Access Required</h3>
        <p className="text-sm text-charcoal/70">{error}</p>
        <p className="text-xs text-charcoal/55">Sign in with an administrator account provisioned for this environment.</p>
      </div>
    );
  }

  if (!data) return <p className="text-sm text-charcoal/60">Loading admin dashboard…</p>;

  return (
    <section className="space-y-6">
      <div className="border-b border-stone pb-5">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">RBAC-Protected Administration</p>
        <h2 className="font-display text-3xl sm:text-4xl md:text-5xl mt-1">Operations Console</h2>
        {msg && <p className="text-xs bg-olive-soft border border-olive text-olive-dark px-3 py-2 mt-3">{msg}</p>}
      </div>

      <div className="flex flex-wrap gap-2 border-b border-stone pb-3">
        {(["overview", "products", "sellers", "orders", "payments", "coupons", "categories", "integrations", "users", "extractions", "jobs", "logs"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-3.5 py-2 text-[10px] sm:text-[11px] uppercase tracking-[0.14em] border transition-colors ${
              tab === t ? "bg-charcoal text-cream border-charcoal" : "bg-surface border-stone hover:border-charcoal"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
            {Object.entries(data.stats).map(([key, value]) => (
              <div key={key} className="editorial-card p-4">
                <p className="text-[10px] uppercase tracking-[0.14em] text-charcoal/60">{key.replace(/_/g, " ")}</p>
                <p className="font-display text-3xl mt-1">{value}</p>
              </div>
            ))}
          </div>
          <div className="grid md:grid-cols-2 gap-6">
            <div className="editorial-card p-5 space-y-3">
              <h3 className="font-display text-2xl">Environment Integrations</h3>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {Object.entries(data.integrations).map(([k, ok]) => (
                  <div key={k} className="flex justify-between border border-stone p-2.5 bg-cream/60">
                    <span className="uppercase tracking-[0.1em]">{k}</span>
                    <span className={ok ? "text-olive-dark font-medium" : "text-charcoal/45"}>
                      {ok ? "Ready" : "Unconfigured"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="editorial-card p-5 space-y-3">
              <h3 className="font-display text-2xl">Notification Adapters</h3>
              <div className="space-y-2 text-xs">
                {data.notification_adapters.map((a) => (
                  <div key={a.channel} className="flex justify-between border border-stone p-2.5 bg-cream/60">
                    <span className="uppercase tracking-[0.12em]">{a.channel}</span>
                    <span className={a.configured ? "text-olive-dark font-medium" : "text-charcoal/45"}>
                      {a.configured ? "Configured" : "Awaiting Credentials"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "products" && (
        <div className="space-y-6">
          <form onSubmit={createProduct} className="editorial-card p-5 grid md:grid-cols-6 gap-3 items-end">
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Product title" className="input-editorial md:col-span-2" required />
            <input value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Brand" className="input-editorial" required />
            <input value={price} onChange={(e) => setPrice(e.target.value)} type="number" min="1" placeholder="Price INR" className="input-editorial" required />
            <select value={gender} onChange={(e) => setGender(e.target.value)} className="input-editorial">
              <option value="women">Women</option>
              <option value="men">Men</option>
              <option value="unisex">Unisex</option>
              <option value="kids_boys">Kids (Boys)</option>
              <option value="kids_girls">Kids (Girls)</option>
            </select>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-editorial">
              {categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
            </select>
            <input value={materials} onChange={(e) => setMaterials(e.target.value)} placeholder="Materials (comma-separated)" className="input-editorial md:col-span-4" />
            <button type="submit" className="btn-primary md:col-span-2">
              <Plus className="w-4 h-4" /> Add Product
            </button>
          </form>

          <div className="editorial-card overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-ivory border-b border-stone text-left uppercase tracking-[0.12em]">
                <tr>
                  <th className="p-3">Title</th>
                  <th className="p-3">Audience</th>
                  <th className="p-3">Brand</th>
                  <th className="p-3">Price</th>
                  <th className="p-3">Stock</th>
                  <th className="p-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {products.map((p) => (
                  <tr key={p.id} className="border-b border-stone/60 last:border-0">
                    <td className="p-3 font-medium">{p.title}</td>
                    <td className="p-3 uppercase text-[10px]">{p.gender}</td>
                    <td className="p-3">{p.brand}</td>
                    <td className="p-3">{formatINR(p.discounted_price_amount ?? p.price_amount)}</td>
                    <td className="p-3">
                      <div className="flex items-center gap-2">
                        <input
                          type="number"
                          min="0"
                          max="100000"
                          aria-label={`Stock for ${p.title}`}
                          value={stockDrafts[p.id] ?? String(p.stock_qty ?? 0)}
                          onChange={(event) => setStockDrafts((current) => ({ ...current, [p.id]: event.target.value }))}
                          className="input-editorial !w-20 !py-1 !text-xs"
                        />
                        <button onClick={() => void saveProductStock(p)} className="text-olive-dark hover:underline">Save</button>
                      </div>
                    </td>
                    <td className="p-3 text-right">
                      <button onClick={() => void deleteProduct(p.id)} className="text-red-700 hover:underline inline-flex items-center gap-1">
                        <Trash2 className="w-3 h-3" /> Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "categories" && (
        <div className="grid md:grid-cols-2 gap-6">
          <div className="editorial-card p-5 space-y-4">
            <h3 className="font-display text-2xl">Categories</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void apiFetch("/admin/categories", { method: "POST", body: JSON.stringify({ slug: catSlug, name: catName }) })
                  .then(() => { setCatSlug(""); setCatName(""); setMsg("Category saved."); void loadAdmin(); });
              }}
              className="flex gap-2"
            >
              <input value={catSlug} onChange={(e) => setCatSlug(e.target.value)} placeholder="slug" className="input-editorial !w-28" required />
              <input value={catName} onChange={(e) => setCatName(e.target.value)} placeholder="Display name" className="input-editorial" required />
              <button className="btn-primary !px-3">Add</button>
            </form>
            <ul className="space-y-1 text-xs">
              {categories.map((c) => <li key={c.slug} className="border-b border-stone/60 py-1.5 flex justify-between"><span>{c.name}</span><code>{c.slug}</code></li>)}
            </ul>
          </div>

          <div className="editorial-card p-5 space-y-4">
            <h3 className="font-display text-2xl">Subcategories</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void apiFetch("/admin/subcategories", { method: "POST", body: JSON.stringify({ slug: subSlug, category_slug: subCatSlug, name: subName, audience: subAud }) })
                  .then(() => { setSubSlug(""); setSubName(""); setMsg("Subcategory saved."); void loadAdmin(); });
              }}
              className="grid grid-cols-2 gap-2"
            >
              <input value={subSlug} onChange={(e) => setSubSlug(e.target.value)} placeholder="sub-slug" className="input-editorial" required />
              <input value={subName} onChange={(e) => setSubName(e.target.value)} placeholder="Subcategory name" className="input-editorial" required />
              <select value={subCatSlug} onChange={(e) => setSubCatSlug(e.target.value)} className="input-editorial">
                {categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
              </select>
              <select value={subAud} onChange={(e) => setSubAud(e.target.value)} className="input-editorial">
                <option value="women">women</option>
                <option value="men">men</option>
                <option value="unisex">unisex</option>
                <option value="kids_boys">kids_boys</option>
                <option value="kids_girls">kids_girls</option>
              </select>
              <button className="btn-primary col-span-2">Add Subcategory</button>
            </form>
            <ul className="space-y-1 text-xs max-h-56 overflow-y-auto">
              {subcategories.map((s) => (
                <li key={s.slug} className="border-b border-stone/60 py-1.5 flex justify-between">
                  <span>{s.name}</span>
                  <span className="text-[10px] uppercase text-charcoal/55">{s.audience}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {tab === "integrations" && (
        <div className="space-y-3">
          <p className="text-xs text-charcoal/65">
            Keys are encrypted at rest with Fernet authenticated encryption and never returned in plaintext (masked hints only).
          </p>
          <div className="grid md:grid-cols-2 gap-4">
            {integrations.map((item) => (
              <div key={item.provider} className="editorial-card p-4 space-y-3 text-xs">
                <div className="flex justify-between items-start gap-2">
                  <div>
                    <p className="font-display text-xl leading-none">{item.display_name}</p>
                    <p className="text-[10px] uppercase tracking-[0.14em] text-charcoal/55 mt-1">
                      {item.category} · {item.last_status} {item.key_hint ? `· ${item.key_hint}` : ""}
                    </p>
                  </div>
                  <button
                    onClick={() => void saveIntegration(item, !item.enabled)}
                    className={`px-2.5 py-1 text-[10px] uppercase tracking-[0.12em] border ${item.enabled ? "bg-olive text-cream border-olive" : "border-stone"}`}
                  >
                    {item.enabled ? "Enabled" : "Disabled"}
                  </button>
                </div>
                <div className="flex gap-2">
                  <input
                    type="password"
                    value={keyDrafts[item.provider] ?? ""}
                    onChange={(e) => setKeyDrafts((prev) => ({ ...prev, [item.provider]: e.target.value }))}
                    placeholder="Enter new API key (encrypted on save)"
                    className="input-editorial !py-1.5 !text-xs"
                  />
                  <button onClick={() => void saveIntegration(item)} className="btn-primary !py-1.5 !px-3 !text-[10px] shrink-0">
                    <KeyRound className="w-3 h-3" /> Save
                  </button>
                  <button onClick={() => void validateIntegration(item.provider)} className="btn-secondary !py-1.5 !px-3 !text-[10px] shrink-0">
                    <CheckCircle2 className="w-3 h-3" /> Validate
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "users" && (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-ivory border-b border-stone text-left uppercase tracking-[0.12em]">
              <tr>
                <th className="p-3">Name</th>
                <th className="p-3">Email</th>
                <th className="p-3">Role</th>
                <th className="p-3">Joined</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-stone/60 last:border-0">
                  <td className="p-3 font-medium">{u.full_name}</td>
                  <td className="p-3">{u.email}</td>
                  <td className="p-3">
                    <select
                      value={u.role}
                      onChange={(e) => {
                        void apiFetch(`/admin/users/${u.id}/role`, {
                          method: "PATCH",
                          body: JSON.stringify({ role: e.target.value }),
                        }).then(() => {
                          setMsg(`Updated role for ${u.email}.`);
                          void loadAdmin();
                        });
                      }}
                      className="input-editorial !w-36 !py-1 !text-xs"
                    >
                      <option value="customer">customer</option>
                      <option value="auditor">auditor</option>
                      <option value="admin">admin</option>
                      <option value="super_admin">super_admin</option>
                    </select>
                  </td>
                  <td className="p-3">{new Date(u.created_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "extractions" && (
        <div className="editorial-card p-5 space-y-2 text-xs">
          {extractions.length === 0 ? (
            <p className="text-charcoal/55">No URL extraction records yet.</p>
          ) : (
            extractions.map((e) => (
              <div key={e.id} className="border-b border-stone/60 pb-2 flex justify-between gap-4">
                <div className="min-w-0">
                  <p className="truncate font-medium">{e.source_url}</p>
                  {e.error_message && <p className="text-red-700">{e.error_message}</p>}
                </div>
                <span className="uppercase text-[10px] shrink-0">{e.status}</span>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "jobs" && (
        <div className="editorial-card p-5 space-y-2 text-xs">
          {jobs.length === 0 ? (
            <p className="text-charcoal/55">No background AI jobs queued yet.</p>
          ) : (
            jobs.map((j) => (
              <div key={j.id} className="border-b border-stone/60 pb-2 flex justify-between gap-4">
                <span><strong>{j.job_type}</strong> · <code>{j.id.slice(0, 8)}</code> {j.error_message ? `— ${j.error_message}` : ""}</span>
                <span className="uppercase text-[10px]">{j.status}</span>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "sellers" && (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-ivory border-b border-stone text-left uppercase tracking-[0.12em]">
              <tr>
                <th className="p-3">Store</th>
                <th className="p-3">Owner Email</th>
                <th className="p-3">Commission %</th>
                <th className="p-3">Status</th>
                <th className="p-3">Action</th>
              </tr>
            </thead>
            <tbody>
              {sellers.length === 0 ? (
                <tr><td className="p-4 text-charcoal/60" colSpan={5}>No seller applications yet.</td></tr>
              ) : sellers.map((s) => (
                <tr key={s.id} className="border-b border-stone/60 last:border-0">
                  <td className="p-3 font-medium">{s.store_name}</td>
                  <td className="p-3">{s.user_email}</td>
                  <td className="p-3">{s.commission_pct}%</td>
                  <td className="p-3 uppercase text-[10px] font-medium">{s.status}</td>
                  <td className="p-3 flex gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        void apiFetch(`/admin/sellers/${s.id}/status`, {
                          method: "PATCH",
                          body: JSON.stringify({ status: "approved" }),
                        }).then(() => { setMsg(`Approved seller ${s.store_name}.`); void loadAdmin(); });
                      }}
                      className="text-[10px] uppercase px-2 py-1 bg-olive text-cream"
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        void apiFetch(`/admin/sellers/${s.id}/status`, {
                          method: "PATCH",
                          body: JSON.stringify({ status: "rejected" }),
                        }).then(() => { setMsg(`Rejected seller ${s.store_name}.`); void loadAdmin(); });
                      }}
                      className="text-[10px] uppercase px-2 py-1 border border-red-300 text-red-700"
                    >
                      Reject
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "orders" && (
        <div className="editorial-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-ivory border-b border-stone text-left uppercase tracking-[0.12em]">
              <tr>
                <th className="p-3">Order ID</th>
                <th className="p-3">Mode</th>
                <th className="p-3">Total</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {adminOrders.map((o) => (
                <tr key={o.id} className="border-b border-stone/60 last:border-0">
                  <td className="p-3 font-medium">{o.id}</td>
                  <td className="p-3 uppercase text-[10px]">{o.payment_mode}</td>
                  <td className="p-3">{formatINR(o.total_inr)}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={o.status}
                        onChange={(e) => {
                          void apiFetch(`/admin/orders/${o.id}/status`, {
                            method: "PATCH",
                            body: JSON.stringify({ status: e.target.value }),
                          }).then(() => { setMsg(`Order ${o.id} updated.`); void loadAdmin(); });
                        }}
                        className="input-editorial !w-36 !py-1 !text-xs"
                      >
                        {["pending_payment", "confirmed", "packed", "shipped", "delivered", "cancelled"].map((s) => (
                          <option key={s} value={s}>{s}</option>
                        ))}
                      </select>
                      {o.payment_mode === "cod" && o.payment_status !== "COLLECTED" && o.status !== "cancelled" && (
                        <button
                          type="button"
                          onClick={() => {
                            void apiFetch(`/admin/orders/${o.id}/cod-collected`, { method: "POST" })
                              .then(() => { setMsg(`Marked COD cash COLLECTED for ${o.id}.`); void loadAdmin(); });
                          }}
                          className="text-[10px] uppercase px-2 py-1 bg-olive text-cream"
                        >
                          Mark Cash Collected
                        </button>
                      )}
                      {o.payment_status && (
                        <span className="text-[10px] uppercase text-charcoal/60">{o.payment_status}</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "payments" && (
        <div className="space-y-4">
          {analytics && (
            <div className="grid sm:grid-cols-2 gap-4">
              <div className="fv-layer-panel p-4">
                <p className="text-[10px] uppercase tracking-[0.14em] text-charcoal/60">Captured Gateway Revenue</p>
                <p className="font-display text-3xl mt-1">{formatINR(analytics.captured_payment_revenue_inr)}</p>
              </div>
              <div className="fv-layer-panel p-4">
                <p className="text-[10px] uppercase tracking-[0.14em] text-charcoal/60">Low Stock Alerts (≤ 5 units)</p>
                <p className="font-display text-3xl mt-1">{analytics.low_stock_products.length}</p>
              </div>
            </div>
          )}
          <div className="editorial-card p-5 text-xs space-y-2">
            {paymentsList.length === 0 ? (
              <p className="text-charcoal/60">No Razorpay gateway transactions recorded yet. Legacy sandbox records are not payment-backed.</p>
            ) : (
              paymentsList.map((p) => (
                <div key={p.id} className="border-b border-stone/60 pb-2 flex justify-between gap-4">
                  <span><strong>{p.order_id}</strong> · <code>{p.provider_order_id}</code></span>
                  <span className="flex items-center gap-3">
                    {formatINR(p.amount_paise / 100)} <strong className="uppercase">{p.status}</strong>
                    {p.provider_payment_id && ["captured", "partially_refunded"].includes(p.status) && (
                      <button onClick={() => void refundPayment(p.id)} className="text-olive-dark underline">Request full refund</button>
                    )}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "coupons" && (
        <div className="space-y-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void apiFetch("/admin/coupons", {
                method: "POST",
                body: JSON.stringify({ code: couponCode, discount_type: couponType, discount_value: Number(couponVal) }),
              }).then(() => { setMsg(`Coupon ${couponCode.toUpperCase()} saved.`); void loadAdmin(); });
            }}
            className="editorial-card p-4 flex flex-wrap gap-2 items-center"
          >
            <input value={couponCode} onChange={(e) => setCouponCode(e.target.value)} placeholder="CODE" className="input-editorial !w-36" required />
            <select value={couponType} onChange={(e) => setCouponType(e.target.value as "percent" | "fixed")} className="input-editorial !w-32">
              <option value="percent">Percent %</option>
              <option value="fixed">Fixed ₹</option>
            </select>
            <input value={couponVal} onChange={(e) => setCouponVal(e.target.value)} type="number" min="1" placeholder="Value" className="input-editorial !w-28" required />
            <button type="submit" className="btn-primary !py-2">Save Coupon</button>
          </form>
          <div className="editorial-card p-4 space-y-2 text-xs">
            {coupons.length === 0 ? (
              <p className="text-charcoal/55">No coupons created yet.</p>
            ) : (
              coupons.map((c) => (
                <div key={c.code} className="flex justify-between items-center border-b border-stone/60 pb-2">
                  <span><strong>{c.code}</strong> · {c.discount_type === "percent" ? `${c.discount_value}% off` : `${formatINR(c.discount_value)} off`}</span>
                  <button
                    onClick={() => { void apiFetch(`/admin/coupons/${c.code}`, { method: "DELETE" }).then(() => void loadAdmin()); }}
                    className="text-red-700 underline"
                  >
                    Delete
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "logs" && (
        <div className="editorial-card p-5 space-y-2 text-xs">
          {logs.length === 0 ? (
            <p className="text-charcoal/55">No audit entries yet.</p>
          ) : (
            logs.map((l) => (
              <div key={l.id} className="border-b border-stone/60 pb-2 flex justify-between gap-4">
                <span>
                  <strong>{l.action}</strong> on <code>{l.resource}</code>
                </span>
                <span className="text-charcoal/50">{new Date(l.created_at).toLocaleString()}</span>
              </div>
            ))
          )}
        </div>
      )}
    </section>
  );
};
