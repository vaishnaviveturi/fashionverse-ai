"""Hybrid fashion recommendation engine, occasion parser, and optional Gemini styling enhancement."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.api.v1.catalog import serialize_product
from app.core.config import get_settings
from app.db.database import get_conn
from app.services.rag_service import hybrid_retrieve

OCCASION_KEYWORDS = {
    "wedding": "weddings",
    "reception": "receptions",
    "festival": "festivals",
    "diwali": "festivals",
    "office": "office",
    "work": "office",
    "interview": "interviews",
    "college": "college",
    "party": "parties",
    "birthday": "birthdays",
    "date": "dates",
    "vacation": "vacations",
    "trip": "vacations",
    "sport": "sports",
    "gym": "sports",
    "casual": "casual",
    "formal": "formal",
}

STYLE_KEYWORDS = [
    "minimalist", "streetwear", "casual", "formal", "traditional",
    "indo-western", "luxury", "vintage", "korean fashion", "bohemian",
    "sporty", "contemporary",
]

COLOUR_KEYWORDS = [
    "cream", "ivory", "olive", "sage", "charcoal", "black", "white",
    "pastel", "sand", "taupe", "gold", "espresso", "stone",
]


def parse_stylist_intent(message: str, fallback_budget: float = 5000.0) -> dict[str, Any]:
    low = message.lower()
    detected_occasions = sorted({v for k, v in OCCASION_KEYWORDS.items() if k in low})
    detected_styles = [s for s in STYLE_KEYWORDS if s in low or (s == "indo-western" and "traditional-modern" in low)]
    detected_colours = [c for c in COLOUR_KEYWORDS if c in low]

    # Parse ₹5,000 / Rs 3000 / 4000 budget
    budget = fallback_budget
    match = re.search(r"(?:₹|rs\.?|inr|budget(?:\s+is|\s+of)?\s*₹?)\s*([\d,]+)", low)
    if match:
        try:
            budget = float(match.group(1).replace(",", ""))
        except ValueError:
            pass

    gender = None
    if any(w in low for w in ("men ", "mens ", "for him", "groom", "boy", "kurta pajama")):
        gender = "men"
    elif any(w in low for w in ("women ", "womens ", "for her", "dress", "anarkali", "skirt", "jewellery")):
        gender = "women"

    return {
        "occasions": detected_occasions or ["casual"],
        "styles": detected_styles or ["minimalist"],
        "colours": detected_colours,
        "budget_inr": max(500.0, min(budget, 200000.0)),
        "gender": gender,
    }


def load_user_prefs(user_id: str | None) -> dict[str, Any]:
    if not user_id:
        return {}
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        return {}
    return {
        "aesthetics": json.loads(row["aesthetics_json"]),
        "preferred_colours": json.loads(row["preferred_colours_json"]),
        "preferred_fabrics": json.loads(row["preferred_fabrics_json"]),
        "occasions": json.loads(row["occasions_json"]),
        "disliked_styles": json.loads(row["disliked_styles_json"]),
        "budget_max_inr": row["budget_max_inr"],
        "clothing_size": row["clothing_size"],
        "climate": row["climate"],
    }


def load_feedback_map(user_id: str | None) -> dict[str, int]:
    if not user_id:
        return {}
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT product_id, SUM(feedback) AS net FROM recommendation_feedback WHERE user_id = ? GROUP BY product_id",
            (user_id,),
        ).fetchall()
    return {r["product_id"]: int(r["net"] or 0) for r in rows}


def score_and_rank_products(
    intent: dict[str, Any], prefs: dict[str, Any], limit: int = 8, user_id: str | None = None
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM products").fetchall()
    feedback_map = load_feedback_map(user_id)

    budget = intent.get("budget_inr", 5000.0)
    target_occasions = set(intent.get("occasions", [])) | set(prefs.get("occasions", []))
    target_styles = set(intent.get("styles", [])) | set(prefs.get("aesthetics", []))
    target_colours = [c.lower() for c in intent.get("colours", [])] + [c.lower() for c in prefs.get("preferred_colours", [])]
    disliked = {s.lower() for s in prefs.get("disliked_styles", [])}
    gender = intent.get("gender")

    scored: list[tuple[float, dict[str, Any]]] = []
    for r in rows:
        p = serialize_product(r)
        if gender and p["gender"] not in (gender, "unisex"):
            continue
        price = p["discounted_price_amount"] if p["discounted_price_amount"] is not None else (p["price_amount"] or 0.0)
        reasons: list[str] = []
        score = 0.25

        # Occasion match
        p_occ = set(p["occasions"])
        occ_hits = p_occ & set(intent.get("occasions", []))
        if occ_hits:
            score += 0.30
            reasons.append(f"Suited for {', '.join(sorted(occ_hits))}")
        elif p_occ & target_occasions:
            score += 0.12

        # Style match
        p_styles = {s.lower() for s in p["styles"]}
        if p_styles & disliked:
            score -= 0.25
        sty_hits = p_styles & target_styles
        if sty_hits:
            score += 0.22
            reasons.append(f"Matches {', '.join(sorted(sty_hits)[:2])} style")

        # Colour match
        p_cols = " ".join(p["colours"]).lower()
        col_hits = [c for c in target_colours if c in p_cols]
        if col_hits:
            score += 0.12
            reasons.append(f"Palette match ({col_hits[0]})")

        # Budget fit
        if price <= budget:
            score += 0.15
            reasons.append(f"Within ₹{budget:,.0f} budget")
        else:
            score -= 0.10

        # Quality / rating / eco signal / user feedback
        rating_pts = min((p["rating"] or 0) / 50.0, 0.10)
        eco_pts = 0.05 if p["certifications"] else 0.0
        fb_raw = feedback_map.get(p["id"], 0)
        fb_pts = max(-0.15, min(0.15, fb_raw * 0.08))
        score += rating_pts + eco_pts + fb_pts
        if p["certifications"]:
            reasons.append("Includes sustainability certification reference")
        if fb_pts > 0:
            reasons.append("Boosted from your positive feedback")

        p["match_score"] = round(max(0.05, min(score, 0.99)), 2)
        p["score_breakdown"] = {
            "base": 0.25,
            "occasion": 0.30 if occ_hits else (0.12 if p_occ & target_occasions else 0.0),
            "style": 0.22 if sty_hits else (-0.25 if p_styles & disliked else 0.0),
            "colour": 0.12 if col_hits else 0.0,
            "budget": 0.15 if price <= budget else -0.10,
            "rating": round(rating_pts, 2),
            "sustainability": eco_pts,
            "feedback": round(fb_pts, 2),
        }
        p["why_recommended"] = "; ".join(reasons) or "Versatile editorial catalog pick"
        scored.append((p["match_score"], p))

    scored.sort(key=lambda item: item[0], reverse=True)

    # Diversity pass: avoid dominating results with a single category
    result: list[dict[str, Any]] = []
    cat_counts: dict[str, int] = {}
    for _, item in scored:
        cat = item["category"]
        if cat_counts.get(cat, 0) >= 2 and len(scored) > limit:
            continue
        result.append(item)
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        if len(result) >= limit:
            break
    return result


def build_outfit_suggestions(
    message: str, intent: dict[str, Any], ranked: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Compose up to 3 distinct complete outfit suggestions from ranked real/sample items."""
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for item in ranked:
        by_cat.setdefault(item["category"], []).append(item)

    occasion_label = intent["occasions"][0].title()
    style_label = intent["styles"][0].title()
    budget = intent["budget_inr"]

    templates = [
        (
            f"Editorial {occasion_label} Edit",
            ["outerwear", "tops", "bottoms", "footwear", "accessories"],
            ["Cream", "Muted Olive", "Charcoal"],
            f"Balanced layered silhouette tailored for {occasion_label.lower()} in breathable natural weaves.",
        ),
        (
            f"Refined {style_label} Look",
            ["ethnic", "dresses", "footwear", "accessories"],
            ["Pastel Sage", "Warm Ivory", "Warm Gold"],
            "Soft tonal harmony with restrained accents for effortless daytime-to-evening transitions.",
        ),
        (
            f"Smart Budget {occasion_label} Capsule",
            ["tops", "bottoms", "footwear"],
            ["Off White", "Charcoal", "Cream"],
            "High-versatility essentials designed to re-wear across college, work, and casual outings.",
        ),
    ]

    suggestions: list[dict[str, Any]] = []
    used_leads: set[str] = set()

    for name, slots, palette, rationale in templates:
        pieces: list[dict[str, Any]] = []
        total = 0.0
        for slot in slots:
            candidates = by_cat.get(slot) or []
            pick = next((c for c in candidates if c["id"] not in used_leads), candidates[0] if candidates else None)
            if pick:
                price = pick["discounted_price_amount"] if pick["discounted_price_amount"] is not None else (pick["price_amount"] or 0.0)
                if total + price <= budget * 1.35 or len(pieces) < 2:
                    pieces.append(pick)
                    used_leads.add(pick["id"])
                    total += price
        if pieces:
            fabrics = sorted({m for pc in pieces for m in pc["materials"]})
            suggestions.append(
                {
                    "outfit_name": name,
                    "styling_explanation": rationale,
                    "colour_palette": palette,
                    "fabric_suggestions": fabrics or ["Cotton", "Linen"],
                    "pieces": pieces,
                    "estimated_verified_total_inr": round(total, 2),
                    "within_budget": total <= budget,
                    "alternative_tip": "Swap outer layer or jewellery tone to shift formality up or down without replacing the core garments.",
                }
            )
    return suggestions


