import React, { useState } from "react";
import { Link2, ShieldCheck } from "lucide-react";
import { apiFetch, formatINR } from "../lib/api";
import { Product } from "../types";

interface URLImportViewProps {
  onProductImported: (p: Product) => void;
}

export const URLImportView: React.FC<URLImportViewProps> = ({ onProductImported }) => {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<Record<string, unknown> | null>(null);
  const [schemaView, setSchemaView] = useState<string | null>(null);

  // Manual fallback state
  const [manualTitle, setManualTitle] = useState("");
  const [manualBrand, setManualBrand] = useState("");
  const [manualPrice, setManualPrice] = useState("");
  const [manualMaterial, setManualMaterial] = useState("Organic Cotton");
  const [manualCategory, setManualCategory] = useState("tops");

  const handleExtract = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setImported(null);
    try {
      const res = await apiFetch<{ product: Record<string, unknown> }>("/url-import/extract", {
        method: "POST",
        body: JSON.stringify({ url }),
      });
      setImported(res.product);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ product: Record<string, unknown> }>("/url-import/manual", {
        method: "POST",
        body: JSON.stringify({
          title: manualTitle,
          brand: manualBrand || null,
          category: manualCategory,
          price_amount: manualPrice ? Number(manualPrice) : null,
          materials: manualMaterial.split(",").map((m) => m.trim()).filter(Boolean),
          source_url: url.startsWith("https://") ? url : null,
        }),
      });
      setImported(res.product);
      setManualTitle("");
      setManualBrand("");
      setManualPrice("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const showSchema = async () => {
    if (schemaView) {
      setSchemaView(null);
      return;
    }
    const res = await apiFetch<{ schema: unknown }>("/url-import/schema");
    setSchemaView(JSON.stringify(res.schema, null, 2));
  };

  const refreshAndNotify = () => {
    // Allow parent to reload catalog cleanly
    if (imported && imported.product_id) {
      onProductImported(imported as unknown as Product);
    }
  };

  return (
    <section className="space-y-8">
      <div className="border-b border-stone pb-6 flex flex-wrap justify-between gap-4 items-end">
        <div>
          <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">URL Intelligence & Canonical Schema</p>
          <h2 className="font-display text-4xl md:text-5xl mt-1">Paste Any Product Link</h2>
          <p className="text-sm text-charcoal/70 mt-2 max-w-2xl">
            Validated through our SSRF guard, mapped to <code>schema.org/Product</code> + OpenGraph metadata, and enforced by Pydantic v2 JSON Schema (<code>v1.0.0</code>). Missing fields stay <code>null</code> — never fabricated.
          </p>
        </div>
        <button onClick={showSchema} className="btn-secondary">
          <ShieldCheck className="w-4 h-4 text-olive" /> {schemaView ? "Hide" : "View"} JSON Schema
        </button>
      </div>

      <form onSubmit={handleExtract} className="editorial-card p-6 space-y-4">
        <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
          External Fashion Product URL (HTTPS only)
          <div className="flex gap-2 mt-2">
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://merchant.example/product/linen-shirt"
              className="input-editorial"
              required
            />
            <button type="submit" disabled={loading} className="btn-primary shrink-0">
              <Link2 className="w-4 h-4" /> {loading ? "Extracting…" : "Extract"}
            </button>
          </div>
        </label>
        <p className="text-[11px] text-charcoal/55">
          Note: Retailers with strict bot protection may return 403/timeout. Private/local IPs and non-HTTPS URLs are automatically blocked for security.
        </p>
        {error && <div className="p-3 bg-red-50 border border-red-200 text-xs text-red-800">{error}</div>}
      </form>

      {schemaView && (
        <pre className="p-4 bg-charcoal text-cream text-[11px] overflow-x-auto max-h-80 border border-stone">
          {schemaView}
        </pre>
      )}

      {imported && (
        <div className="editorial-card p-6 space-y-3 border-olive">
          <div className="flex justify-between items-start gap-4">
            <div>
              <span className="text-[10px] uppercase tracking-[0.14em] bg-olive text-cream px-2 py-0.5">
                Validated CanonicalProduct v1.0.0
              </span>
              <h3 className="font-display text-2xl mt-2">{String(imported.title)}</h3>
              <p className="text-xs text-charcoal/65">
                Brand: {String(imported.brand ?? "Unknown")} · Price:{" "}
                {imported.price && typeof imported.price === "object"
                  ? formatINR((imported.price as { amount?: number | null }).amount)
                  : "Unknown"}
              </p>
            </div>
            <button onClick={refreshAndNotify} className="btn-secondary !py-1.5 !px-3">
              Refresh Catalog
            </button>
          </div>
          <pre className="p-3 bg-ivory border border-stone text-[11px] overflow-x-auto max-h-72">
            {JSON.stringify(imported, null, 2)}
          </pre>
        </div>
      )}

      <form onSubmit={handleManualSubmit} className="editorial-card p-6 space-y-4">
        <h3 className="font-display text-2xl">Manual Product Entry Fallback</h3>
        <p className="text-xs text-charcoal/65">
          Use this when a shopping website blocks automated reading. Entries pass the exact same canonical schema validator and are marked <code>manual_entry</code>.
        </p>
        <div className="grid md:grid-cols-2 gap-4">
          <input value={manualTitle} onChange={(e) => setManualTitle(e.target.value)} placeholder="Product title *" className="input-editorial" required />
          <input value={manualBrand} onChange={(e) => setManualBrand(e.target.value)} placeholder="Brand name" className="input-editorial" />
          <input value={manualPrice} onChange={(e) => setManualPrice(e.target.value)} type="number" min="0" placeholder="Price (INR)" className="input-editorial" />
          <input value={manualMaterial} onChange={(e) => setManualMaterial(e.target.value)} placeholder="Materials (comma-separated)" className="input-editorial" />
          <select value={manualCategory} onChange={(e) => setManualCategory(e.target.value)} className="input-editorial">
            <option value="tops">Tops & Shirts</option>
            <option value="bottoms">Trousers & Skirts</option>
            <option value="dresses">Dresses & Co-ords</option>
            <option value="outerwear">Blazers & Layers</option>
            <option value="ethnic">Ethnic & Indo-Western</option>
            <option value="footwear">Footwear</option>
            <option value="accessories">Accessories</option>
          </select>
          <button type="submit" disabled={loading} className="btn-secondary">
            Save Validated Entry
          </button>
        </div>
      </form>
    </section>
  );
};
