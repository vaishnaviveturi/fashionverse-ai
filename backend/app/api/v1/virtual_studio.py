"""AI Fashion Twin (parametric 3D avatar config) & consent-gated VTON adapter endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.database import get_conn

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


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/capabilities")
def studio_capabilities() -> dict[str, Any]:
    settings = get_settings()
    return {
        "tier_1_parametric_3d": {
            "available": True,
            "description": "Interactive parametric 3D mannequin with measurements scaling, 360° orbit, front/side/back views, and runway walk animation.",
            "honesty_note": "Parametric 3D avatar (not photorealistic single-photo face reconstruction).",
        },
        "tier_2_2d_vton": {
            "available": settings.integration_status["vton"],
            "provider": settings.vton_provider,
            "description": "External 2D image-based virtual try-on adapter (activates when VTON_PROVIDER & VTON_API_KEY are configured).",
        },
        "tier_3_photo_to_3d_cloth": {
            "available": False,
            "description": "Photorealistic single-photo-to-3D body + arbitrary cloth physics is outside local scope and documented as future work.",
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
                   VALUES (?, ?, 'parametric_3d', NULL, ?, ?, ?)""",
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
        "message": "Photo validated securely. In local mode, photos stay client-side in your browser preview and are not sent to external training APIs.",
    }
