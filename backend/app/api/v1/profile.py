"""User fashion profile, optional body measurements, consent & data deletion."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.db.database import get_conn
from app.schemas.auth import ConsentUpdate, FashionProfileUpdate

router = APIRouter(prefix="/profile", tags=["Profile & Privacy"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("")
def get_profile(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        prefs = conn.execute(
            "SELECT * FROM user_preferences WHERE user_id = ?", (user["id"],)
        ).fetchone()
        meas = conn.execute(
            "SELECT height_cm, chest_cm, waist_cm, hip_cm, updated_at FROM body_measurements WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
        consents = conn.execute(
            """SELECT consent_type, granted, version, recorded_at
               FROM user_consent_records WHERE user_id = ? ORDER BY recorded_at DESC""",
            (user["id"],),
        ).fetchall()

    consent_map: dict[str, dict[str, Any]] = {}
    for c in consents:
        if c["consent_type"] not in consent_map:
            consent_map[c["consent_type"]] = dict(c)

    pref_data = {
        "interests": json.loads(prefs["interests_json"]) if prefs else [],
        "aesthetics": json.loads(prefs["aesthetics_json"]) if prefs else [],
        "preferred_categories": json.loads(prefs["preferred_categories_json"]) if prefs else [],
        "preferred_colours": json.loads(prefs["preferred_colours_json"]) if prefs else [],
        "favourite_brands": json.loads(prefs["favourite_brands_json"]) if prefs else [],
        "disliked_styles": json.loads(prefs["disliked_styles_json"]) if prefs else [],
        "budget_min_inr": prefs["budget_min_inr"] if prefs else 500,
        "budget_max_inr": prefs["budget_max_inr"] if prefs else 5000,
        "clothing_size": prefs["clothing_size"] if prefs else "M",
        "preferred_fabrics": json.loads(prefs["preferred_fabrics_json"]) if prefs else [],
        "occasions": json.loads(prefs["occasions_json"]) if prefs else [],
        "location_city": prefs["location_city"] if prefs else "",
        "climate": prefs["climate"] if prefs else "tropical",
    }
    return {
        "preferences": pref_data,
        "measurements": dict(meas) if meas else None,
        "consents": consent_map,
    }


@router.put("")
def update_profile(
    payload: FashionProfileUpdate, user: dict = Depends(get_current_user)
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO user_preferences (
                user_id, interests_json, aesthetics_json, preferred_categories_json,
                preferred_colours_json, favourite_brands_json, disliked_styles_json,
                budget_min_inr, budget_max_inr, clothing_size, preferred_fabrics_json,
                occasions_json, location_city, climate, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                interests_json=excluded.interests_json,
                aesthetics_json=excluded.aesthetics_json,
                preferred_categories_json=excluded.preferred_categories_json,
                preferred_colours_json=excluded.preferred_colours_json,
                favourite_brands_json=excluded.favourite_brands_json,
                disliked_styles_json=excluded.disliked_styles_json,
                budget_min_inr=excluded.budget_min_inr,
                budget_max_inr=excluded.budget_max_inr,
                clothing_size=excluded.clothing_size,
                preferred_fabrics_json=excluded.preferred_fabrics_json,
                occasions_json=excluded.occasions_json,
                location_city=excluded.location_city,
                climate=excluded.climate,
                updated_at=excluded.updated_at""",
            (
                user["id"],
                json.dumps(payload.interests),
                json.dumps(payload.aesthetics),
                json.dumps(payload.preferred_categories),
                json.dumps(payload.preferred_colours),
                json.dumps(payload.favourite_brands),
                json.dumps(payload.disliked_styles),
                payload.budget_min_inr,
                max(payload.budget_max_inr, payload.budget_min_inr),
                payload.clothing_size,
                json.dumps(payload.preferred_fabrics),
                json.dumps(payload.occasions),
                payload.location_city,
                payload.climate,
                now,
            ),
        )
        conn.execute(
            """INSERT INTO body_measurements (user_id, height_cm, chest_cm, waist_cm, hip_cm, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                height_cm=excluded.height_cm,
                chest_cm=excluded.chest_cm,
                waist_cm=excluded.waist_cm,
                hip_cm=excluded.hip_cm,
                updated_at=excluded.updated_at""",
            (
                user["id"],
                payload.height_cm,
                payload.chest_cm,
                payload.waist_cm,
                payload.hip_cm,
                now,
            ),
        )
    return {"ok": True, "message": "Fashion profile saved.", "updated_at": now}


@router.post("/consent")
def record_consent(payload: ConsentUpdate, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    now = _now_iso()
    cid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO user_consent_records (id, user_id, consent_type, granted, version, recorded_at)
               VALUES (?, ?, ?, ?, '1.0', ?)""",
            (cid, user["id"], payload.consent_type, 1 if payload.granted else 0, now),
        )
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'consent_updated', 'user_consent_records', ?, ?)""",
            (
                str(uuid.uuid4()),
                user["id"],
                json.dumps({"consent_type": payload.consent_type, "granted": payload.granted}),
                now,
            ),
        )
    return {"ok": True, "consent_type": payload.consent_type, "granted": payload.granted, "recorded_at": now}


@router.delete("/biometric-data")
def delete_biometric_and_avatar_data(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    """Delete all user avatar records, photo references, and body measurements."""
    now = _now_iso()
    with get_conn() as conn:
        conn.execute("DELETE FROM avatars WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM body_measurements WHERE user_id = ?", (user["id"],))
        conn.execute(
            """INSERT INTO audit_logs (id, actor_user_id, action, resource, details_json, created_at)
               VALUES (?, ?, 'biometric_data_deleted', 'avatars,body_measurements', '{}', ?)""",
            (str(uuid.uuid4()), user["id"], now),
        )
    return {"ok": True, "message": "All saved avatar and body measurement data has been deleted."}
