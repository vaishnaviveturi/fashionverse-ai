"""Adaptive Hybrid + Corrective RAG (CRAG) service across 5 fashion pipelines."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from app.db.database import get_conn

TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if len(t) > 2]


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    return dot / (norm_a * norm_b) if (norm_a and norm_b) else 0.0


def hybrid_retrieve(query: str, pipeline: str = "sustainability", top_k: int = 4) -> list[dict[str, Any]]:
    """Hybrid keyword + TF cosine retrieval over SQLite KB (swaps directly to pgvector + FTS in Supabase)."""
    q_tokens = _tokenize(query)
    q_counts = Counter(q_tokens)
    q_set = set(q_tokens)

    with get_conn() as conn:
        rows = conn.execute(
            """SELECT c.id, c.content, c.pipeline, s.id AS source_id, s.title, s.publisher, s.source_url, s.trust_tier
               FROM rag_chunks c
               JOIN rag_sources s ON s.id = c.source_id
               WHERE c.pipeline = ?""",
            (pipeline,),
        ).fetchall()

    scored: list[tuple[float, dict[str, Any]]] = []
    for r in rows:
        d_tokens = _tokenize(r["content"] + " " + r["title"])
        d_counts = Counter(d_tokens)
        d_set = set(d_tokens)

        cos_score = _cosine(q_counts, d_counts)
        kw_score = (len(q_set & d_set) / len(q_set)) if q_set else 0.0
        trust_bonus = 0.08 if r["trust_tier"] == "primary_standard" else 0.03
        score = round((0.55 * cos_score) + (0.45 * kw_score) + trust_bonus, 4)

        if score > 0.08:
            scored.append(
                (
                    score,
                    {
                        "chunk_id": r["id"],
                        "source_id": r["source_id"],
                        "title": r["title"],
                        "publisher": r["publisher"],
                        "source_url": r["source_url"],
                        "trust_tier": r["trust_tier"],
                        "content": r["content"],
                        "relevance_score": score,
                    },
                )
            )

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:top_k]]


def audit_product_sustainability(product: dict[str, Any]) -> dict[str, Any]:
    """Corrective RAG sustainability audit: separates Verified, Estimated, and Unknown fields honestly."""
    materials: list[str] = product.get("materials") or []
    certs: list[str] = product.get("certifications") or []
    mat_text = " ".join(materials).lower()

    query = f"{' '.join(materials)} {' '.join(certs)} sustainability labour supply chain water carbon"
    retrieved = hybrid_retrieve(query, pipeline="sustainability", top_k=5)

    verified_claims: list[dict[str, str]] = []
    estimated_indicators: list[dict[str, str]] = []
    unknown_fields: list[str] = [
        "Tier 2/3 factory labour audit & living-wage disclosures",
        "Exact cradle-to-gate carbon footprint (kg CO2e per garment)",
        "Exact dyeing wastewater discharge metrics",
    ]

    # Material-level grounded indicators (citing Textile Exchange / GOTS benchmarks)
    if not materials:
        unknown_fields.insert(0, "Raw material / fabric composition")
    else:
        if any(k in mat_text for k in ("linen", "hemp")):
            estimated_indicators.append({
                "indicator": "Lower-impact bast fibre",
                "status": "favorable",
                "detail": "Linen/hemp typically require less irrigation and fewer synthetic pesticides than conventional cotton (Textile Exchange benchmark).",
            })
        if any(k in mat_text for k in ("lyocell", "tencel")):
            estimated_indicators.append({
                "indicator": "Closed-loop cellulose fibre",
                "status": "favorable",
                "detail": "Lyocell/Tencel systems recover >99% of spinning solvent compared with conventional uncertified viscose.",
            })
        if "organic cotton" in mat_text:
            if any("gots" in c.lower() for c in certs):
                verified_claims.append({
                    "claim": "Organic fibre reference noted (demo/sample record — verify license number live)",
                    "standard": "GOTS",
                })
            else:
                estimated_indicators.append({
                    "indicator": "Unverified 'organic cotton' claim",
                    "status": "caution",
                    "detail": "No GOTS license number or transaction certificate is attached; treat as self-declared until independently verified.",
                })
        if "polyester" in mat_text:
            is_recycled = "recycled" in mat_text
            estimated_indicators.append({
                "indicator": "Synthetic microfibre risk",
                "status": "caution" if is_recycled else "high_impact",
                "detail": (
                    "Recycled polyester lowers virgin fossil demand but still sheds synthetic microfibres during laundering."
                    if is_recycled
                    else "Conventional virgin polyester is petroleum-derived, energy-intensive, and sheds synthetic microplastics."
                ),
            })
        if "conventional cotton" in mat_text:
            estimated_indicators.append({
                "indicator": "Conventional cotton water/chemical load",
                "status": "caution",
                "detail": "Conventional cotton can carry high irrigation and synthetic pesticide loads depending on region.",
            })

    if certs:
        for c in certs:
            if "oeko-tex" in c.lower():
                verified_claims.append({
                    "claim": f"{c} — covers harmful chemical residue testing only (not organic farming or wages).",
                    "standard": "OEKO-TEX Standard 100",
                })
            elif "fair trade" in c.lower():
                verified_claims.append({
                    "claim": f"{c} — reference to social/labour standard (verify live certificate ID).",
                    "standard": "Fairtrade",
                })
            elif "gots" not in c.lower():
                verified_claims.append({"claim": c, "standard": "Self-declared / Reference"})
    else:
        unknown_fields.append("Third-party sustainability certifications (e.g., GOTS, OEKO-TEX, Fairtrade)")

    # CRAG confidence grading
    if not materials or len(retrieved) == 0:
        confidence = "insufficient_data"
    elif product.get("is_sample_data"):
        confidence = "medium" if certs else "low"
    else:
        confidence = "low"  # Imported unverified URL pages never receive 'high' without audited certs

    suggestions = [
        "Verify exact certification license numbers on the issuing body's public database (GOTS / OEKO-TEX).",
        "Wash cold, line dry, and repair seams to extend life past 30+ wears and reduce footprint per wear.",
        "Compare against natural lower-impact fabrics (linen, hemp, closed-loop lyocell) within your budget.",
    ]

    if product.get("verification_status") == "sample_seed":
        overview = (
            "Audited using FASHIONVERSE Corrective RAG against curated Textile Exchange, GOTS, OEKO-TEX, "
            "and Fairtrade criteria. Because this is a sample catalog item, claims require live certificate verification before commercial reliance."
        )
    else:
        overview = (
            "Audited from available product metadata via Corrective RAG. Missing supply-chain fields are explicitly flagged "
            "as Unknown rather than estimated."
        )

    return {
        "product_id": product["id"],
        "product_title": product["title"],
        "confidence_level": confidence,
        "overview": overview,
        "verified_claims": verified_claims,
        "estimated_indicators": estimated_indicators,
        "unknown_fields": unknown_fields,
        "improvement_suggestions": suggestions,
        "citations": [
            {
                "title": r["title"],
                "publisher": r["publisher"],
                "source_url": r["source_url"],
                "trust_tier": r["trust_tier"],
                "relevance_score": r["relevance_score"],
                "excerpt": r["content"],
            }
            for r in retrieved
        ],
    }
