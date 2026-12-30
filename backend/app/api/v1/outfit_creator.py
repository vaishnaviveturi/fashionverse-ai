"""Generative AI Outfit Creator with persona-matched photorealistic human model generation & catalog matching."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.catalog import serialize_product
from app.core.config import get_settings
from app.core.security import enforce_rate_limit, get_current_user, get_optional_user
from app.db.database import get_conn
from app.services.image_gen_service import (
    build_fashion_model_prompt,
    generate_fashion_image,
    get_image_provider_status,
)

router = APIRouter(prefix="/creator", tags=["AI Outfit Creator"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PersonaSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_type: str = Field(default="average", max_length=40)
    skin_tone: str = Field(default="warm medium", max_length=60)
    hair_style: str = Field(default="dark natural", max_length=80)
    model_persona: str = Field(default="South Asian", max_length=60)
    age_group: str = Field(default="mid-20s", max_length=40)
    accessories: str = Field(default="", max_length=160)
    height_cm: float | None = Field(default=None, ge=120, le=230)


class GenerateOutfitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occasion: str = Field(min_length=2, max_length=60)
    style: str = Field(default="minimalist", max_length=60)
    interests: list[str] = Field(default_factory=list, max_length=10)
    preferred_colours: list[str] = Field(default_factory=lambda: ["Cream", "Muted Olive"])
    budget_inr: float = Field(default=5000, ge=500, le=200000)
    season: str = Field(default="summer", max_length=40)
    gender: str = Field(default="unisex")
    notes: str = Field(default="", max_length=600)
    persona: PersonaSpec = Field(default_factory=PersonaSpec)
    render_image: bool = True
    force_regenerate: bool = False


class IterateOutfitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outfit_id: str | None = None
    instruction: str = Field(min_length=3, max_length=400)
    target_slot: str | None = Field(default=None)
    current_outfit: dict[str, Any]
    regenerate_image: bool = True


class VisualizePromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occasion: str = Field(default="casual", max_length=60)
    style: str = Field(default="minimalist", max_length=60)
    season: str = Field(default="summer", max_length=40)
    gender: str = Field(default="unisex", max_length=20)
    colours: list[str] = Field(default_factory=list, max_length=6)
    garment_descriptions: list[str] = Field(default_factory=list, max_length=8)
    notes: str = Field(default="", max_length=500)
    persona: PersonaSpec = Field(default_factory=PersonaSpec)
    force_regenerate: bool = False


def _load_persona_defaults(user_id: str | None, persona: PersonaSpec) -> dict[str, Any]:
    data = persona.model_dump()
    if not user_id:
        return data
    with get_conn() as conn:
        meas = conn.execute(
            "SELECT height_cm FROM body_measurements WHERE user_id = ?", (user_id,)
        ).fetchone()
    if meas and meas["height_cm"] and not data.get("height_cm"):
        data["height_cm"] = float(meas["height_cm"])
    return data


def _load_user_style_hints(user_id: str | None) -> list[str]:
    if not user_id:
        return []
    with get_conn() as conn:
        row = conn.execute(
            "SELECT preferred_fabrics_json, interests_json FROM user_preferences WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        return []
    fabrics = json.loads(row["preferred_fabrics_json"] or "[]")
    interests = json.loads(row["interests_json"] or "[]")
    hints = []
    if fabrics:
        hints.append(f"preferred fabrics: {', '.join(fabrics[:3])}")
    if interests:
        hints.append(f"interests: {', '.join(interests[:3])}")
    return hints


def _match_slot_to_catalog(category: str, colour: str, slot_budget: float, gender: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM products WHERE category = ?", (category,)).fetchall()
    if not rows:
        return None

    best = None
    best_score = -1.0
    col_low = colour.lower()
    for r in rows:
        p = serialize_product(r)
        score = 0.4
        if gender in ("women", "men") and p["gender"] in (gender, "unisex"):
            score += 0.25
        elif gender == "unisex":
            score += 0.15
        if any(col_low in c.lower() for c in p["colours"]):
            score += 0.25
        price = p["discounted_price_amount"] if p["discounted_price_amount"] is not None else (p["price_amount"] or 0.0)
        if price <= slot_budget:
            score += 0.2
        if score > best_score:
            best_score = score
            best = {**p, "match_score": round(min(score, 0.98), 2)}
    return best


def _build_concept_components(
    occasion: str,
    style: str,
    colours: list[str],
    budget_inr: float,
    season: str,
    gender: str,
    notes: str = "",
) -> tuple[list[dict[str, Any]], float, float]:
    primary = colours[0] if colours else "Cream"
    secondary = colours[1] if len(colours) > 1 else "Muted Olive"
    accent = colours[2] if len(colours) > 2 else "Charcoal"

    fabric_map = {
        "summer": "breathable linen and organic cotton",
        "monsoon": "quick-dry lyocell and lightweight cotton",
        "winter": "brushed organic twill and layered wool blend",
    }
    fabric = fabric_map.get(season.lower(), "natural breathable weave")

    if any(k in occasion.lower() for k in ("wedding", "reception", "festival")):
        if gender == "men":
            slots = [
                ("core_garment", "ethnic", f"{style.title()} {primary} embroidered kurta with structured {secondary} Nehru jacket in {fabric}", primary, budget_inr * 0.55),
                ("bottom", "bottoms", f"Tailored ivory slim churidar or straight pleated trousers", accent, budget_inr * 0.20),
                ("footwear", "footwear", f"Handcrafted {accent} leather/vegan mojaris or loafers", accent, budget_inr * 0.15),
                ("accessories", "accessories", f"Minimal watch and understated {secondary} pocket square", secondary, budget_inr * 0.10),
            ]
        else:
            slots = [
                ("core_garment", "ethnic", f"{style.title()} {primary} Indo-western draped lehenga/anarkali ensemble in {fabric}", primary, budget_inr * 0.55),
                ("footwear", "footwear", f"Minimal {accent} embellished block heels or flats", accent, budget_inr * 0.25),
                ("accessories", "accessories", f"Subtle brushed brass, minimal pearl earrings and delicate necklace", secondary, budget_inr * 0.20),
            ]
    else:
        slots = [
            ("top", "tops", f"Relaxed {primary} tailored shirt or blouse in {fabric}", primary, budget_inr * 0.25),
            ("bottom", "bottoms", f"Tailored wide-leg {accent} trousers or pleated midi skirt", accent, budget_inr * 0.30),
            ("layer", "outerwear", f"Structured unlined {secondary} blazer or twill overshirt", secondary, budget_inr * 0.25),
            ("footwear", "footwear", f"Clean minimalist {primary} court sneakers or loafers", primary, budget_inr * 0.20),
        ]

    # Incorporate explicit user request into primary garment slot so generated look matches request tightly
    if notes.strip() and slots:
        slot_name, cat, desc, col, sb = slots[0]
        slots[0] = (slot_name, cat, f"{desc} ({notes.strip()[:140]})", col, sb)

    components: list[dict[str, Any]] = []
    est_total = 0.0
    matched_total = 0.0
    for slot_name, cat, desc, col, slot_budget in slots:
        est_price = round(slot_budget, 0)
        est_total += est_price
        matched = _match_slot_to_catalog(cat, col, slot_budget * 1.35, gender)
        if matched:
            m_price = matched["discounted_price_amount"] if matched["discounted_price_amount"] is not None else (matched["price_amount"] or 0.0)
            matched_total += m_price
        components.append(
            {
                "slot_name": slot_name,
                "category": cat,
                "concept_description": desc,
                "target_colour": col,
                "estimated_price_inr": est_price,
                "matched_product": matched,
                "is_exact_match": False,
            }
        )
    return components, round(est_total, 2), round(matched_total, 2)


@router.post("/generate")
async def generate_outfit_concept(
    payload: GenerateOutfitRequest,
    request: Request,
    user: dict | None = Depends(get_optional_user),
) -> dict[str, Any]:
    settings = get_settings()
    enforce_rate_limit(request, scope="ai_creator", limit_per_min=settings.ai_rate_limit_per_minute)

    user_id = user["id"] if user else None
    persona_dict = _load_persona_defaults(user_id, payload.persona)
    pref_hints = _load_user_style_hints(user_id)
    combined_notes = ", ".join(filter(None, [payload.notes.strip(), *pref_hints]))

    components, est_total, matched_total = _build_concept_components(
        payload.occasion,
        payload.style,
        payload.preferred_colours,
        payload.budget_inr,
        payload.season,
        payload.gender,
        notes=payload.notes,
    )

    palette = payload.preferred_colours[:4] or ["Cream", "Muted Olive", "Charcoal"]
    outfit_id = f"concept-{uuid.uuid4().hex[:8]}"
    prompt_text = build_fashion_model_prompt(
        occasion=payload.occasion,
        style=payload.style,
        season=payload.season,
        gender=payload.gender,
        colours=palette,
        components=components,
        persona=persona_dict,
        notes=combined_notes,
    )

    concept_image_url: str | None = None
    image_provider = settings.image_gen_provider
    image_cached = False
    image_error: str | None = None

    if payload.render_image:
        gen_result = await generate_fashion_image(prompt_text, force_regenerate=payload.force_regenerate)
        concept_image_url = gen_result.image_url
        image_provider = gen_result.provider
        image_cached = gen_result.cached
        image_note = gen_result.note
        image_error = gen_result.error
    else:
        image_note = "Design spec created without rendering an image (0 AI image credits used)."

    outfit = {
        "id": outfit_id,
        "title": f"Original {payload.style.title()} {payload.occasion.title()} Concept",
        "occasion": payload.occasion,
        "style": payload.style,
        "season": payload.season,
        "gender": payload.gender,
        "persona": persona_dict,
        "is_ai_concept": True,
        "label": "AI-Generated Outfit Concept — Not a Real Purchasable Product",
        "colour_palette": palette,
        "estimated_budget_inr": est_total,
        "matched_catalog_total_inr": matched_total,
        "price_notice": "Estimated concept budget is distinct from matched sample catalog prices.",
        "rationale": (
            f"Designed for {payload.occasion} ({payload.season}) balancing {payload.style} aesthetics, "
            f"model persona ({persona_dict.get('model_persona')}, {persona_dict.get('body_type')}), "
            f"breathable textiles, and a target budget of ₹{payload.budget_inr:,.0f}."
        ),
        "components": components,
        "concept_image_url": concept_image_url,
        "image_provider": image_provider,
        "image_cached": image_cached,
        "image_error": image_error,
        "image_note": image_note,
        "prompt_text": prompt_text,
        "created_at": _now_iso(),
    }

    if user_id:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO generated_outfits (
                    id, user_id, title, occasion, style, prompt_text, is_ai_concept,
                    estimated_budget_inr, verified_total_inr, colour_palette_json, rationale,
                    components_json, image_note, concept_image_url, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    outfit_id,
                    user_id,
                    outfit["title"],
                    outfit["occasion"],
                    outfit["style"],
                    outfit["prompt_text"],
                    est_total,
                    matched_total,
                    json.dumps(palette),
                    outfit["rationale"],
                    json.dumps(components),
                    image_note,
                    concept_image_url,
                    outfit["created_at"],
                ),
            )
    return outfit


@router.post("/iterate")
async def iterate_outfit(payload: IterateOutfitRequest, request: Request) -> dict[str, Any]:
    """Iteratively edit colours, formality, budget, or a specific slot and re-render the full-body model."""
    settings = get_settings()
    enforce_rate_limit(request, scope="ai_creator", limit_per_min=settings.ai_rate_limit_per_minute)

    outfit = dict(payload.current_outfit)
    inst = payload.instruction.lower()
    components = [dict(c) for c in outfit.get("components", [])]

    new_colours = list(outfit.get("colour_palette", ["Cream", "Muted Olive", "Charcoal"]))
    if "darker" in inst:
        new_colours = ["Charcoal", "Espresso", "Olive"]
    elif "pastel" in inst or "lighter" in inst:
        new_colours = ["Cream", "Pastel Sage", "Warm Ivory"]
    if "traditional" in inst:
        outfit["style"] = "traditional indo-western"
    if "affordable" in inst or "cheaper" in inst:
        outfit["estimated_budget_inr"] = round(float(outfit.get("estimated_budget_inr", 5000)) * 0.78, 0)

    target_slot = payload.target_slot
    if not target_slot:
        if "footwear" in inst or "shoe" in inst or "sneaker" in inst:
            target_slot = "footwear"
        elif "top" in inst or "shirt" in inst:
            target_slot = "top"
        elif "bottom" in inst or "pant" in inst or "trouser" in inst:
            target_slot = "bottom"
        elif "accessor" in inst or "jewel" in inst:
            target_slot = "accessories"

    matched_total = 0.0
    for idx, comp in enumerate(components):
        should_update = (target_slot and comp["slot_name"] == target_slot) or (
            not target_slot and ("darker" in inst or "pastel" in inst or "affordable" in inst or "traditional" in inst)
        )
        if should_update:
            col = new_colours[idx % len(new_colours)]
            comp["target_colour"] = col
            comp["concept_description"] = f"{comp['concept_description'].split(' — Updated:')[0]} — Updated: {payload.instruction}"
            slot_budget = float(comp.get("estimated_price_inr", 1500)) * (0.78 if "affordable" in inst else 1.15)
            matched = _match_slot_to_catalog(comp["category"], col, slot_budget, outfit.get("gender", "unisex"))
            comp["matched_product"] = matched
        if comp.get("matched_product"):
            mp = comp["matched_product"]
            matched_total += mp["discounted_price_amount"] if mp.get("discounted_price_amount") is not None else (mp.get("price_amount") or 0.0)

    outfit["colour_palette"] = new_colours
    outfit["components"] = components
    outfit["matched_catalog_total_inr"] = round(matched_total, 2)
    outfit["last_iteration"] = payload.instruction

    prompt_text = build_fashion_model_prompt(
        occasion=outfit.get("occasion", "casual"),
        style=outfit.get("style", "minimalist"),
        season=outfit.get("season", "summer"),
        gender=outfit.get("gender", "unisex"),
        colours=new_colours,
        components=components,
        persona=outfit.get("persona"),
        iteration_note=payload.instruction,
    )
    outfit["prompt_text"] = prompt_text

    if payload.regenerate_image:
        gen_result = await generate_fashion_image(prompt_text, force_regenerate=False)
        outfit["concept_image_url"] = gen_result.image_url or outfit.get("concept_image_url")
        outfit["image_provider"] = gen_result.provider
        outfit["image_cached"] = gen_result.cached
        outfit["image_note"] = gen_result.note
        outfit["image_error"] = gen_result.error

    return outfit


@router.get("/image-status")
def image_provider_status() -> dict[str, Any]:
    """Non-secret operational telemetry for Pollinations & configured image fallbacks."""
    return get_image_provider_status()


@router.post("/visualize")
async def visualize_custom_outfit(
    payload: VisualizePromptRequest,
    request: Request,
    user: dict | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """On-demand full-body human model visualization (used by AI Stylist to save image credits)."""
    settings = get_settings()
    enforce_rate_limit(request, scope="ai_creator", limit_per_min=settings.ai_rate_limit_per_minute)

    persona_dict = _load_persona_defaults(user["id"] if user else None, payload.persona)
    comps = [{"concept_description": d} for d in payload.garment_descriptions]
    prompt = build_fashion_model_prompt(
        occasion=payload.occasion,
        style=payload.style,
        season=payload.season,
        gender=payload.gender,
        colours=payload.colours,
        components=comps,
        persona=persona_dict,
        notes=payload.notes,
    )
    result = await generate_fashion_image(prompt, force_regenerate=payload.force_regenerate)
    return {
        "ok": result.ok,
        "image_url": result.image_url,
        "provider": result.provider,
        "cached": result.cached,
        "note": result.note,
        "error": result.error,
        "error_code": result.error_code,
        "retry_after_seconds": result.retry_after_seconds,
        "cooldown_remaining_seconds": result.cooldown_remaining_seconds,
        "attempts": result.attempts,
        "fallback_used": result.fallback_used,
        "deduplicated": result.deduplicated,
        "provider_status": result.provider_status,
        "prompt_used": result.prompt_used,
    }


@router.get("/history")
def outfit_history(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM generated_outfits WHERE user_id = ? ORDER BY created_at DESC LIMIT 20",
            (user["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "title": r["title"],
                "occasion": r["occasion"],
                "style": r["style"],
                "is_ai_concept": bool(r["is_ai_concept"]),
                "estimated_budget_inr": r["estimated_budget_inr"],
                "matched_catalog_total_inr": r["verified_total_inr"],
                "colour_palette": json.loads(r["colour_palette_json"]),
                "rationale": r["rationale"],
                "components": json.loads(r["components_json"]),
                "concept_image_url": r["concept_image_url"],
                "image_note": r["image_note"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }
