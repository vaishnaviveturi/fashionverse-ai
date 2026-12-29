import React, { useState } from "react";
import { resolveMediaUrl } from "../../lib/api";

interface EditorialImageProps {
  title: string;
  category: string;
  swatchHex: string;
  accentHex: string;
  imageUrl?: string | null;
  compact?: boolean;
}

/**
 * Renders genuine product or AI-generated photographs with object-top framing
 * so faces and full outfits remain visible. If a real image fails to load or
 * none is available, displays a clearly labelled fallback card (never fake stock).
 */
export const EditorialImage: React.FC<EditorialImageProps> = ({
  title,
  category,
  swatchHex,
  accentHex,
  imageUrl,
  compact = false,
}) => {
  const [failed, setFailed] = useState(false);
  const resolved = resolveMediaUrl(imageUrl);

  if (resolved && !failed) {
    return (
      <div className={`relative w-full overflow-hidden bg-ivory ${compact ? "h-40" : "aspect-[3/4]"}`}>
        <img
          src={resolved}
          alt={title}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
          className="w-full h-full object-cover object-top"
        />
      </div>
    );
  }

  return (
    <div
      className={`relative w-full overflow-hidden flex flex-col justify-between p-4 ${
        compact ? "h-40 p-2.5" : "aspect-[3/4]"
      }`}
      style={{
        background: `linear-gradient(160deg, ${accentHex} 0%, #FAF7F2 60%, ${swatchHex}40 100%)`,
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="px-2 py-0.5 text-[9px] tracking-[0.16em] uppercase bg-white/90 text-charcoal/80 border border-stone">
          {category}
        </span>
        <span
          className="w-4 h-4 rounded-full border border-charcoal/20 shrink-0"
          style={{ backgroundColor: swatchHex }}
          title={`Colour swatch ${swatchHex}`}
        />
      </div>

      <div className="bg-white/92 border border-stone p-2.5 text-left">
        <p className={`font-display leading-tight text-charcoal line-clamp-2 ${compact ? "text-xs" : "text-lg"}`}>
          {title}
        </p>
        {!compact && (
          <p className="text-[9px] uppercase tracking-[0.14em] text-charcoal/60 mt-1">
            {failed ? "Image failed to load · Fallback" : "No product photo available"}
          </p>
        )}
      </div>
    </div>
  );
};
