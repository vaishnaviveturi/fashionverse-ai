import React, { useState } from "react";
import { Camera, Send, Sparkles } from "lucide-react";
import { apiFetch, formatINR, resolveMediaUrl } from "../lib/api";
import { OutfitSuggestion, Product } from "../types";
import { EditorialImage } from "../components/ui/EditorialImage";

interface StylistViewProps {
  onAddToBag: (p: Product) => void;
  onAudit: (p: Product) => void;
}

const SAMPLE_PROMPTS = [
  "I need a pastel traditional-modern wedding outfit with minimal jewellery under ₹5,000.",
  "Minimalist breathable summer office look under ₹4,500 in cream and olive.",
  "College streetwear casual outfit for warm weather under ₹3,500.",
];

export const StylistView: React.FC<StylistViewProps> = ({ onAddToBag, onAudit }) => {
  const [input, setInput] = useState(SAMPLE_PROMPTS[0]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reply, setReply] = useState<string | null>(null);
  const [engine, setEngine] = useState<string>("");
  const [outfits, setOutfits] = useState<OutfitSuggestion[]>([]);
  const [visualizingKey, setVisualizingKey] = useState<string | null>(null);
  const [outfitImages, setOutfitImages] = useState<Record<string, { url?: string; note: string; cached?: boolean }>>({});

  const handleSubmit = async (e?: React.FormEvent, customPrompt?: string) => {
    e?.preventDefault();
    const message = (customPrompt ?? input).trim();
    if (!message) return;
    setLoading(true);
    setError(null);
    setOutfitImages({});
    try {
      const res = await apiFetch<{
        reply: string;
        engine_used: string;
        outfits: OutfitSuggestion[];
      }>("/stylist/chat", {
        method: "POST",
        body: JSON.stringify({ message }),
      });
      setReply(res.reply);
      setEngine(res.engine_used);
      setOutfits(res.outfits);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleVisualize = async (outfit: OutfitSuggestion) => {
    setVisualizingKey(outfit.outfit_name);
    try {
      const genders = outfit.pieces.map((p) => p.gender);
      const inferredGender = genders.includes("women") ? "women" : genders.includes("men") ? "men" : "unisex";
      const lowPrompt = `${outfit.outfit_name} ${input}`.toLowerCase();
      const inferredOccasion = lowPrompt.includes("wedding")
        ? "wedding"
        : lowPrompt.includes("office") || lowPrompt.includes("interview") || lowPrompt.includes("formal")
          ? "office"
          : lowPrompt.includes("party")
            ? "party"
            : lowPrompt.includes("festival") || lowPrompt.includes("traditional")
              ? "festival"
              : "casual";
      const res = await apiFetch<{ ok: boolean; image_url: string | null; note: string; error?: string; cached?: boolean }>(
        "/creator/visualize",
        {
          method: "POST",
          body: JSON.stringify({
            occasion: inferredOccasion,
            style: lowPrompt.includes("minimal") ? "minimalist" : lowPrompt.includes("street") ? "streetwear" : "indo-western",
            season: lowPrompt.includes("winter") ? "winter" : lowPrompt.includes("monsoon") ? "monsoon" : "summer",
            gender: inferredGender,
            colours: outfit.colour_palette,
            garment_descriptions: outfit.pieces.map((p) => `${p.title} (${p.colours.join("/")}, ${p.materials.join("/")})`),
            notes: input,
          }),
        }
      );
      setOutfitImages((prev) => ({
        ...prev,
        [outfit.outfit_name]: {
          url: resolveMediaUrl(res.image_url),
          note: res.error || res.note,
          cached: res.cached,
        },
      }));
    } catch (err) {
      setOutfitImages((prev) => ({
        ...prev,
        [outfit.outfit_name]: { note: (err as Error).message },
      }));
    } finally {
      setVisualizingKey(null);
    }
  };

  return (
    <section className="space-y-8">
      <div className="border-b border-stone pb-6">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">AI Personal Fashion Stylist</p>
        <h2 className="font-display text-3xl sm:text-4xl md:text-5xl mt-1">Dress With Intention</h2>
        <p className="text-sm text-charcoal/70 mt-2 max-w-2xl">
          Describe your occasion, aesthetic, preferred colours, and budget. Click <strong>Visualize on Model</strong> only on looks you love to save AI image credits.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="bg-white border border-stone p-4 sm:p-5 space-y-4">
        <textarea
          rows={3}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Tell your stylist about the occasion, colours, comfort needs, and budget..."
          className="input-editorial resize-none"
        />
        <div className="flex flex-col sm:flex-row flex-wrap gap-2 items-stretch sm:items-center justify-between">
          <div className="flex flex-wrap gap-2">
            {SAMPLE_PROMPTS.map((sp) => (
              <button
                key={sp}
                type="button"
                onClick={() => {
                  setInput(sp);
                  void handleSubmit(undefined, sp);
                }}
                className="text-[11px] px-3 py-1.5 border border-stone bg-ivory hover:border-olive transition-colors text-left"
              >
                {sp.slice(0, 42)}…
              </button>
            ))}
          </div>
          <button type="submit" disabled={loading} className="btn-primary">
            <Send className="w-3.5 h-3.5" /> {loading ? "Styling…" : "Get Styled"}
          </button>
        </div>
        {error && <p className="text-xs text-red-700">{error}</p>}
      </form>

      {reply && (
        <div className="bg-olive-soft/70 border-l-2 border-olive p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
            <span className="text-[11px] uppercase tracking-[0.16em] text-olive-dark font-medium flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" /> Stylist Notes
            </span>
            <span className="text-[10px] uppercase tracking-[0.12em] text-charcoal/60 border border-stone bg-white px-2 py-0.5">
              Engine: {engine}
            </span>
          </div>
          <p className="text-sm text-charcoal leading-relaxed">{reply}</p>
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-6">
        {outfits.map((outfit) => {
          const vis = outfitImages[outfit.outfit_name];
          return (
            <div key={outfit.outfit_name} className="editorial-card p-5 flex flex-col gap-4">
              <div>
                <span
                  className={`text-[10px] uppercase tracking-[0.14em] px-2 py-0.5 ${
                    outfit.within_budget ? "bg-olive text-cream" : "bg-sand text-charcoal"
                  }`}
                >
                  {outfit.within_budget ? "Within Budget" : "Slightly Above Target"}
                </span>
                <h3 className="font-display text-2xl mt-2">{outfit.outfit_name}</h3>
                <p className="text-xs text-charcoal/70 mt-1">{outfit.styling_explanation}</p>
              </div>

              {vis?.url ? (
                <div className="relative border border-stone bg-ivory overflow-hidden">
                  <img
                    src={vis.url}
                    alt={outfit.outfit_name}
                    className="w-full aspect-[2/3] object-cover object-top"
                  />
                  <span className="absolute top-2 left-2 px-2 py-0.5 text-[9px] uppercase tracking-[0.12em] bg-charcoal/85 text-cream">
                    AI Model Preview{vis.cached ? " · Cached" : ""}
                  </span>
                </div>
              ) : (
                <div className="space-y-2">
                  <button
                    onClick={() => void handleVisualize(outfit)}
                    disabled={visualizingKey === outfit.outfit_name}
                    className="btn-secondary w-full !py-2 !text-[10px]"
                  >
                    <Camera className="w-3.5 h-3.5 text-olive" />
                    {visualizingKey === outfit.outfit_name ? "Generating Model…" : "Visualize on Model"}
                  </button>
                  {vis?.note && <p className="text-[11px] text-charcoal/65">{vis.note}</p>}
                </div>
              )}

              <div className="space-y-2.5">
                {outfit.pieces.map((pc) => (
                  <div key={pc.id} className="flex gap-3 border border-stone p-2 bg-cream/60 items-center">
                    <div className="w-14 shrink-0">
                      <EditorialImage
                        title={pc.title}
                        category={pc.category}
                        swatchHex={pc.swatch_hex}
                        accentHex={pc.accent_hex}
                        imageUrl={pc.images?.[0]}
                        compact
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-medium truncate">{pc.title}</p>
                      <p className="text-[11px] text-charcoal/60">
                        {formatINR(pc.discounted_price_amount ?? pc.price_amount)} · {pc.materials[0] || "—"}
                      </p>
                      <div className="flex gap-2 mt-1">
                        <button
                          onClick={() => onAddToBag(pc)}
                          className="text-[10px] uppercase tracking-[0.1em] underline hover:text-olive-dark"
                        >
                          Add
                        </button>
                        <button
                          onClick={() => onAudit(pc)}
                          className="text-[10px] uppercase tracking-[0.1em] underline text-olive-dark"
                        >
                          Audit
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              <div className="mt-auto pt-3 border-t border-stone text-xs flex justify-between">
                <span className="text-charcoal/60">Sample catalog total</span>
                <span className="font-semibold">{formatINR(outfit.estimated_verified_total_inr)}</span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};
