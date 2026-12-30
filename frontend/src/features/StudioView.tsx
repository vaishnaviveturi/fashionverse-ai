import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Camera,
  ChevronLeft,
  ChevronRight,
  Film,
  Pause,
  Play,
  RefreshCw,
  Shield,
  Sparkles,
  User,
  Wand2,
} from "lucide-react";
import { AvatarBodyType, AvatarConfig, Product } from "../types";
import { apiFetch, formatINR, getApiBase, getToken, resolveMediaUrl } from "../lib/api";
import { EditorialImage } from "../components/ui/EditorialImage";

interface StudioViewProps {
  config: AvatarConfig;
  selectedProduct?: Product | null;
  initialFocus?: "model" | "twin" | "try-on";
  onAddToBag?: (product: Product) => void;
  onChange: (next: AvatarConfig) => void;
  onSave?: () => void;
}

type ModelPose = "front" | "three_quarter" | "side" | "back" | "runway_walk";

interface TryOnResponse {
  ok: boolean;
  mode: string;
  provider: string;
  cached?: boolean;
  image_url: string | null;
  note: string;
  retry_after_seconds?: number | null;
  error_code?: string | null;
  provider_status?: string;
  setup_required?: string[];
}

interface VideoResponse {
  ok: boolean;
  mode: string;
  provider: string;
  video_url: string | null;
  note: string;
  setup_required?: string[];
}

const POSES: { id: ModelPose; label: string }[] = [
  { id: "front", label: "Front" },
  { id: "three_quarter", label: "3/4 Turn" },
  { id: "side", label: "Side" },
  { id: "back", label: "Back" },
  { id: "runway_walk", label: "Runway Walk" },
];

const BODY_TYPES: { id: AvatarBodyType; label: string }[] = [
  { id: "petite", label: "Petite" },
  { id: "slim", label: "Slim" },
  { id: "athletic", label: "Athletic" },
  { id: "average", label: "Average" },
  { id: "curvy", label: "Curvy" },
  { id: "plus_size", label: "Plus Size" },
  { id: "tall", label: "Tall" },
];

const SKIN_TONES = [
  "fair",
  "light warm",
  "warm medium",
  "wheatish olive",
  "tan golden",
  "deep rich brown",
];

