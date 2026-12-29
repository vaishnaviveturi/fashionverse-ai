"""Sustainability & Ethical Auditor (Adaptive Hybrid + CRAG) endpoints."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.api.v1.catalog import serialize_product
from app.db.database import get_conn
from app.services.rag.crag_graph import run_crag_pipeline
from app.services.rag_service import audit_product_sustainability

router = APIRouter(prefix="/sustainability", tags=["Sustainability RAG"])


@router.get("/audit/{product_id}")
def audit_product(product_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Product not found.")

    product = serialize_product(row)
    report = audit_product_sustainability(product)

    with get_conn() as conn:
        conn.execute(
            """INSERT INTO sustainability_reports (
                id, product_id, confidence_level, overview,
                verified_claims_json, estimated_indicators_json, unknown_fields_json, citations_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()),
                product_id,
                report["confidence_level"],
                report["overview"],
                json.dumps(report["verified_claims"]),
                json.dumps(report["estimated_indicators"]),
                json.dumps(report["unknown_fields"]),
                json.dumps(report["citations"]),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
    return report


@router.get("/sources")
def list_rag_sources() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM rag_sources ORDER BY pipeline, title").fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/query")
def query_rag_knowledge(
    q: str = Query(..., min_length=2, max_length=400),
    pipeline: str = Query(default="sustainability", pattern="^(sustainability|style|size_fit|fashion|product)$"),
) -> dict[str, Any]:
    state = run_crag_pipeline(q, pipeline=pipeline, top_k=5)  # type: ignore[arg-type]
    return {
        "query": q,
        "pipeline": state.pipeline,
        "evidence_grade": state.evidence_grade,
        "confidence_level": state.confidence_level,
        "trace": state.trace,
        "answer": state.answer,
        "citations": state.retrieved,
    }
