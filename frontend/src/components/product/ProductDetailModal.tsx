import React, { useEffect, useState } from "react";
import { ExternalLink, Heart, Leaf, ShoppingBag, Sparkles, Star, X } from "lucide-react";
import { Product } from "../../types";
import { apiFetch, formatINR, getToken } from "../../lib/api";
import { EditorialImage } from "../ui/EditorialImage";

interface ProductDetailModalProps {
  product: Product | null;
  isSaved: boolean;
  onClose: () => void;
  onAddToBag: (product: Product, size: string) => void;
  onToggleWishlist: (product: Product) => void;
  onAudit: (product: Product) => void;
  onTryOn3D: (product: Product) => void;
}

export const ProductDetailModal: React.FC<ProductDetailModalProps> = ({
  product,
  isSaved,
  onClose,
  onAddToBag,
  onToggleWishlist,
  onAudit,
  onTryOn3D,
}) => {
  const [selectedSize, setSelectedSize] = useState<string>("");
  const [reviews, setReviews] = useState<{ id: string; user_name: string; rating: number; comment: string; verified_purchase: number; created_at: string }[]>([]);
  const [revRating, setRevRating] = useState(5);
  const [revComment, setRevComment] = useState("");
  const [revMsg, setRevMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!product) return;
    setRevMsg(null);
    void apiFetch<{ items: { id: string; user_name: string; rating: number; comment: string; verified_purchase: number; created_at: string }[] }>(
      `/catalog/products/${product.id}/reviews`
    ).then((r) => setReviews(r.items)).catch(() => setReviews([]));
  }, [product?.id]);

  const submitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!product) return;
    if (!getToken()) {
      setRevMsg("Sign in to post a review.");
      return;
    }
    try {
      const added = await apiFetch<{ id: string; user_name: string; rating: number; comment: string; verified_purchase: boolean; created_at: string }>(
        `/catalog/products/${product.id}/reviews`,
        { method: "POST", body: JSON.stringify({ rating: revRating, comment: revComment }) }
      );
      setReviews((prev) => [{ ...added, verified_purchase: added.verified_purchase ? 1 : 0 }, ...prev]);
      setRevComment("");
      setRevMsg("Review saved.");
    } catch (err) {
      setRevMsg((err as Error).message);
    }
  };

  if (!product) return null;

  const activeSize = selectedSize && product.sizes.includes(selectedSize)
    ? selectedSize
    : (product.sizes[0] || "One Size");
  const displayPrice = product.discounted_price_amount ?? product.price_amount;

  return (
    <div className="fixed inset-0 z-50 bg-charcoal/55 backdrop-blur-[1px] flex items-center justify-center p-4">
      <div className="bg-cream border border-stone w-full max-w-4xl max-h-[90vh] overflow-y-auto grid md:grid-cols-2 relative">
        <button
          onClick={onClose}
          aria-label="Close product details"
          className="absolute top-4 right-4 z-10 w-8 h-8 bg-white/90 border border-stone flex items-center justify-center hover:border-charcoal"
        >
          <X className="w-4 h-4" />
        </button>

        <div className="bg-ivory md:sticky md:top-0 md:self-start md:max-h-[82vh] overflow-hidden flex items-center justify-center">
          <div className="w-full max-w-md md:max-w-none">
            <EditorialImage
              title={product.title}
              category={product.category}
              swatchHex={product.swatch_hex || "#6B705C"}
              accentHex={product.accent_hex || "#E6E0D6"}
              imageUrl={product.images?.[0]}
            />
          </div>
        </div>

        <div className="p-6 md:p-8 flex flex-col gap-4">
          <div>
            <div className="flex flex-wrap gap-2 items-center mb-2">
              <span className="px-2 py-0.5 text-[10px] uppercase tracking-[0.14em] bg-charcoal text-cream">
                {product.verification_status}
              </span>
              <span className="text-[10px] uppercase tracking-[0.16em] text-olive-dark font-medium">
                {product.brand || "Unbranded"} · {product.gender}
              </span>
            </div>
            <h3 className="font-display text-3xl leading-tight">{product.title}</h3>
            <p className="text-lg font-semibold mt-2">
              {formatINR(displayPrice)}
              {product.discounted_price_amount !== null && product.price_amount !== null && (
                <span className="text-sm font-normal text-charcoal/45 line-through ml-2">
                  {formatINR(product.price_amount)}
                </span>
              )}
            </p>
          </div>

          <p className="text-xs text-charcoal/75 leading-relaxed">
            {product.description || "No detailed description provided."}
          </p>

          {product.sizes.length > 0 && (
            <div>
              <p className="text-[10px] uppercase tracking-[0.16em] text-charcoal/65 mb-2">Select Size</p>
              <div className="flex flex-wrap gap-2">
                {product.sizes.map((s) => (
                  <button
                    key={s}
                    onClick={() => setSelectedSize(s)}
                    className={`px-3 py-1.5 text-xs border transition-colors ${
                      activeSize === s
                        ? "bg-charcoal text-cream border-charcoal"
                        : "bg-white border-stone hover:border-charcoal"
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 text-xs border-y border-stone py-3">
            <div>
              <span className="text-[10px] uppercase tracking-[0.12em] text-charcoal/55 block">Materials</span>
              <span>{product.materials.join(", ") || "Unknown"}</span>
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-[0.12em] text-charcoal/55 block">Colours</span>
              <span>{product.colours.join(", ") || "Unknown"}</span>
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-[0.12em] text-charcoal/55 block">Merchant</span>
              <span>{product.merchant || "Sample Catalog"}</span>
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-[0.12em] text-charcoal/55 block">Certifications</span>
              <span>{product.certifications.join(", ") || "None disclosed"}</span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 mt-auto">
            <button onClick={() => onAddToBag(product, activeSize)} className="btn-primary col-span-2">
              <ShoppingBag className="w-4 h-4" /> Add to Bag ({activeSize})
            </button>
            <button onClick={() => onAudit(product)} className="btn-secondary">
              <Leaf className="w-3.5 h-3.5 text-olive" /> Sustainability
            </button>
            <button onClick={() => onTryOn3D(product)} className="btn-secondary">
              <Sparkles className="w-3.5 h-3.5" /> Try in 3D
            </button>
            <button onClick={() => onToggleWishlist(product)} className="btn-secondary">
              <Heart className={`w-3.5 h-3.5 ${isSaved ? "fill-olive text-olive" : ""}`} />
              {isSaved ? "Saved" : "Wishlist"}
            </button>
            {product.source_url ? (
              <a
                href={product.source_url}
                target="_blank"
                rel="noreferrer"
                className="btn-secondary"
              >
                <ExternalLink className="w-3.5 h-3.5" /> Source
              </a>
            ) : (
              <div className="border border-stone/60 bg-ivory flex items-center justify-center text-[10px] uppercase tracking-[0.12em] text-charcoal/50">
                Sample Seed Item
              </div>
            )}
          </div>

          <p className="text-[10px] text-charcoal/50">
            Provenance: <code>{JSON.stringify(product.provenance)}</code>
          </p>

          <div className="pt-3 border-t border-stone space-y-2.5">
            <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark font-medium flex items-center gap-1">
              <Star className="w-3 h-3" /> Customer Reviews ({reviews.length})
            </p>
            <form onSubmit={submitReview} className="space-y-2">
              <div className="flex gap-2">
                <select value={revRating} onChange={(e) => setRevRating(Number(e.target.value))} className="input-editorial !w-24 !py-1.5 !text-xs">
                  {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} ★</option>)}
                </select>
                <input value={revComment} onChange={(e) => setRevComment(e.target.value)} placeholder="Write a quick review…" className="input-editorial !py-1.5 !text-xs" />
                <button type="submit" className="btn-secondary !py-1.5 !px-3 !text-[10px]">Post</button>
              </div>
              {revMsg && <p className="text-[11px] text-olive-dark">{revMsg}</p>}
            </form>
            <div className="space-y-1.5 max-h-32 overflow-y-auto text-xs">
              {reviews.map((rv) => (
                <div key={rv.id} className="border border-stone/70 bg-ivory/60 p-2">
                  <div className="flex justify-between text-[10px] text-charcoal/65">
                    <strong>{rv.user_name} {rv.verified_purchase ? "· Verified Order" : ""}</strong>
                    <span>{"★".repeat(rv.rating)}</span>
                  </div>
                  {rv.comment && <p className="mt-0.5 text-charcoal/80">{rv.comment}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
