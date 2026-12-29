import React, { useEffect, useState } from "react";
import { AlertCircle, History, RefreshCw, Sparkles, User, Wand2 } from "lucide-react";
import { apiFetch, formatINR, getToken, resolveMediaUrl } from "../lib/api";
import { GeneratedOutfitConcept, PersonaSpec, Product } from "../types";

interface CreatorViewProps {
  onAddToBag: (p: Product) => void;
  onAudit: (p: Product) => void;
}

export const CreatorView: React.FC<CreatorViewProps> = ({ onAddToBag, onAudit }) => {
  const [occasion, setOccasion] = useState("wedding");
  const [style, setStyle] = useState("indo-western");
  const [season, setSeason] = useState("summer");
  const [gender, setGender] = useState("women");
  const [budget, setBudget] = useState(5000);
  const [colours, setColours] = useState("Cream, Pastel Sage, Warm Gold");
  const [notes, setNotes] = useState("");
  const [renderImage, setRenderImage] = useState(true);
  const [persona, setPersona] = useState<PersonaSpec>({
    body_type: "average",
    skin_tone: "warm medium",
    hair_style: "long dark wavy",
    model_persona: "South Asian",
    age_group: "mid-20s",
    accessories: "minimal pearl earrings and delicate gold pendant",
  });
  const [iteration, setIteration] = useState("");
  const [concept, setConcept] = useState<GeneratedOutfitConcept | null>(null);
  const [savedOutfits, setSavedOutfits] = useState<GeneratedOutfitConcept[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = async () => {
    if (!getToken()) return;
    try {
      const res = await apiFetch<{ items: GeneratedOutfitConcept[] }>("/creator/history");
      setSavedOutfits(res.items || []);
    } catch {
      // ignore unauthenticated or empty history
    }
  };

  useEffect(() => {
    void loadHistory();
  }, []);

  const handleGenerate = async (forceRegenerate = false) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<GeneratedOutfitConcept>("/creator/generate", {
        method: "POST",
        body: JSON.stringify({
          occasion,
          style,
          season,
          gender,
          budget_inr: budget,
          preferred_colours: colours.split(",").map((c) => c.trim()).filter(Boolean),
          notes,
          persona,
          render_image: renderImage,
          force_regenerate: forceRegenerate,
        }),
      });
      setConcept(res);
      void loadHistory();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleIterate = async (instructionText?: string) => {
    if (!concept) return;
    const text = (instructionText ?? iteration).trim();
    if (!text) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<GeneratedOutfitConcept>("/creator/iterate", {
        method: "POST",
        body: JSON.stringify({
          outfit_id: concept.id,
          instruction: text,
          current_outfit: concept,
          regenerate_image: renderImage,
        }),
      });
      setConcept(res);
      setIteration("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const resolvedImg = resolveMediaUrl(concept?.concept_image_url);

  return (
    <section className="space-y-8">
      <div className="border-b border-stone pb-6">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Generative AI Outfit Creator</p>
        <h2 className="font-display text-3xl sm:text-4xl md:text-5xl mt-1">Full-Body Model & Outfit Studio</h2>
        <p className="text-sm text-charcoal/70 mt-2 max-w-2xl">
          Describe your outfit request and customize your model persona. We generate a complete full-body AI fashion photograph matched to your request and pair every garment slot with catalog matches.
        </p>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Controls Column */}
        <div className="lg:col-span-4 fv-layer-panel p-5 sm:p-6 space-y-4">
          <h3 className="font-display text-2xl">Outfit Request</h3>
          <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
            Custom Request (Exact Look)
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., draped cape kurta with zari border, nude block heels, outdoor daytime look"
              className="input-editorial mt-1.5 resize-none normal-case tracking-normal"
            />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
              Occasion
              <select value={occasion} onChange={(e) => setOccasion(e.target.value)} className="input-editorial mt-1.5">
                <option value="wedding">Wedding</option>
                <option value="reception">Reception</option>
                <option value="festival">Festival</option>
                <option value="office">Office / Interview</option>
                <option value="college">College / Casual</option>
                <option value="party">Party / Birthday</option>
                <option value="date">Date Night</option>
                <option value="vacation">Vacation</option>
              </select>
            </label>
            <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
              Style
              <select value={style} onChange={(e) => setStyle(e.target.value)} className="input-editorial mt-1.5">
                <option value="minimalist">Minimalist</option>
                <option value="indo-western">Indo-Western</option>
                <option value="korean fashion">Korean Fashion</option>
                <option value="streetwear">Streetwear</option>
                <option value="traditional">Traditional</option>
                <option value="bohemian">Bohemian</option>
                <option value="luxury">Luxury Editorial</option>
              </select>
            </label>
            <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
              Season
              <select value={season} onChange={(e) => setSeason(e.target.value)} className="input-editorial mt-1.5">
                <option value="summer">Summer</option>
                <option value="monsoon">Monsoon</option>
                <option value="winter">Winter</option>
              </select>
            </label>
            <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
              Model / Fit
              <select value={gender} onChange={(e) => setGender(e.target.value)} className="input-editorial mt-1.5">
                <option value="women">Women</option>
                <option value="men">Men</option>
                <option value="unisex">Unisex</option>
              </select>
            </label>
          </div>

          <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
            Colour Palette
            <input value={colours} onChange={(e) => setColours(e.target.value)} className="input-editorial mt-1.5 normal-case tracking-normal" />
          </label>

          <label className="block text-xs uppercase tracking-[0.14em] text-charcoal/70">
            Target Budget (INR): ₹{budget.toLocaleString("en-IN")}
            <input
              type="range"
              min={1500}
              max={25000}
              step={500}
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
              className="w-full mt-2 accent-olive"
            />
          </label>

          {/* Persona Section */}
          <div className="pt-4 border-t border-stone space-y-3">
            <p className="text-xs uppercase tracking-[0.14em] text-olive-dark font-medium flex items-center gap-1.5">
              <User className="w-3.5 h-3.5" /> Model Persona
            </p>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-[11px] text-charcoal/70">
                Body Type
                <select
                  value={persona.body_type}
                  onChange={(e) => setPersona({ ...persona, body_type: e.target.value })}
                  className="input-editorial mt-1 !py-2"
                >
                  <option value="petite">Petite</option>
                  <option value="slim">Slim</option>
                  <option value="athletic">Athletic</option>
                  <option value="average">Average</option>
                  <option value="curvy">Curvy</option>
                  <option value="plus_size">Plus Size</option>
                  <option value="tall">Tall</option>
                </select>
              </label>
              <label className="text-[11px] text-charcoal/70">
                Age Vibe
                <select
                  value={persona.age_group}
                  onChange={(e) => setPersona({ ...persona, age_group: e.target.value })}
                  className="input-editorial mt-1 !py-2"
                >
                  <option value="early-20s">Early 20s</option>
                  <option value="mid-20s">Mid 20s</option>
                  <option value="30s">30s</option>
                  <option value="40s">40s</option>
                </select>
              </label>
              <label className="text-[11px] text-charcoal/70">
                Region / Look
                <input
                  value={persona.model_persona}
                  onChange={(e) => setPersona({ ...persona, model_persona: e.target.value })}
                  className="input-editorial mt-1 !py-2"
                  placeholder="South Asian"
                />
              </label>
              <label className="text-[11px] text-charcoal/70">
                Skin Tone
                <select
                  value={persona.skin_tone}
                  onChange={(e) => setPersona({ ...persona, skin_tone: e.target.value })}
                  className="input-editorial mt-1 !py-2"
                >
                  <option value="fair">Fair</option>
                  <option value="light warm">Light Warm</option>
                  <option value="warm medium">Warm Medium</option>
                  <option value="wheatish olive">Wheatish Olive</option>
                  <option value="tan golden">Tan Golden</option>
                  <option value="deep rich brown">Deep Rich Brown</option>
                </select>
              </label>
            </div>
            <label className="block text-[11px] text-charcoal/70">
              Hair Style
              <input
                value={persona.hair_style}
                onChange={(e) => setPersona({ ...persona, hair_style: e.target.value })}
                className="input-editorial mt-1 !py-2"
                placeholder="e.g., shoulder-length wavy / short fade"
              />
            </label>
            <label className="block text-[11px] text-charcoal/70">
              Accessories
              <input
                value={persona.accessories}
                onChange={(e) => setPersona({ ...persona, accessories: e.target.value })}
                className="input-editorial mt-1 !py-2"
                placeholder="e.g., minimal gold hoops, watch, clutch"
              />
            </label>
          </div>

          <label className="flex items-center gap-2 text-xs text-charcoal/75 pt-1">
            <input
              type="checkbox"
              checked={renderImage}
              onChange={(e) => setRenderImage(e.target.checked)}
              className="accent-olive"
            />
            Generate full-body AI model image (uses cache when identical to save credits)
          </label>

          <button onClick={() => void handleGenerate(false)} disabled={loading} className="btn-primary w-full">
            <Wand2 className="w-4 h-4" /> {loading ? "Generating Full-Body Look…" : "Generate Model & Outfit"}
          </button>
          {error && <p className="text-xs text-red-700">{error}</p>}
        </div>

        {/* Result Column */}
        <div className="lg:col-span-8 space-y-6">
          {!concept ? (
            <div className="fv-neumorphic p-10 sm:p-14 text-center text-charcoal/60">
              <Sparkles className="w-8 h-8 mx-auto text-olive mb-3" />
              <p className="font-display text-2xl text-charcoal">Your Full-Body Fashion Preview Awaits</p>
              <p className="text-sm mt-1 max-w-md mx-auto">
                Customize the outfit request and model persona on the left, then generate a realistic full-body look paired with closest catalog matches.
              </p>
            </div>
          ) : (
            <div className="fv-layer-panel p-5 sm:p-6 space-y-6">
              <div className="grid md:grid-cols-12 gap-5 border-b border-stone pb-5">
                {/* Full-body generated model image */}
                <div className="md:col-span-5 space-y-2">
                  {resolvedImg ? (
                    <div className="relative border border-stone bg-ivory overflow-hidden">
                      <img
                        src={resolvedImg}
                        alt={concept.title}
                        className="w-full aspect-[2/3] object-cover object-top"
                      />
                      <span className="absolute top-2.5 left-2.5 px-2 py-0.5 text-[9px] uppercase tracking-[0.14em] bg-charcoal/85 text-cream">
                        AI Generated · {concept.image_cached ? "Cached" : concept.image_provider || "Live"}
                      </span>
                    </div>
                  ) : (
                    <div className="aspect-[2/3] border border-dashed border-stone bg-ivory p-5 flex flex-col items-center justify-center text-center gap-2">
                      <AlertCircle className="w-7 h-7 text-olive" />
                      <p className="text-xs font-medium text-charcoal">No generated image returned</p>
                      <p className="text-[11px] text-charcoal/65">{concept.image_error || concept.image_note}</p>
                    </div>
                  )}
                  <button
                    onClick={() => void handleGenerate(true)}
                    disabled={loading}
                    className="btn-secondary w-full !py-2 !text-[10px]"
                  >
                    <RefreshCw className="w-3 h-3" /> Regenerate New Pose / Seed
                  </button>
                </div>

                {/* Concept metadata & prompt transparency */}
                <div className="md:col-span-7 flex flex-col justify-between gap-4">
                  <div className="space-y-2">
                    <span className="px-2 py-0.5 text-[10px] uppercase tracking-[0.14em] bg-charcoal text-cream inline-block">
                      AI-Generated Outfit Concept — Not a Real Product
                    </span>
                    <h3 className="font-display text-3xl leading-tight">{concept.title}</h3>
                    <p className="text-sm text-charcoal/75">{concept.rationale}</p>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs border-y border-stone py-3">
                    <div>
                      <p className="text-charcoal/55 uppercase tracking-[0.1em] text-[10px]">Estimated Concept Budget</p>
                      <p className="text-lg font-semibold mt-0.5">{formatINR(concept.estimated_budget_inr)}</p>
                    </div>
                    <div>
                      <p className="text-charcoal/55 uppercase tracking-[0.1em] text-[10px]">Matched Catalog Total</p>
                      <p className="text-lg font-semibold text-olive-dark mt-0.5">{formatINR(concept.matched_catalog_total_inr)}</p>
                    </div>
                  </div>

                  <p className="text-[11px] bg-ivory border border-stone p-3 text-charcoal/75">
                    {concept.image_note}
                  </p>

                  <details className="text-[11px] text-charcoal/65 border border-stone p-2.5 bg-cream/60">
                    <summary className="cursor-pointer uppercase tracking-[0.12em] font-medium">
                      View Prompt Sent to Image Model
                    </summary>
                    <p className="mt-2 leading-relaxed">{concept.prompt_text}</p>
                  </details>
                </div>
              </div>

              {/* Components & catalog match */}
              <div className="space-y-3">
                {concept.components.map((comp) => (
                  <div key={comp.slot_name} className="grid md:grid-cols-2 gap-4 border border-stone p-4 bg-cream/40">
                    <div>
                      <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark">
                        AI Concept Slot · {comp.slot_name.replace("_", " ")}
                      </p>
                      <p className="text-sm font-medium mt-1">{comp.concept_description}</p>
                      <p className="text-xs text-charcoal/60 mt-1">
                        Colour: {comp.target_colour} · Est. {formatINR(comp.estimated_price_inr)}
                      </p>
                    </div>
                    {comp.matched_product ? (
                      <div className="md:border-l md:pl-4 border-stone flex flex-col justify-between">
                        <div>
                          <span className="text-[10px] uppercase tracking-[0.14em] text-charcoal/60">
                            Closest Sample Catalog Match ({Math.round((comp.matched_product.match_score || 0) * 100)}%)
                          </span>
                          <p className="text-sm font-medium mt-0.5">{comp.matched_product.title}</p>
                          <p className="text-xs text-charcoal/65">
                            {formatINR(comp.matched_product.discounted_price_amount ?? comp.matched_product.price_amount)} · {comp.matched_product.brand}
                          </p>
                        </div>
                        <div className="flex gap-3 mt-2">
                          <button onClick={() => onAddToBag(comp.matched_product!)} className="text-[11px] uppercase tracking-[0.12em] underline">
                            Add to Bag
                          </button>
                          <button onClick={() => onAudit(comp.matched_product!)} className="text-[11px] uppercase tracking-[0.12em] underline text-olive-dark">
                            Sustainability Report
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="md:border-l md:pl-4 border-stone text-xs text-charcoal/55 flex items-center">
                        No exact catalog match yet — original AI concept retained.
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {/* Iterative editing */}
              <div className="pt-4 border-t border-stone space-y-3">
                <p className="text-[11px] uppercase tracking-[0.16em] text-charcoal/70">Iterative Slot & Style Refinement</p>
                <div className="flex flex-wrap gap-2">
                  {["Make it darker", "Make it more affordable", "Make it more traditional", "Swap footwear"].map((q) => (
                    <button key={q} onClick={() => void handleIterate(q)} disabled={loading} className="btn-secondary !py-1.5 !px-3 !text-[10px]">
                      <RefreshCw className="w-3 h-3" /> {q}
                    </button>
                  ))}
                </div>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    value={iteration}
                    onChange={(e) => setIteration(e.target.value)}
                    placeholder="e.g., Change the top to ivory silk with statement earrings..."
                    className="input-editorial"
                  />
                  <button onClick={() => void handleIterate()} disabled={loading} className="btn-primary shrink-0">
                    Refine & Update
                  </button>
                </div>
              </div>
            </div>
          )}

          {savedOutfits.length > 0 && (
            <div className="fv-neumorphic p-5 space-y-3">
              <p className="text-xs uppercase tracking-[0.16em] text-olive-dark flex items-center gap-1.5 font-medium">
                <History className="w-3.5 h-3.5" /> Your Saved AI Outfits ({savedOutfits.length})
              </p>
              <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-3">
                {savedOutfits.slice(0, 6).map((item) => {
                  const thumb = resolveMediaUrl(item.concept_image_url);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setConcept(item)}
                      className="text-left border border-stone bg-surface/80 p-2.5 hover:border-olive transition-colors flex gap-2.5 items-center"
                    >
                      {thumb ? (
                        <img src={thumb} alt={item.title} className="w-12 h-16 object-cover object-top border border-stone shrink-0" />
                      ) : (
                        <div className="w-12 h-16 fv-neumorphic-inset flex items-center justify-center shrink-0">
                          <Sparkles className="w-4 h-4 text-olive/60" />
                        </div>
                      )}
                      <div className="min-w-0">
                        <p className="text-xs font-medium truncate">{item.title}</p>
                        <p className="text-[10px] text-charcoal/60 capitalize mt-0.5">{item.occasion} · {item.style}</p>
                        <p className="text-[10px] text-olive-dark mt-0.5">{formatINR(item.estimated_budget_inr)}</p>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
};