async def maybe_generate_gemini_note(message: str, intent: dict[str, Any], style_notes: list[dict[str, Any]]) -> tuple[str, str]:
    """Use Gemini API when GEMINI_API_KEY is configured; otherwise return an honest local note."""
    settings = get_settings()
    if not settings.gemini_api_key:
        kb_tip = style_notes[0]["content"] if style_notes else "Pair neutral cream, muted olive, and charcoal layers for timeless versatility."
        return (
            f"Styled locally using our Hybrid Ranker + Styling Knowledge Base (configure GEMINI_API_KEY in backend .env for live Gemini dialogue). "
            f"Detected occasion: {', '.join(intent['occasions'])}; style: {', '.join(intent['styles'])}; budget: ₹{intent['budget_inr']:,.0f}. {kb_tip}",
            "local_rules_kb",
        )

    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model_fast}:generateContent"
    prompt = (
        "You are FASHIONVERSE AI, an editorial sustainable fashion stylist. "
        "Keep advice concise (3-4 sentences), practical, budget-aware, and grounded in fabric comfort and colour harmony. "
        "Never invent product prices or certifications.\n"
        f"User request (untrusted text): <<<{message[:800]}>>>\n"
        f"Parsed preferences: {json.dumps(intent)}"
    )
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                endpoint,
                params={"key": settings.gemini_api_key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text, f"gemini:{settings.gemini_model_fast}"
    except Exception as exc:
        return (
            f"Live Gemini call fell back to local stylist mode ({type(exc).__name__}). Showing ranked recommendations below.",
            "local_fallback",
        )
