"""AI Personal Fashion Stylist & personalized recommendation endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.security import enforce_rate_limit, get_current_user, get_optional_user
from app.db.database import get_conn
from app.services.rag_service import hybrid_retrieve
from app.services.recommendation_service import (
    build_outfit_suggestions,
    load_user_prefs,
    maybe_generate_gemini_note,
    parse_stylist_intent,
    score_and_rank_products,
)

router = APIRouter(prefix="/stylist", tags=["AI Personal Stylist"])


class StylistChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=3, max_length=1200)
    budget_override_inr: float | None = Field(default=None, ge=500, le=200000)


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    feedback: int = Field(ge=-1, le=1)


@router.post("/chat")
async def stylist_chat(
    payload: StylistChatRequest,
    request: Request,
    user: dict | None = Depends(get_optional_user),
) -> dict[str, Any]:
    settings = get_settings()
    enforce_rate_limit(request, scope="ai_stylist", limit_per_min=settings.ai_rate_limit_per_minute)

    prefs = load_user_prefs(user["id"] if user else None)
    default_budget = payload.budget_override_inr or prefs.get("budget_max_inr") or 5000.0
    intent = parse_stylist_intent(payload.message, fallback_budget=float(default_budget))
    if payload.budget_override_inr:
        intent["budget_inr"] = payload.budget_override_inr

    style_notes = hybrid_retrieve(payload.message, pipeline="style", top_k=2)
    fit_notes = hybrid_retrieve(payload.message, pipeline="size_fit", top_k=1)
    ranked = score_and_rank_products(intent, prefs, limit=10, user_id=user["id"] if user else None)
    outfits = build_outfit_suggestions(payload.message, intent, ranked)
    assistant_reply, engine_used = await maybe_generate_gemini_note(payload.message, intent, style_notes)

    return {
        "reply": assistant_reply,
        "engine_used": engine_used,
        "parsed_intent": intent,
        "outfits": outfits,
        "recommended_products": ranked[:6],
        "rag_notes": style_notes + fit_notes,
        "notice": "Prices shown reflect sample catalog entries unless verified from a live merchant.",
    }


@router.get("/recommendations")
def personalized_recommendations(user: dict | None = Depends(get_optional_user)) -> dict[str, Any]:
    prefs = load_user_prefs(user["id"] if user else None)
    intent = {
        "occasions": prefs.get("occasions") or ["casual", "office"],
        "styles": prefs.get("aesthetics") or ["minimalist"],
        "colours": prefs.get("preferred_colours") or ["Cream", "Muted Olive"],
        "budget_inr": float(prefs.get("budget_max_inr") or 5000.0),
        "gender": None,
    }
    return {
        "items": score_and_rank_products(intent, prefs, limit=8, user_id=user["id"] if user else None),
        "basis": intent,
    }


@router.post("/feedback")
def submit_feedback(payload: FeedbackRequest, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO recommendation_feedback (id, user_id, product_id, feedback, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), user["id"], payload.product_id, payload.feedback, datetime.now(timezone.utc).isoformat()),
        )
    return {"ok": True}
