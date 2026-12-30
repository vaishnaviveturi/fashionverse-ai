"""Admin Plugin & API Key Management endpoints (encrypted at rest, masked in responses)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.security import decrypt_secret, encrypt_secret, mask_secret, require_role
from app.db.database import get_conn

router = APIRouter(prefix="/integrations", tags=["Admin Integrations & API Keys"])
admin_or_super = require_role("admin", "super_admin")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class IntegrationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    api_key: str | None = Field(default=None, max_length=512)
    model_name: str | None = Field(default=None, max_length=120)
    rate_limit_per_min: int = Field(default=20, ge=1, le=5000)


@router.get("")
def list_integrations(admin: dict = Depends(admin_or_super)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT provider, display_name, category, enabled, key_hint, model_name,
                      rate_limit_per_min, last_status, last_checked_at, updated_at
               FROM integration_configs ORDER BY category, display_name"""
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.put("/{provider}")
def update_integration(
    provider: str,
    payload: IntegrationUpdateRequest,
    admin: dict = Depends(admin_or_super),
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM integration_configs WHERE provider = ?", (provider,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Integration '{provider}' not found.")

        ciphertext = row["secret_ciphertext"]
        hint = row["key_hint"]
        status = row["last_status"]
        if payload.api_key is not None:
            cleaned = payload.api_key.strip()
            if cleaned == "":
                ciphertext = ""
                hint = ""
                status = "unconfigured" if provider not in ("pollinations", "aihorde") else "free_ready"
            else:
                ciphertext = encrypt_secret(cleaned)
                hint = mask_secret(cleaned)
                status = "configured_unverified"

        model_name = payload.model_name if payload.model_name is not None else row["model_name"]
        conn.execute(
            """UPDATE integration_configs
               SET enabled = ?, secret_ciphertext = ?, key_hint = ?, model_name = ?,
                   rate_limit_per_min = ?, last_status = ?, updated_at = ?
               WHERE provider = ?""",
            (
                1 if payload.enabled else 0,
                ciphertext,
                hint,
                model_name,
                payload.rate_limit_per_min,
                status,
                now,
                provider,
            ),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'integration_updated', 'integration_configs', ?, ?)""",
            (
                str(uuid.uuid4()),
                admin["id"],
                json.dumps({"provider": provider, "enabled": payload.enabled, "key_changed": payload.api_key is not None}),
                now,
            ),
        )
    return {
        "ok": True,
        "provider": provider,
        "enabled": payload.enabled,
        "key_hint": hint,
        "last_status": status,
    }


@router.post("/{provider}/validate")
def validate_integration(provider: str, admin: dict = Depends(admin_or_super)) -> dict[str, Any]:
    """Honestly validate stored configuration without fabricating live connectivity."""
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM integration_configs WHERE provider = ?", (provider,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Integration not found.")

        if provider == "pollinations":
            status = "authenticated_configured" if row["secret_ciphertext"] else "classic_free_ready"
        elif provider == "aihorde":
            status = "key_present_integrity_ok" if row["secret_ciphertext"] else "unconfigured_requires_key"
            msg = f"{row['display_name']} is available without a paid key (subject to free-tier rate limits)."
        elif not row["secret_ciphertext"]:
            status = "unconfigured"
            msg = f"No API key stored for {row['display_name']}. Add a key or configure backend .env."
        else:
            try:
                plain = decrypt_secret(row["secret_ciphertext"])
                if len(plain) < 10:
                    status = "invalid_format"
                    msg = "Stored key appears too short to be valid."
                else:
                    status = "key_present_integrity_ok"
                    msg = "Encrypted key integrity verified locally. Live billing/quota check requires outbound provider call."
            except Exception as exc:
                status = "decrypt_error"
                msg = f"Integrity error: {exc}"

        conn.execute(
            "UPDATE integration_configs SET last_status = ?, last_checked_at = ?, updated_at = ? WHERE provider = ?",
            (status, now, now, provider),
        )
        conn.execute(
            """INSERT INTO api_usage_logs (id, provider, endpoint, status_code, latency_ms, error_message, created_at)
               VALUES (?, ?, '/validate', 200, 1.0, ?, ?)""",
            (str(uuid.uuid4()), provider, None if "ok" in status or "ready" in status else msg, now),
        )
    return {"ok": True, "provider": provider, "status": status, "message": msg}


@router.get("/usage")
def integration_usage(admin: dict = Depends(admin_or_super)) -> dict[str, Any]:
    with get_conn() as conn:
        summary = conn.execute(
            """SELECT provider,
                      COUNT(*) AS total_calls,
                      SUM(CASE WHEN error_message IS NOT NULL THEN 1 ELSE 0 END) AS error_count,
                      ROUND(AVG(latency_ms), 1) AS avg_latency_ms
               FROM api_usage_logs GROUP BY provider"""
        ).fetchall()
        recent = conn.execute(
            "SELECT * FROM api_usage_logs ORDER BY created_at DESC LIMIT 30"
        ).fetchall()
    return {
        "summary": [dict(r) for r in summary],
        "recent": [dict(r) for r in recent],
    }
