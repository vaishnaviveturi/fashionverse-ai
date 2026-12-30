export interface UserSummary {
  id: string;
  full_name: string;
  email: string;
  role: "customer" | "seller" | "admin" | "auditor" | "super_admin";
  created_at: string;
}

export interface Product {
  id: string;
  title: string;
  brand: string | null;
  category: string;
  subcategory?: string;
  gender: "women" | "men" | "unisex" | "kids_boys" | "kids_girls";
  description: string | null;
  price_amount: number | null;
  discounted_price_amount: number | null;
  currency: string;
  images: string[];
  colours: string[];
  sizes: string[];
  materials: string[];
  occasions: string[];
  styles: string[];
  certifications: string[];
  merchant: string | null;
  source_url: string | null;
  verification_status: "verified" | "unverified" | "sample_seed" | "manual_entry";
  is_sample_data: boolean;
  is_trending: boolean;
  is_new_arrival: boolean;
  rating: number;
  stock_qty?: number;
  is_purchasable?: boolean;
  swatch_hex: string;
  accent_hex: string;
  provenance: Record<string, string>;
  extraction_status: string;
  match_score?: number;
  score_breakdown?: Record<string, number>;
  why_recommended?: string;
}

export interface OutfitSuggestion {
  outfit_name: string;
  styling_explanation: string;
  colour_palette: string[];
  fabric_suggestions: string[];
  pieces: Product[];
  estimated_verified_total_inr: number;
  within_budget: boolean;
  alternative_tip: string;
}

export interface ConceptComponent {
  slot_name: string;
  category: string;
  concept_description: string;
  target_colour: string;
  estimated_price_inr: number;
  matched_product: Product | null;
  is_exact_match: boolean;
}

export interface PersonaSpec {
  body_type: string;
  skin_tone: string;
  hair_style: string;
  model_persona: string;
  age_group: string;
  accessories: string;
  height_cm?: number | null;
}

export interface GeneratedOutfitConcept {
  id: string;
  title: string;
  occasion: string;
  style: string;
  season: string;
  gender: string;
  persona?: PersonaSpec;
  is_ai_concept: boolean;
  label: string;
  colour_palette: string[];
  estimated_budget_inr: number;
  matched_catalog_total_inr: number;
  price_notice: string;
  rationale: string;
  components: ConceptComponent[];
  concept_image_url?: string | null;
  image_provider?: string;
  image_cached?: boolean;
  image_error?: string | null;
  image_note: string;
  prompt_text: string;
  last_iteration?: string;
}

export interface SustainabilityCitation {
  title: string;
  publisher: string;
  source_url: string;
  trust_tier: string;
  relevance_score: number;
  excerpt: string;
}

export interface SustainabilityReport {
  product_id: string;
  product_title: string;
  confidence_level: "high" | "medium" | "low" | "insufficient_data";
  overview: string;
  verified_claims: { claim: string; standard: string }[];
  estimated_indicators: { indicator: string; status: string; detail: string }[];
  unknown_fields: string[];
  improvement_suggestions: string[];
  citations: SustainabilityCitation[];
}

export type AvatarBodyType = "petite" | "slim" | "athletic" | "average" | "curvy" | "plus_size" | "tall";
export type AvatarAnimationMode = "walk" | "turn" | "pose" | "idle";

export interface AvatarConfig {
  height_cm: number;
  shoulder_scale: number;
  waist_scale: number;
  hip_scale: number;
  skin_tone_hex: string;
  hair_colour_hex: string;
  outfit_top_hex: string;
  outfit_bottom_hex: string;
  outfit_layer_hex: string;
  runway_walk: boolean;
  model_gender?: "female" | "male";
  body_type?: AvatarBodyType;
  animation_mode?: AvatarAnimationMode;
  auto_rotate?: boolean;
}

export type NavSection =
  | "home"
  | "studio"
  | "stylist"
  | "creator"
  | "fashion-twin"
  | "try-on"
  | "categories"
  | "women"
  | "men"
  | "kids"
  | "clothing"
  | "footwear"
  | "accessories"
  | "sustainability"
  | "url-import"
  | "new"
  | "trending"
  | "wishlist"
  | "bag"
  | "orders"
  | "payments"
  | "notifications"
  | "profile"
  | "settings"
  | "help"
  | "seller"
  | "admin";
