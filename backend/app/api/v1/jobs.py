"""Background AI job queue endpoints (submit async generation + poll status)."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.api.v1.outfit_creator import GenerateOutfitRequest, _build_concept_components
from app.core.security import get_current_user
from app.db.database import get_conn
from app.services.image_gen_service import build_fashion_model_prompt, generate_fashion_image

router = APIRouter(prefix="/jobs", tags=["Background Jobs"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run_outfit_job(job_id: str, payload_dict: dict[str, Any]) -> None:
    started = time.perf_counter()
    with get_conn() as conn:
        conn.execute(
            "UPDATE background_jobs SET status = 'running', updated_at = ? WHERE id = ?",
            (_now_iso(), job_id),
        )
    try:
        req = GenerateOutfitRequest(**payload_dict)
        components, est_total, matched_total = _build_concept_components(
            req.occasion,
            req.style,
            req.preferred_colours,
            req.budget_inr,
            req.season,
            req.gender,
            notes=req.notes,
        )
        palette = req.preferred_colours[:4] or ["Cream", "Muted Olive", "Charcoal"]
        prompt = build_fashion_model_prompt(
            occasion=req.occasion,
            style=req.style,
            season=req.season,
            gender=req.gender,
            colours=palette,
            components=components,
            persona=req.persona.model_dump(),
            notes=req.notes,
        )
        img_result = None
        if req.render_image:
            img_result = asyncio.run(generate_fashion_image(prompt, force_regenerate=req.force_regenerate))

        result = {
            "id": f"job-{job_id[:8]}",
            "title": f"Original {req.style.title()} {req.occasion.title()} Concept",
            "occasion": req.occasion,
            "style": req.style,
            "season": req.season,
            "gender": req.gender,
            "persona": req.persona.model_dump(),
            "is_ai_concept": True,
            "colour_palette": palette,
            "estimated_budget_inr": est_total,
            "matched_catalog_total_inr": matched_total,
            "components": components,
            "concept_image_url": img_result.image_url if img_result else None,
            "image_provider": img_result.provider if img_result else "none",
            "image_cached": img_result.cached if img_result else False,
            "image_note": img_result.note if img_result else "Image rendering skipped.",
            "image_error": img_result.error if img_result else None,
            "prompt_text": prompt,
        }
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        now = _now_iso()
        with get_conn() as conn:
            conn.execute(
                "UPDATE background_jobs SET status = 'completed', result_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(result), now, job_id),
            )
            conn.execute(
                """INSERT INTO api_usage_logs (id, provider, endpoint, status_code, latency_ms, error_message, created_at)
                   VALUES (?, ?, '/jobs/outfit', 200, ?, ?, ?)""",
                (str(uuid.uuid4()), result["image_provider"], latency_ms, result["image_error"], now),
            )
    except Exception as exc:
        with get_conn() as conn:
            conn.execute(
                "UPDATE background_jobs SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?",
                (str(exc)[:400], _now_iso(), job_id),
            )


@router.post("/outfit", status_code=202)
def enqueue_outfit_job(
    payload: GenerateOutfitRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    job_id = str(uuid.uuid4())
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO background_jobs (id, user_id, job_type, status, payload_json, created_at, updated_at)
               VALUES (?, ?, 'outfit_generation', 'queued', ?, ?, ?)""",
            (job_id, user["id"], json.dumps(payload.model_dump()), now, now),
        )
    background_tasks.add_task(_run_outfit_job, job_id, payload.model_dump())
    return {"job_id": job_id, "status": "queued"}


@router.get("/{job_id}")
def get_job_status(job_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM background_jobs WHERE id = ? AND user_id = ?", (job_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "job_id": row["id"],
        "job_type": row["job_type"],
        "status": row["status"],
        "result": json.loads(row["result_json"]) if row["result_json"] else None,
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
