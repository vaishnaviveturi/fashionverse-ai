"""AI Fashion Twin (rigged 3D avatar config) & consent-gated VTON / video generation endpoints."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.security import enforce_rate_limit, get_current_user
from app.db.database import get_conn
from app.services.image_gen_service import build_fashion_model_prompt, generate_fashion_image

router = APIRouter(prefix="/virtual-studio", tags=["Virtual Studio & 3D Twin"])

ALLOWED_IMAGE_SIGNATURES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}


class AvatarConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    height_cm: float = Field(default=170, ge=140, le=210)
    shoulder_scale: float = Field(default=1.0, ge=0.8, le=1.25)
    waist_scale: float = Field(default=1.0, ge=0.75, le=1.35)
    hip_scale: float = Field(default=1.0, ge=0.8, le=1.35)
    skin_tone_hex: str = Field(default="#D8B192", pattern=r"^#[0-9A-Fa-f]{6}$")
    hair_colour_hex: str = Field(default="#2A2420", pattern=r"^#[0-9A-Fa-f]{6}$")
    outfit_top_hex: str = Field(default="#EFEAE0", pattern=r"^#[0-9A-Fa-f]{6}$")
    outfit_bottom_hex: str = Field(default="#2C2C2A", pattern=r"^#[0-9A-Fa-f]{6}$")
    outfit_layer_hex: str = Field(default="#6B705C", pattern=r"^#[0-9A-Fa-f]{6}$")
    runway_walk: bool = True
    model_gender: Literal["female", "male"] = "female"
    body_type: Literal["petite", "slim", "athletic", "average", "curvy", "plus_size", "tall"] = "average"
    animation_mode: Literal["walk", "turn", "pose", "idle"] = "walk"
    auto_rotate: bool = False


class VirtualTryOnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str | None = Field(default=None, max_length=120)
    garment_title: str | None = Field(default=None, max_length=200)
    garment_description: str | None = Field(default=None, max_length=600)
    garment_image_url: str | None = Field(default=None, max_length=500)
    user_photo_data_url: str | None = Field(default=None, max_length=8_000_000)
    model_gender: Literal["female", "male"] = "female"
    body_type: Literal["petite", "slim", "athletic", "average", "curvy", "plus_size", "tall"] = "average"
    skin_tone: str = Field(default="warm medium", max_length=60)
    hair_style: str = Field(default="natural neat hair", max_length=80)
    model_persona: str = Field(default="South Asian", max_length=60)
    pose: Literal["front", "three_quarter", "side", "back", "runway_walk"] = "front"
    consent_granted: bool = False
    force_regenerate: bool = False


class VideoGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str | None = Field(default=None, max_length=120)
    source_image_url: str | None = Field(default=None, max_length=500)
    motion_prompt: str = Field(
        default="Smooth runway walk forward, natural turn showing front and side drape, soft studio lighting",
        max_length=400,
    )
    consent_granted: bool = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_data_url_image(data_url: str) -> tuple[bytes, str]:
    settings = get_settings()
    if "," not in data_url or not data_url.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="User photo must be a valid JPEG or PNG data URL.")
    _, b64_part = data_url.split(",", 1)
    try:
        raw = base64.b64decode(b64_part, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Uploaded photo encoding is invalid.") from exc
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Image exceeds {settings.max_upload_size_mb} MB limit.")
    mime = next((m for sig, m in ALLOWED_IMAGE_SIGNATURES.items() if raw.startswith(sig)), None)
    if not mime:
        raise HTTPException(status_code=400, detail="Only valid JPEG or PNG images are permitted.")
    return raw, mime


def _load_product_info(product_id: str | None) -> dict[str, Any] | None:
    if not product_id:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        return None
    images = json.loads(row["images_json"] or "[]")
    return {
        "id": row["id"],
        "title": row["title"],
        "brand": row["brand"],
        "category": row["category"],
        "gender": row["gender"],
        "description": row["description"] or "",
        "materials": json.loads(row["materials_json"] or "[]"),
        "colours": json.loads(row["colours_json"] or "[]"),
        "styles": json.loads(row["styles_json"] or "[]"),
        "occasions": json.loads(row["occasions_json"] or "[]"),
        "image_url": images[0] if images else None,
        "swatch_hex": row["swatch_hex"],
    }


@router.get("/capabilities")
def studio_capabilities() -> dict[str, Any]:
    settings = get_settings()
    vton_ready = settings.integration_status["vton"]
    img_ready = settings.integration_status["image_gen"]
    video_ready = bool(settings.video_gen_provider != "none" and settings.video_gen_api_key)
    return {
        "tier_1_photorealistic_model": {
            "available": img_ready,
            "provider": settings.image_gen_provider,
            "supports_gender": ["female", "male"],
            "supports_body_types": ["petite", "slim", "athletic", "average", "curvy", "plus_size", "tall"],
            "views": ["front", "three_quarter", "side", "back", "runway_walk"],
            "description": "Photorealistic adult human fashion model wearing the selected garment across Front, 3/4, Side, Back, and Runway Walk poses. No cartoon/3D toy avatars.",
        },
        "tier_2_2d_vton": {
            "available": vton_ready,
            "provider": settings.vton_provider,
            "fallback_image_gen_available": img_ready,
            "fallback_provider": settings.image_gen_provider,
            "description": "Consent-gated image-to-image virtual try-on adapter (activates when VTON_PROVIDER=fashn & VTON_API_KEY are configured).",
        },
        "tier_3_image_to_video": {
            "available": video_ready,
            "provider": settings.video_gen_provider,
            "description": "External image-to-video runway animation API (activates when VIDEO_GEN_PROVIDER & VIDEO_GEN_API_KEY are configured).",
        },
    }


@router.get("/avatar")
def get_avatar(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM avatars WHERE user_id = ? ORDER BY updated_at DESC LIMIT 1",
            (user["id"],),
        ).fetchone()
    if not row:
        return {
            "avatar": None,
            "default_config": AvatarConfigUpdate().model_dump(),
        }
    return {
        "avatar": {
            "id": row["id"],
            "mode": row["mode"],
            "has_reference_photo": bool(row["photo_filename"]),
            "config": json.loads(row["config_json"]),
            "updated_at": row["updated_at"],
        }
    }


@router.put("/avatar")
def save_avatar_config(
    payload: AvatarConfigUpdate, user: dict = Depends(get_current_user)
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM avatars WHERE user_id = ?", (user["id"],)).fetchone()
        if existing:
            conn.execute(
                "UPDATE avatars SET config_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(payload.model_dump()), now, existing["id"]),
            )
            avatar_id = existing["id"]
        else:
            avatar_id = str(uuid.uuid4())
            conn.execute(
                """INSERT INTO avatars (id, user_id, mode, photo_filename, config_json, created_at, updated_at)
                   VALUES (?, ?, 'rigged_3d', NULL, ?, ?, ?)""",
                (avatar_id, user["id"], json.dumps(payload.model_dump()), now, now),
            )
    return {"ok": True, "avatar_id": avatar_id, "config": payload.model_dump()}


@router.post("/photo-check")
async def validate_reference_photo(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Validate consent + magic bytes + size limit before accepting a reference photo."""
    settings = get_settings()
    with get_conn() as conn:
        consent = conn.execute(
            """SELECT granted FROM user_consent_records
               WHERE user_id = ? AND consent_type = 'photo_processing'
               ORDER BY recorded_at DESC LIMIT 1""",
            (user["id"],),
        ).fetchone()
    if not consent or not consent["granted"]:
        raise HTTPException(
            status_code=403,
            detail="Explicit photo-processing consent is required before uploading a reference photo.",
        )

    data = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Image exceeds {settings.max_upload_size_mb} MB limit.")
    mime = next((m for sig, m in ALLOWED_IMAGE_SIGNATURES.items() if data.startswith(sig)), None)
    if not mime:
        raise HTTPException(status_code=400, detail="Only valid JPEG or PNG images are permitted.")

    return {
        "ok": True,
        "mime_type": mime,
        "size_bytes": len(data),
        "message": "Photo validated securely. Photos stay client-side unless you explicitly trigger a configured VTON provider.",
    }


