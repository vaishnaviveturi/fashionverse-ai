import React from "react";
import { Heart, Leaf, ShoppingBag, Sparkles } from "lucide-react";
import { Product } from "../../types";
import { formatINR } from "../../lib/api";
import { EditorialImage } from "../ui/EditorialImage";

interface ProductCardProps {
  product: Product;
  onAddToBag: (product: Product) => void;
  onToggleWishlist: (product: Product) => void;
  onAudit: (product: Product) => void;
  onTryOn3D: (product: Product) => void;
  onCompare?: (product: Product) => void;
  onOpenDetail?: (product: Product) => void;
  isSaved?: boolean;
  isCompared?: boolean;
}

export const ProductCard: React.FC<ProductCardProps> = ({
  product,
  onAddToBag,
  onToggleWishlist,
  onAudit,
  onTryOn3D,
  onCompare,
  onOpenDetail,
  isSaved = false,
  isCompared = false,
}) => {
  const displayPrice = product.discounted_price_amount ?? product.price_amount;
  const hasDiscount =
    product.discounted_price_amount !== null &&
    product.price_amount !== null &&
    product.discounted_price_amount < product.price_amount;

  return (
    <article className="editorial-card group flex flex-col">
      <div
        className={`relative overflow-hidden ${onOpenDetail ? "cursor-pointer" : ""}`}
        onClick={() => onOpenDetail?.(product)}
      >
        <EditorialImage
          title={product.title}
          category={product.category}
          swatchHex={product.swatch_hex || "#6B705C"}
          accentHex={product.accent_hex || "#E6E0D6"}
          imageUrl={product.images?.[0]}
        />
        <div className="absolute top-2.5 left-2.5 flex flex-col gap-1">
          {product.is_sample_data ? (
            <span className="px-2 py-0.5 text-[10px] tracking-[0.12em] uppercase bg-charcoal/85 text-cream">
              Sample Seed
            </span>
          ) : (
            <span className="px-2 py-0.5 text-[10px] tracking-[0.12em] uppercase bg-olive text-cream">
              {product.verification_status}
            </span>
          )}
        </div>
        <button
          onClick={(e) => {
            e.stopPropagation();
            onToggleWishlist(product);
          }}
          aria-label="Toggle wishlist"
          className="absolute bottom-2.5 right-2.5 w-8 h-8 rounded-full bg-white/90 border border-stone flex items-center justify-center hover:border-charcoal transition-colors"
        >
          <Heart className={`w-4 h-4 ${isSaved ? "fill-olive text-olive" : "text-charcoal"}`} />
        </button>
      </div>

      <div className="p-4 flex flex-col flex-1">
        <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark font-medium">
          {product.brand || "Unbranded"} · {product.gender}
        </p>
        <h3
          onClick={() => onOpenDetail?.(product)}
          className={`mt-1 font-display text-xl leading-snug text-charcoal line-clamp-2 ${onOpenDetail ? "cursor-pointer hover:text-olive-dark" : ""}`}
        >
          {product.title}
        </h3>
        <p className="mt-1 text-xs text-charcoal/60">
          {product.materials.length ? product.materials.join(" · ") : "Material unknown"}
        </p>

        {product.why_recommended && (
          <p className="mt-2 text-[11px] bg-olive-soft/70 text-olive-dark px-2.5 py-1.5 border-l-2 border-olive">
            {product.why_recommended}
          </p>
        )}

        <div className="mt-auto pt-3 flex items-baseline gap-2">
          <span className="text-sm font-semibold text-charcoal">{formatINR(displayPrice)}</span>
          {hasDiscount && (
            <span className="text-xs text-charcoal/45 line-through">{formatINR(product.price_amount)}</span>
          )}
          <span className="ml-auto text-[11px] text-charcoal/60">
            {product.rating > 0 ? `★ ${product.rating.toFixed(1)}` : "New"}
          </span>
        </div>

        <div className="mt-3 grid grid-cols-3 gap-1.5">
          <button
            onClick={() => onAddToBag(product)}
            disabled={product.is_purchasable === false || product.is_sample_data}
            className="flex items-center justify-center gap-1 py-2 text-[10px] uppercase tracking-[0.1em] bg-charcoal text-cream hover:bg-olive-dark transition-colors disabled:bg-stone disabled:text-charcoal/50 disabled:cursor-not-allowed"
          >
            <ShoppingBag className="w-3 h-3" /> {product.is_purchasable === false || product.is_sample_data ? "Unavailable" : "Bag"}
          </button>
          <button
            onClick={() => onAudit(product)}
            className="flex items-center justify-center gap-1 py-2 text-[10px] uppercase tracking-[0.1em] border border-stone hover:border-olive text-charcoal transition-colors"
          >
            <Leaf className="w-3 h-3 text-olive" /> Audit
          </button>
          <button
            onClick={() => onTryOn3D(product)}
            className="flex items-center justify-center gap-1 py-2 text-[10px] uppercase tracking-[0.1em] border border-stone hover:border-charcoal text-charcoal transition-colors"
          >
            <Sparkles className="w-3 h-3" /> 3D
          </button>
        </div>
        {onCompare && (
          <button
            onClick={() => onCompare(product)}
            className={`mt-1.5 py-1 text-[10px] uppercase tracking-[0.12em] border transition-colors ${
              isCompared
                ? "border-olive bg-olive-soft text-olive-dark font-medium"
                : "border-transparent text-charcoal/55 hover:text-charcoal"
            }`}
          >
            {isCompared ? "✓ Added to Compare" : "+ Compare"}
          </button>
        )}
      </div>
    </article>
  );
};