export const StudioView: React.FC<StudioViewProps> = ({
  config,
  selectedProduct,
  initialFocus = "model",
  onAddToBag,
  onChange,
  onSave,
}) => {
  const [activeProduct, setActiveProduct] = useState<Product | null>(selectedProduct || null);
  const [garmentCatalog, setGarmentCatalog] = useState<Product[]>([]);
  const [activePose, setActivePose] = useState<ModelPose>("front");
  const [skinTone, setSkinTone] = useState("warm medium");
  const [hairStyle, setHairStyle] = useState("natural neat hair");
  const [modelPersona, setModelPersona] = useState("South Asian");
  const [isPlaying, setIsPlaying] = useState(false);

  // Per-pose photorealistic generated frames (never cartoon/toy avatars)
  const [poseImages, setPoseImages] = useState<Partial<Record<ModelPose, { url: string; provider: string; cached?: boolean; note: string }>>>({});
  const [tryOnLoading, setTryOnLoading] = useState(false);
  const [tryOnError, setTryOnError] = useState<string | null>(null);
  const [setupRequired, setSetupRequired] = useState<string[]>([]);

  // Consent-gated user photo & video API
  const [consentChecked, setConsentChecked] = useState(false);
  const [refPreview, setRefPreview] = useState<string | null>(null);
  const [photoStatus, setPhotoStatus] = useState<string | null>(null);
  const [videoLoading, setVideoLoading] = useState(false);
  const [videoResult, setVideoResult] = useState<VideoResponse | null>(null);

  useEffect(() => {
    if (selectedProduct) {
      setActiveProduct(selectedProduct);
      setPoseImages({});
      setTryOnError(null);
      setActivePose("front");
    }
  }, [selectedProduct]);

  useEffect(() => {
    void apiFetch<{ items: Product[] }>("/catalog/products?page_size=12")
      .then((res) => {
        const items = res.items || [];
        setGarmentCatalog(items);
        if (!activeProduct && !selectedProduct && items.length > 0) {
          setActiveProduct(items[0]);
        }
      })
      .catch(() => setGarmentCatalog([]));
  }, []);

  const modelGender = config.model_gender || "female";
  const bodyType = config.body_type || "average";

  const generatedPoseList = POSES.filter((p) => Boolean(poseImages[p.id]?.url));

  // Auto-advance through real generated multi-angle photographs during Play
  useEffect(() => {
    if (!isPlaying || generatedPoseList.length < 2) return;
    const timer = window.setInterval(() => {
      setActivePose((curr) => {
        const idx = generatedPoseList.findIndex((p) => p.id === curr);
        const nextIdx = (idx + 1) % generatedPoseList.length;
        return generatedPoseList[nextIdx].id;
      });
    }, 3200);
    return () => window.clearInterval(timer);
  }, [isPlaying, generatedPoseList.length]);

  const selectGarment = (item: Product) => {
    setActiveProduct(item);
    setPoseImages({});
    setTryOnError(null);
    setVideoResult(null);
    setIsPlaying(false);
    setActivePose("front");
    const inferredGender: "female" | "male" =
      item.gender === "men" || item.gender === "kids_boys"
        ? "male"
        : item.gender === "women" || item.gender === "kids_girls"
          ? "female"
          : modelGender;
    onChange({
      ...config,
      model_gender: inferredGender,
      outfit_layer_hex: item.swatch_hex || config.outfit_layer_hex,
      outfit_bottom_hex: item.accent_hex || config.outfit_bottom_hex,
    });
  };

  const generatePose = async (pose: ModelPose, forceRegenerate = false) => {
    if (!activeProduct) return;
    setActivePose(pose);
    setTryOnLoading(true);
    setTryOnError(null);
    setSetupRequired([]);
    try {
      const res = await apiFetch<TryOnResponse>("/virtual-studio/try-on", {
        method: "POST",
        body: JSON.stringify({
          product_id: activeProduct.id,
          user_photo_data_url: consentChecked ? refPreview : null,
          model_gender: modelGender,
          body_type: bodyType,
          skin_tone: skinTone,
          hair_style: hairStyle,
          model_persona: modelPersona,
          pose,
          consent_granted: consentChecked,
          force_regenerate: forceRegenerate,
        }),
      });
      const resolved = resolveMediaUrl(res.image_url);
      if (res.ok && resolved) {
        setPoseImages((prev) => ({
          ...prev,
          [pose]: {
            url: resolved,
            provider: res.provider,
            cached: res.cached,
            note: res.note,
          },
        }));
      } else {
        const retryHint = res.retry_after_seconds
          ? ` Please retry in ~${res.retry_after_seconds}s.`
          : "";
        setTryOnError((res.note || "No photorealistic image was returned by the provider.") + retryHint);
        if (res.setup_required) setSetupRequired(res.setup_required);
      }
    } catch (err) {
      setTryOnError((err as Error).message);
    } finally {
      setTryOnLoading(false);
    }
  };

  const handlePhotoSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !consentChecked) return;
    if (file.size > 5 * 1024 * 1024) {
      setPhotoStatus("Image exceeds the 5 MB limit.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setRefPreview(typeof reader.result === "string" ? reader.result : null);
      setPhotoStatus("Reference photo loaded locally (never used for training).");
    };
    reader.readAsDataURL(file);

    if (getToken()) {
      const form = new FormData();
      form.append("file", file);
      void fetch(`${getApiBase()}/virtual-studio/photo-check`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
        body: form,
      })
        .then(async (r) => {
          if (r.ok) {
            const d = (await r.json()) as { message?: string };
            if (d.message) setPhotoStatus(d.message);
          }
        })
        .catch(() => {});
    }
  };

  const handleGenerateVideo = async () => {
    setVideoLoading(true);
    setVideoResult(null);
    try {
      const activeImg = poseImages[activePose]?.url || activeProduct?.images?.[0] || null;
      const res = await apiFetch<VideoResponse>("/virtual-studio/generate-video", {
        method: "POST",
        body: JSON.stringify({
          product_id: activeProduct?.id || null,
          source_image_url: activeImg?.startsWith("data:") ? null : activeImg,
          consent_granted: consentChecked || Boolean(activeProduct),
        }),
      });
      setVideoResult(res);
    } catch (err) {
      setVideoResult({
        ok: false,
        mode: "request_error",
        provider: "none",
        video_url: null,
        note: (err as Error).message,
      });
    } finally {
      setVideoLoading(false);
    }
  };

  const currentFrame = poseImages[activePose];
  const stepPose = (dir: -1 | 1) => {
    const idx = POSES.findIndex((p) => p.id === activePose);
    const next = POSES[(idx + dir + POSES.length) % POSES.length].id;
    setActivePose(next);
  };

  return (
    <section className="space-y-7">
      <div className="border-b border-stone pb-5">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">
          {initialFocus === "twin"
            ? "Personalized Fashion Twin · Consent-Gated"
            : initialFocus === "try-on"
              ? "Virtual Try-On · Photo & Garment Matching"
              : "AI Fashion Studio · Photorealistic Human Model"}
        </p>
        <h2 className="font-display text-3xl sm:text-4xl md:text-5xl mt-1">
          {initialFocus === "twin"
            ? "Your Fashion Twin Studio"
            : initialFocus === "try-on"
              ? "Virtual Try-On"
              : "Real Human Model Try-On & Runway"}
        </h2>
        <p className="text-sm text-charcoal/70 mt-2 max-w-3xl">
          Photorealistic adult human fashion photography wearing your selected outfit across Front, 3/4 Turn, Side, Back, and Runway Walk poses. No cartoon characters, toy avatars, or mannequins.
          {initialFocus === "twin" && (
            <span className="block text-[11px] text-charcoal/60 mt-1">
              Transparency note: Single-photo-to-3D face mesh reconstruction and live cloth simulation require an external 3D/VTON pipeline. Configure <code>VTON_PROVIDER=fashn</code> + <code>VTON_API_KEY</code> for pixel-accurate personal-photo garment try-on.
            </span>
          )}
        </p>
      </div>

      {/* Inline Garment Selector Strip */}
      {garmentCatalog.length > 0 && (
        <div className="fv-neumorphic p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[10px] uppercase tracking-[0.16em] text-olive-dark font-medium">
              Select Outfit to Dress the Human Model
            </p>
            <span className="text-[10px] text-charcoal/55">
              {activeProduct ? `Selected: ${activeProduct.title}` : "Pick any item"}
            </span>
          </div>
          <div className="flex gap-2.5 overflow-x-auto no-scrollbar pb-1">
            {garmentCatalog.map((item) => {
              const selected = activeProduct?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => selectGarment(item)}
                  className={`shrink-0 w-36 text-left border p-1.5 transition-all ${
                    selected
                      ? "border-olive bg-olive-soft/70 shadow-sm"
                      : "border-stone bg-surface hover:border-olive/60"
                  }`}
                >
                  <div className="h-24 overflow-hidden bg-ivory">
                    <EditorialImage
                      title={item.title}
                      category={item.category}
                      swatchHex={item.swatch_hex}
                      accentHex={item.accent_hex}
                      imageUrl={item.images?.[0]}
                      compact
                    />
                  </div>
                  <p className="text-[11px] font-medium truncate mt-1.5">{item.title}</p>
                  <p className="text-[10px] text-charcoal/60 capitalize">
                    {item.gender.replace("_", " ")} · {formatINR(item.discounted_price_amount ?? item.price_amount)}
                  </p>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Left: Photorealistic Model Stage & Multi-Angle Runway Controls */}
        <div className="lg:col-span-2 space-y-4">
          <div className="fv-layer-panel p-4 sm:p-5 space-y-4">
            <div className="flex flex-wrap gap-2 items-center justify-between">
              <div className="flex flex-wrap gap-1.5">
                {POSES.map((p) => {
                  const hasFrame = Boolean(poseImages[p.id]?.url);
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        setIsPlaying(false);
                        setActivePose(p.id);
                      }}
                      className={`px-3 py-1.5 text-[10px] uppercase tracking-[0.13em] border transition-colors ${
                        activePose === p.id
                          ? "fv-pill-active border-olive"
                          : hasFrame
                            ? "bg-olive-soft border-olive/50 text-charcoal"
                            : "bg-surface border-stone hover:border-olive"
                      }`}
                    >
                      {p.label}{hasFrame ? " ✓" : ""}
                    </button>
                  );
                })}
              </div>

              <div className="flex gap-1.5">
                <button type="button" onClick={() => stepPose(-1)} aria-label="Previous angle" className="btn-secondary !p-1.5">
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  disabled={generatedPoseList.length < 2}
                  onClick={() => setIsPlaying((p) => !p)}
                  className="btn-secondary !py-1.5 !px-3 disabled:opacity-40"
                >
                  {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  {isPlaying ? "Pause" : "Play Turns"}
                </button>
                <button type="button" onClick={() => stepPose(1)} aria-label="Next angle" className="btn-secondary !p-1.5">
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>

            {currentFrame?.url ? (
              <div className="grid sm:grid-cols-12 gap-4 items-start">
                <div className="sm:col-span-8 relative border border-stone bg-ivory overflow-hidden">
                  <img
                    key={currentFrame.url}
                    src={currentFrame.url}
                    alt={`${activeProduct?.title || "Outfit"} — ${activePose} view`}
                    className={`w-full max-h-[640px] object-cover object-top transition-transform duration-[2800ms] ease-out ${
                      isPlaying ? "scale-[1.04]" : "scale-100"
                    }`}
                  />
                  <span className="absolute top-3 left-3 px-2.5 py-1 text-[10px] uppercase tracking-[0.14em] bg-charcoal/85 text-cream">
                    {activePose.replace("_", " ")} · {currentFrame.cached ? "Cached" : currentFrame.provider}
                  </span>
                </div>
                <div className="sm:col-span-4 space-y-3 text-xs">
                  {activeProduct && (
                    <div className="border border-stone bg-surface p-3 space-y-2">
                      <p className="text-[10px] uppercase tracking-[0.14em] text-olive-dark font-medium">
                        Garment Reference
                      </p>
                      <EditorialImage
                        title={activeProduct.title}
                        category={activeProduct.category}
                        swatchHex={activeProduct.swatch_hex}
                        accentHex={activeProduct.accent_hex}
                        imageUrl={activeProduct.images?.[0]}
                        compact
                      />
                      <p className="font-medium leading-snug">{activeProduct.title}</p>
                      <p className="text-[11px] text-charcoal/60">
                        {activeProduct.colours.join(", ")} · {activeProduct.materials.join(", ")}
                      </p>
                    </div>
                  )}
                  <p className="text-[11px] text-charcoal/70 leading-relaxed">{currentFrame.note}</p>
                  <button
                    type="button"
                    disabled={tryOnLoading}
                    onClick={() => void generatePose(activePose, true)}
                    className="btn-secondary w-full !py-2"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> {tryOnLoading ? "Rendering…" : "Regenerate Angle"}
                  </button>
                  {activeProduct && onAddToBag && (
                    <button
                      type="button"
                      onClick={() => onAddToBag(activeProduct)}
                      className="btn-primary w-full !py-2"
                    >
                      Add Outfit Item to Cart
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="fv-neumorphic-inset px-6 py-12 sm:py-16 text-center space-y-4">
                <Sparkles className="w-9 h-9 mx-auto text-olive" />
                <div className="space-y-1.5 max-w-md mx-auto">
                  <p className="font-display text-2xl sm:text-3xl text-charcoal">
                    {activeProduct ? `${activePose.replace("_", " ").toUpperCase()} View Ready` : "Choose an Outfit"}
                  </p>
                  <p className="text-xs text-charcoal/70 leading-relaxed">
                    Generate a photorealistic adult {modelGender} model ({bodyType.replace("_", " ")}, {skinTone}) wearing{" "}
                    <strong>{activeProduct?.title || "your selected outfit"}</strong>. Generate multiple angles to step/play through Front, 3/4 Turn, Side, Back, and Runway Walk.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={tryOnLoading || !activeProduct}
                  onClick={() => void generatePose(activePose, false)}
                  className="btn-primary !px-6 !py-2.5"
                >
                  <Wand2 className="w-4 h-4" />
                  {tryOnLoading
                    ? `Generating ${activePose.replace("_", " ")} Model…`
                    : `Generate ${POSES.find((p) => p.id === activePose)?.label} Human Model`}
                </button>
                {tryOnError && (
                  <div className="max-w-lg mx-auto border border-stone bg-surface p-3 text-left text-[11px] space-y-1.5">
                    <p className="flex items-center gap-1.5 font-medium text-charcoal">
                      <AlertCircle className="w-3.5 h-3.5 text-olive shrink-0" /> {tryOnError}
                    </p>
                    {setupRequired.length > 0 && (
                      <ul className="list-disc pl-4 text-charcoal/65 space-y-0.5">
                        {setupRequired.map((s) => (
                          <li key={s}>{s}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            <p className="text-[10px] text-charcoal/55 border-t border-stone/70 pt-2.5">
              Honesty note: Free-tier AI photography generates realistic adult human poses (slight watermark/rate limit may apply). True pixel-warped personal-photo try-on activates with <code>VTON_PROVIDER=fashn</code>; continuous cloth-motion video activates with <code>VIDEO_GEN_PROVIDER</code> (Runway / Replicate / Fal).
            </p>
          </div>
        </div>

        {/* Right: Realistic Model Persona & Consent-Gated Photo Try-On / Video */}
        <div className="space-y-4">
          <div className="fv-layer-panel p-5 space-y-4">
            <h3 className="font-display text-2xl flex items-center gap-2">
              <User className="w-5 h-5 text-olive" /> Model Persona
            </h3>

            <div className="grid grid-cols-2 gap-2">
              {(["female", "male"] as const).map((g) => (
                <button
                  key={g}
                  type="button"
                  onClick={() => onChange({ ...config, model_gender: g })}
                  className={`py-2 text-[11px] uppercase tracking-[0.14em] border transition-colors ${
                    modelGender === g
                      ? "bg-olive text-cream border-olive"
                      : "bg-surface border-stone hover:border-olive"
                  }`}
                >
                  {g} Model
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs">
                Body Type
                <select
                  value={bodyType}
                  onChange={(e) => onChange({ ...config, body_type: e.target.value as AvatarBodyType })}
                  className="input-editorial mt-1 !py-2"
                >
                  {BODY_TYPES.map((bt) => (
                    <option key={bt.id} value={bt.id}>{bt.label}</option>
                  ))}
                </select>
              </label>

              <label className="text-xs">
                Skin Tone
                <select
                  value={skinTone}
                  onChange={(e) => setSkinTone(e.target.value)}
                  className="input-editorial mt-1 !py-2 capitalize"
                >
                  {SKIN_TONES.map((st) => (
                    <option key={st} value={st}>{st}</option>
                  ))}
                </select>
              </label>
            </div>

            <label className="block text-xs">
              Appearance / Region
              <input
                value={modelPersona}
                onChange={(e) => setModelPersona(e.target.value)}
                placeholder="e.g., South Asian, East Asian, Global Editorial"
                className="input-editorial mt-1 !py-2"
              />
            </label>

            <label className="block text-xs">
              Hair Style
              <input
                value={hairStyle}
                onChange={(e) => setHairStyle(e.target.value)}
                placeholder="e.g., shoulder-length wavy / short fade"
                className="input-editorial mt-1 !py-2"
              />
            </label>

            {onSave && (
              <button type="button" onClick={onSave} className="btn-secondary w-full !py-2">
                Save Model Preferences
              </button>
            )}
          </div>

          <div className="fv-neumorphic p-5 space-y-3">
            <p className="text-[11px] uppercase tracking-[0.12em] flex items-center gap-1.5 text-olive-dark font-medium">
              <Shield className="w-3.5 h-3.5" /> Personal Photo Try-On & Video
            </p>
            <label className="flex items-start gap-2 text-[11px] text-charcoal/75">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                className="mt-0.5 accent-olive"
              />
              I consent to using my uploaded photo for try-on preview (never used for training; deletable anytime).
            </label>
            <input
              type="file"
              accept="image/png,image/jpeg"
              disabled={!consentChecked}
              onChange={handlePhotoSelect}
              className="text-xs w-full"
            />
            {photoStatus && <p className="text-[10px] text-charcoal/65">{photoStatus}</p>}
            {refPreview && (
              <div className="flex items-center gap-3">
                <img src={refPreview} alt="Reference preview" className="w-12 h-14 object-cover border border-stone" />
                <button
                  type="button"
                  onClick={() => {
                    setRefPreview(null);
                    setPhotoStatus("Reference photo deleted.");
                  }}
                  className="text-[11px] underline text-red-700"
                >
                  Delete photo
                </button>
              </div>
            )}

            <button
              type="button"
              disabled={videoLoading}
              onClick={() => void handleGenerateVideo()}
              className="btn-secondary w-full !py-2"
            >
              <Film className="w-3.5 h-3.5" />
              {videoLoading ? "Checking Video API…" : "Generate Runway Walk Video"}
            </button>

            {videoResult && (
              <div className="border border-stone bg-surface p-3 space-y-1.5 text-[11px]">
                {videoResult.video_url ? (
                  <video src={videoResult.video_url} controls className="w-full border border-stone" />
                ) : (
                  <p className="flex items-center gap-1.5 font-medium text-charcoal">
                    <Camera className="w-3.5 h-3.5 text-olive shrink-0" />
                    Video API: {videoResult.provider} ({videoResult.mode})
                  </p>
                )}
                <p className="text-charcoal/70 leading-relaxed">{videoResult.note}</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
};