@router.post("/try-on")
async def ai_virtual_try_on(
    payload: VirtualTryOnRequest,
    request: Request,
) -> dict[str, Any]:
    """Run consent-gated real VTON provider, or garment-accurate AI model visualization fallback."""
    settings = get_settings()
    enforce_rate_limit(request, scope="virtual_tryon", limit_per_min=settings.ai_rate_limit_per_minute)

    if payload.user_photo_data_url and not payload.consent_granted:
        raise HTTPException(
            status_code=403,
            detail="Explicit consent is required before processing an uploaded photo for virtual try-on.",
        )
    if payload.user_photo_data_url:
        _validate_data_url_image(payload.user_photo_data_url)

    prod = _load_product_info(payload.product_id)
    title = (prod["title"] if prod else None) or payload.garment_title
    if not title:
        raise HTTPException(status_code=400, detail="Select a product or provide a garment title for virtual try-on.")

    garment_img = (prod["image_url"] if prod else None) or payload.garment_image_url
    vton_provider = settings.vton_provider.lower().strip()
    vton_key = settings.vton_api_key or settings.hf_token

    # Tier 2A: Real external image-to-image VTON (e.g., FASHN API)
    if vton_provider == "fashn" and vton_key:
        if not payload.user_photo_data_url or not garment_img:
            return {
                "ok": False,
                "mode": "vton_missing_inputs",
                "provider": "fashn",
                "image_url": None,
                "note": "FASHN virtual try-on requires both a consented user photo and a garment product photo URL.",
            }
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    "https://api.fashn.ai/v1/run",
                    headers={"Authorization": f"Bearer {vton_key}", "Content-Type": "application/json"},
                    json={"model_image": payload.user_photo_data_url, "garment_image": garment_img, "category": "auto"},
                )
                resp.raise_for_status()
                job = resp.json()
            return {
                "ok": True,
                "mode": "vton_job_submitted",
                "provider": "fashn",
                "job_id": job.get("id"),
                "image_url": None,
                "note": "FASHN virtual try-on job submitted. Poll provider status with job ID for rendered output.",
            }
        except Exception as exc:
            return {
                "ok": False,
                "mode": "vton_provider_error",
                "provider": "fashn",
                "image_url": None,
                "note": f"Configured VTON provider returned an error ({exc}). No fake image was substituted.",
            }

    # Tier 2B: Garment-accurate AI model visualization (uses configured IMAGE_GEN_PROVIDER)
    if settings.image_gen_provider.lower().strip() != "none":
        colours = prod["colours"] if prod and prod["colours"] else ["as described"]
        materials = ", ".join(prod["materials"]) if prod and prod["materials"] else "authentic tailored fabric"
        desc = payload.garment_description or (prod["description"] if prod else "")
        comp_desc = f"{title} — {materials}" + (f", {desc[:180]}" if desc else "")
        occasion = (prod["occasions"][0] if prod and prod["occasions"] else "editorial studio")
        style = (prod["styles"][0] if prod and prod["styles"] else "editorial")
        pose_desc_map = {
            "front": "facing straight toward camera in a confident full-body standing fashion pose",
            "three_quarter": "three-quarter angle turn showing garment silhouette, shoulder tailoring and drape",
            "side": "side profile view showcasing fabric flow, sleeve cut and fit",
            "back": "rear back view showing back tailoring, seam details and drape",
            "runway_walk": "mid-stride walking down a luxury fashion runway toward camera, natural flowing fabric motion",
        }
        prompt = build_fashion_model_prompt(
            occasion=occasion,
            style=style,
            season="all-season",
            gender="women" if payload.model_gender == "female" else "men",
            colours=colours,
            components=[{"concept_description": comp_desc}],
            persona={
                "body_type": payload.body_type,
                "skin_tone": payload.skin_tone,
                "hair_style": payload.hair_style,
                "model_persona": payload.model_persona,
                "age_group": "late-20s",
            },
            notes=f"exact garment colour, pattern and texture fidelity, {pose_desc_map.get(payload.pose, 'front standing pose')}",
        )
        result = await generate_fashion_image(prompt, force_regenerate=payload.force_regenerate)
        return {
            "ok": result.ok,
            "mode": "ai_garment_visualization" if result.ok else "image_gen_failed",
            "provider": result.provider,
            "cached": result.cached,
            "image_url": result.image_url,
            "error_code": result.error_code,
            "retry_after_seconds": result.retry_after_seconds,
            "cooldown_remaining_seconds": result.cooldown_remaining_seconds,
            "attempts": result.attempts,
            "fallback_used": result.fallback_used,
            "provider_status": result.provider_status,
            "prompt_used": result.prompt_used,
            "note": (
                result.note
                + " Note: This is an AI-generated visualization of the garment design on a model persona, not pixel-accurate warping onto an uploaded personal photo."
                if result.ok
                else result.note
            ),
        }

    # Honest unconfigured state — never return a fake try-on image
    return {
        "ok": False,
        "mode": "provider_unconfigured",
        "provider": "none",
        "image_url": None,
        "setup_required": [
            "VTON_PROVIDER=fashn and VTON_API_KEY=<key> (for exact user-photo virtual try-on)",
            "OR IMAGE_GEN_PROVIDER=pollinations | huggingface | gemini | openai (for AI model outfit visualization)",
        ],
        "note": (
            "No external image-to-image VTON or AI image generator is configured on this server yet. "
            "Use the interactive 3D Runway above for live animated rotation, walk cycle, body-type scaling, and garment palette preview — "
            "no fake try-on photo has been substituted."
        ),
    }


