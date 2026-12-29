"""Adaptive Hybrid + Corrective RAG (CRAG) state graph.

Structured as explicit nodes (route -> retrieve -> grade -> respond/abstain)
matching LangGraph semantics without requiring heavy runtime deps when running locally.
Can be wrapped directly in langgraph.graph.StateGraph when langgraph is installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.rag_service import hybrid_retrieve

PipelineName = Literal["sustainability", "style", "size_fit", "fashion", "product"]


@dataclass
class CRAGState:
    query: str
    pipeline: PipelineName | None = None
    retrieved: list[dict[str, Any]] = field(default_factory=list)
    evidence_grade: Literal["sufficient", "weak", "insufficient"] = "insufficient"
    confidence_level: Literal["high", "medium", "low", "insufficient_data"] = "insufficient_data"
    trace: list[str] = field(default_factory=list)
    answer: str = ""


def route_node(state: CRAGState) -> CRAGState:
    """Adaptive routing: choose the right isolated RAG pipeline from query intent."""
    if not state.pipeline:
        low = state.query.lower()
        if any(
            k in low
            for k in (
                "gots", "oeko", "carbon", "water", "labour", "labor", "ethic",
                "sustain", "polyester", "linen", "hemp", "lyocell", "cotton",
                "fairtrade", "supply chain", "transparen", "organic", "recycled",
                "factory", "footprint", "microplastic", "microfibre", "30 times", "certif",
                "tier 2", "care practices", "washing cold", "repairing", "audit",
            )
        ):
            state.pipeline = "sustainability"
        elif any(k in low for k in ("size", "fit", "proportion", "wide-leg", "oversized")):
            state.pipeline = "size_fit"
        else:
            state.pipeline = "style"
    state.trace.append(f"route -> {state.pipeline}")
    return state


def retrieve_node(state: CRAGState, top_k: int = 4) -> CRAGState:
    state.retrieved = hybrid_retrieve(state.query, pipeline=state.pipeline or "sustainability", top_k=top_k)
    state.trace.append(f"retrieve -> {len(state.retrieved)} chunks")
    return state


def grade_node(state: CRAGState) -> CRAGState:
    """Corrective RAG relevance grader: prevents fabricating unsupported claims."""
    if not state.retrieved:
        state.evidence_grade = "insufficient"
        state.confidence_level = "insufficient_data"
    else:
        top_score = state.retrieved[0]["relevance_score"]
        if top_score >= 0.42:
            state.evidence_grade = "sufficient"
            state.confidence_level = "high"
        elif top_score >= 0.24:
            state.evidence_grade = "weak"
            state.confidence_level = "medium"
        else:
            state.evidence_grade = "insufficient"
            state.confidence_level = "low"
    state.trace.append(f"grade -> {state.evidence_grade} ({state.confidence_level})")
    return state


def synthesize_node(state: CRAGState) -> CRAGState:
    if state.evidence_grade == "insufficient":
        state.answer = (
            "Insufficient grounded evidence in the curated knowledge base to answer confidently. "
            "No unsupported claims have been fabricated."
        )
    else:
        publishers = sorted({c["publisher"] for c in state.retrieved if c.get("publisher")})
        state.answer = (
            f"Grounded in {len(state.retrieved)} retrieved passage(s) from {', '.join(publishers)}. "
            "Review cited excerpts for exact criteria and disclosures."
        )
    state.trace.append("synthesize -> done")
    return state


def run_crag_pipeline(query: str, pipeline: PipelineName | None = None, top_k: int = 4) -> CRAGState:
    """Execute the full Adaptive + Hybrid + CRAG graph deterministically."""
    state = CRAGState(query=query, pipeline=pipeline)
    state = route_node(state)
    state = retrieve_node(state, top_k=top_k)
    state = grade_node(state)
    state = synthesize_node(state)
    return state
