"""Quantitative RAG Retrieval & Corrective Abstention Evaluation Suite."""

from __future__ import annotations

import asyncio

from app.db.database import init_db
from app.services.notifications.adapters import dispatch_notification
from app.services.rag.crag_graph import run_crag_pipeline

init_db()

GOLDEN_CASES = [
    ("Does GOTS prohibit toxic heavy metals and azo dyes?", "sustainability", "src-gots"),
    ("GOTS organic fibre minimum 70 percent grade requirement", "sustainability", "src-gots"),
    ("What does OEKO-TEX Standard 100 test for?", "sustainability", "src-oeko-tex"),
    ("Compare linen hemp and polyester microplastics environmental impact", "sustainability", "src-textile-exchange"),
    ("Does closed-loop lyocell Tencel recover spinning solvent?", "sustainability", "src-textile-exchange"),
    ("Recycled polyester microplastic shedding laundering disclosure", "sustainability", "src-textile-exchange"),
    ("Conventional cotton irrigation freshwater pesticide load", "sustainability", "src-textile-exchange"),
    ("What is required for ethical labour living wage assessment?", "sustainability", "src-fairtrade"),
    ("Are Tier 2 factory labour audits disclosed on product pages?", "sustainability", "src-fairtrade"),
    ("How does supply chain transparency and wearing 30 times help?", "sustainability", "src-fashion-rev"),
    ("Care practices washing cold air drying repairing seams", "sustainability", "src-fashion-rev"),
    ("What pastel colours suit daytime weddings and receptions?", "style", "src-style-guide"),
    ("Neutral cream olive charcoal capsule layering palette", "style", "src-style-guide"),
    ("How to balance proportions with wide-leg trousers?", "size_fit", "src-fit-guide"),
]


def test_crag_retrieval_quality_metrics():
    hits_at_3 = 0
    mrr_sum = 0.0

    for query, expected_pipeline, expected_source in GOLDEN_CASES:
        state = run_crag_pipeline(query, top_k=4)
        assert state.pipeline == expected_pipeline, f"Wrong route for '{query}': {state.pipeline}"
        ranked_sources = [c["source_id"] for c in state.retrieved]
        if expected_source in ranked_sources[:3]:
            hits_at_3 += 1
        if expected_source in ranked_sources:
            rank = ranked_sources.index(expected_source) + 1
            mrr_sum += 1.0 / rank

    hit_rate = hits_at_3 / len(GOLDEN_CASES)
    mrr = mrr_sum / len(GOLDEN_CASES)
    assert hit_rate >= 0.85, f"Expected Hit@3 >= 0.85, got {hit_rate:.2f}"
    assert mrr >= 0.75, f"Expected MRR >= 0.75, got {mrr:.2f}"


def test_crag_abstains_on_unrelated_query():
    state = run_crag_pipeline("quantum chromodynamics quarks collider physics", pipeline="sustainability")
    assert state.confidence_level in ("insufficient_data", "low")
    assert "No unsupported claims" in state.answer or "Insufficient" in state.answer


def test_notification_adapters_respect_consent_and_dry_run():
    no_consent = asyncio.run(
        dispatch_notification("telegram", "12345", "Test", "Body", user_consented=False)
    )
    assert no_consent.sent is False
    assert no_consent.mode == "blocked_no_consent"

    dry_run = asyncio.run(
        dispatch_notification("whatsapp", "+919999999999", "Order", "Confirmed", user_consented=True)
    )
    assert dry_run.sent is False
    assert dry_run.mode == "dry_run"