@router.post("/generate-video")
async def generate_runway_video(
    payload: VideoGenerationRequest,
    request: Request,
) -> dict[str, Any]:
    """External image-to-video runway animation adapter (honest status when unconfigured)."""
    settings = get_settings()
    enforce_rate_limit(request, scope="video_gen", limit_per_min=10)

    if not payload.consent_granted:
        raise HTTPException(
            status_code=403,
            detail="Explicit consent is required before submitting an image for runway video generation.",
        )

    provider = settings.video_gen_provider.lower().strip()
    if provider == "none" or not settings.video_gen_api_key:
        return {
            "ok": False,
            "mode": "provider_unconfigured",
            "provider": provider,
            "video_url": None,
            "setup_required": ["VIDEO_GEN_PROVIDER=runway | replicate | fal", "VIDEO_GEN_API_KEY=<key>"],
            "note": (
                "No external image-to-video provider is configured yet. "
                "The interactive 3D Runway above provides real-time animated walking, 360° turning, and posing directly in your browser without video API costs."
            ),
        }

    return {
        "ok": False,
        "mode": "adapter_pending_credentials_test",
        "provider": provider,
        "video_url": None,
        "note": f"Provider '{provider}' is configured, but live video polling requires provider-specific endpoint verification with your account key.",
    }
