import React, { useState } from "react";
import { Pause, Play, RotateCcw, Shield, Sparkles } from "lucide-react";
import { AvatarConfig, Product } from "../types";
import { ModelAssetMode, RunwayScene } from "../components/studio3d/RunwayScene";
import { formatINR } from "../lib/api";
import { EditorialImage } from "../components/ui/EditorialImage";

interface StudioViewProps {
  config: AvatarConfig;
  selectedProduct?: Product | null;
  onChange: (next: AvatarConfig) => void;
  onSave?: () => void;
}

export const StudioView: React.FC<StudioViewProps> = ({
  config,
  selectedProduct,
  onChange,
  onSave,
}) => {
  const [preset, setPreset] = useState<"front" | "side" | "back" | "free">("front");
  const [modelMode, setModelMode] = useState<ModelAssetMode>("human");
  const [consentChecked, setConsentChecked] = useState(false);
  const [refPreview, setRefPreview] = useState<string | null>(null);

  const handlePhotoSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !consentChecked) return;
    const reader = new FileReader();
    reader.onload = () => setRefPreview(typeof reader.result === "string" ? reader.result : null);
    reader.readAsDataURL(file);
  };

  return (
    <section className="space-y-8">
      <div className="border-b border-stone pb-6">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Virtual Studio & 3D Human Model</p>
        <h2 className="font-display text-3xl sm:text-4xl md:text-5xl mt-1">360° Interactive Runway</h2>
        <p className="text-sm text-charcoal/70 mt-2 max-w-3xl">
          Powered by real rigged Three.js GLB human assets (<strong>Realistic Human Model</strong> + <strong>Articulated Walk-Cycle Rig</strong>) with 360° rotation, front/side/back views, and live palette tinting.
          <span className="block text-[11px] text-charcoal/55 mt-1">
            Honesty note: Dynamic cloth draping from arbitrary 2D retail photographs onto a walking 3D human mesh is not supported natively in browser WebGL; for exact outfit photorealism, use <strong>Create an Outfit</strong> to generate a full-body AI human model.
          </span>
        </p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-3">
          {/* Asset mode switch */}
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => setModelMode("human")}
              className={`px-4 py-2 text-[11px] uppercase tracking-[0.14em] border transition-colors ${
                modelMode === "human"
                  ? "bg-olive text-cream border-olive"
                  : "bg-white border-stone hover:border-olive"
              }`}
            >
              Realistic Human Model (GLB)
            </button>
            <button
              onClick={() => setModelMode("walk_rig")}
              className={`px-4 py-2 text-[11px] uppercase tracking-[0.14em] border transition-colors ${
                modelMode === "walk_rig"
                  ? "bg-olive text-cream border-olive"
                  : "bg-white border-stone hover:border-olive"
              }`}
            >
              Walk-Cycle Rig (Outfit Tinted)
            </button>
          </div>

          <RunwayScene config={config} cameraPreset={preset} modelMode={modelMode} />

          <div className="flex flex-wrap gap-2 justify-between items-center">
            <div className="flex gap-2">
              {(["front", "side", "back"] as const).map((view) => (
                <button
                  key={view}
                  onClick={() => setPreset(view)}
                  className={`px-4 py-2 text-[11px] uppercase tracking-[0.14em] border transition-colors ${
                    preset === view ? "bg-charcoal text-cream border-charcoal" : "bg-white border-stone hover:border-charcoal"
                  }`}
                >
                  {view}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => onChange({ ...config, runway_walk: !config.runway_walk })}
                className="btn-secondary !py-2"
              >
                {config.runway_walk ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                {config.runway_walk
                  ? modelMode === "human" ? "Pause Motion" : "Pause Walk"
                  : modelMode === "human" ? "Play Motion" : "Start Walk"}
              </button>
              <button
                onClick={() => {
                  setPreset("front");
                  onChange({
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
                }}
                className="btn-secondary !py-2"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reset
              </button>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {/* Active selected outfit card */}
          {selectedProduct ? (
            <div className="fv-layer-panel p-4 space-y-3 border-olive">
              <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark flex items-center gap-1.5 font-medium">
                <Sparkles className="w-3.5 h-3.5" /> Selected Outfit Palette
              </p>
              <div className="flex gap-3 items-center">
                <div className="w-20 shrink-0">
                  <EditorialImage
                    title={selectedProduct.title}
                    category={selectedProduct.category}
                    swatchHex={selectedProduct.swatch_hex}
                    accentHex={selectedProduct.accent_hex}
                    imageUrl={selectedProduct.images?.[0]}
                    compact
                  />
                </div>
                <div className="min-w-0 text-xs">
                  <p className="font-display text-lg leading-tight line-clamp-2">{selectedProduct.title}</p>
                  <p className="text-charcoal/65 mt-0.5">{selectedProduct.brand}</p>
                  <p className="font-semibold mt-1">
                    {formatINR(selectedProduct.discounted_price_amount ?? selectedProduct.price_amount)}
                  </p>
                  <p className="text-[10px] text-charcoal/55 mt-0.5">
                    Colour: {selectedProduct.colours.join(", ") || selectedProduct.swatch_hex}
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="fv-neumorphic-inset p-4 text-xs text-charcoal/65">
              Tap <strong>3D</strong> on any product card to load its photo and apply its colour palette to the runway.
            </div>
          )}

          <div className="fv-layer-panel p-5 space-y-4">
            <h3 className="font-display text-2xl">Customize Twin</h3>
            <label className="block text-xs">
              Height Scale: {config.height_cm} cm
              <input
                type="range" min={145} max={200} value={config.height_cm}
                onChange={(e) => onChange({ ...config, height_cm: Number(e.target.value) })}
                className="w-full accent-olive"
              />
            </label>

            <div className="grid grid-cols-2 gap-3 pt-1">
              <label className="text-[11px] uppercase tracking-[0.1em]">
                Primary / Layer
                <input
                  type="color"
                  value={config.outfit_layer_hex}
                  onChange={(e) => onChange({ ...config, outfit_layer_hex: e.target.value })}
                  className="block w-full h-8 mt-1 border border-stone"
                />
              </label>
              <label className="text-[11px] uppercase tracking-[0.1em]">
                Secondary / Bottom
                <input
                  type="color"
                  value={config.outfit_bottom_hex}
                  onChange={(e) => onChange({ ...config, outfit_bottom_hex: e.target.value })}
                  className="block w-full h-8 mt-1 border border-stone"
                />
              </label>
            </div>

            {onSave && (
              <button onClick={onSave} className="btn-primary w-full">
                Save Avatar Config
              </button>
            )}

            <div className="pt-3 border-t border-stone space-y-2">
              <p className="text-[11px] uppercase tracking-[0.12em] flex items-center gap-1.5 text-olive-dark font-medium">
                <Shield className="w-3.5 h-3.5" /> Local Reference Photo (Consent-Gated)
              </p>
              <label className="flex items-start gap-2 text-[11px] text-charcoal/70">
                <input
                  type="checkbox"
                  checked={consentChecked}
                  onChange={(e) => setConsentChecked(e.target.checked)}
                  className="mt-0.5 accent-olive"
                />
                I consent to previewing my reference photo locally in this browser (never used for model training).
              </label>
              <input
                type="file"
                accept="image/png,image/jpeg"
                disabled={!consentChecked}
                onChange={handlePhotoSelect}
                className="text-xs w-full"
              />
              {refPreview && (
                <div className="flex items-center gap-3 pt-1">
                  <img src={refPreview} alt="Reference preview" className="w-12 h-12 object-cover border border-stone" />
                  <button onClick={() => setRefPreview(null)} className="text-[11px] underline text-red-700">
                    Remove photo
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
