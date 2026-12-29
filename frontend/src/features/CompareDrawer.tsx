import React from "react";
import { Leaf, X } from "lucide-react";
import { Product } from "../types";
import { formatINR } from "../lib/api";

interface CompareDrawerProps {
  items: Product[];
  onRemove: (id: string) => void;
  onClear: () => void;
  onAudit: (p: Product) => void;
}

export const CompareDrawer: React.FC<CompareDrawerProps> = ({ items, onRemove, onClear, onAudit }) => {
  if (items.length === 0) return null;

  return (
    <div className="fixed bottom-0 left-0 right-0 z-40 bg-white border-t-2 border-olive shadow-xl">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 space-y-3">
        <div className="flex justify-between items-center">
          <span className="text-[11px] uppercase tracking-[0.16em] font-medium text-olive-dark">
            Comparing {items.length} / 4 Products
          </span>
          <button onClick={onClear} className="text-xs underline text-charcoal/65">
            Clear All
          </button>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {items.map((p) => (
            <div key={p.id} className="border border-stone bg-cream/60 p-3 text-xs relative">
              <button
                onClick={() => onRemove(p.id)}
                aria-label="Remove from compare"
                className="absolute top-2 right-2 p-0.5 hover:bg-ivory"
              >
                <X className="w-3.5 h-3.5" />
              </button>
              <p className="font-medium pr-5 truncate">{p.title}</p>
              <p className="text-charcoal/65 mt-0.5">
                {formatINR(p.discounted_price_amount ?? p.price_amount)} · ★ {p.rating || "—"}
              </p>
              <p className="text-[11px] text-charcoal/60 truncate mt-0.5">
                {p.materials.join(", ") || "Material unknown"}
              </p>
              <button
                onClick={() => onAudit(p)}
                className="mt-1.5 inline-flex items-center gap-1 text-[10px] uppercase tracking-[0.12em] text-olive-dark underline"
              >
                <Leaf className="w-3 h-3" /> Sustainability Audit
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
