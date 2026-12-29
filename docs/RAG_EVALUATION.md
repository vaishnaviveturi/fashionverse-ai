# FASHIONVERSE AI — RAG Architecture Evaluation Report

This document fulfills the Phase 1/7 deliverable comparing all **eight RAG architectures** and documenting the chosen production pipeline.

| # | Architecture | Accuracy | Retrieval Quality | Cost | Latency | Complexity | Explainability | Scalability | Fashion Suitability |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **Naive RAG** | Low–Med | Low (misses exact certs, SKUs, fabric %) | Very Low | Very Low | Very Low | Low | High | Weak for sustainability & budget filtering |
| 2 | **Advanced RAG** (rewrite + rerank) | Med–High | High | Low–Med | Med | Med | Med | High | Strong for styling Q&A |
| 3 | **Hybrid Search RAG** (vector + FTS/BM25 + metadata) | **High** | **Very High** | Low–Med | Low–Med | Med | **High** | **High** | **Best base retriever** for exact materials & certifications |
| 4 | **Agentic RAG** (multi-step tool loops) | High | High | High | High | High | Med | Med | Use selectively for multi-domain stylist requests |
| 5 | **Corrective RAG (CRAG)** | **Very High** | **Very High** | Med | Med | Med–High | **Very High** | High | **Essential** to prevent hallucinated eco-claims |
| 6 | **Self-RAG** | High | High | High | High | Very High | High | Low–Med | Fragile on closed third-party LLM APIs |
| 7 | **Graph RAG** | High (multi-hop) | High on brand→tier→cert chains | High | High | Very High | High | Med | Future upgrade for Tier 2/3 supply chain graphs |
| 8 | **Adaptive RAG** | **Very High** | High | **Optimized** | **Optimized** | Med | High | **High** | Routes simple queries fast, audits via CRAG |

## Selected Architecture: **Adaptive + Hybrid Search + Corrective RAG**
- **5 isolated pipelines:** `sustainability`, `style`, `size_fit`, `fashion`, `product`.
- **Local implementation:** TF cosine + exact keyword overlap + trust-tier weighting ([rag_service.py](../backend/app/services/rag_service.py)).
- **Supabase production swap:** PostgreSQL `pgvector` HNSW cosine similarity + `tsvector` GIN full-text search + metadata filters (`pipeline`, `trust_tier`).
- **Hallucination safeguard:** Every sustainability report explicitly separates **Verified/Referenced Claims**, **Estimated Material Indicators**, and **Unknown/Undisclosed Fields** with clickable citations to primary standards (`GOTS`, `OEKO-TEX`, `Textile Exchange`, `Fairtrade`, `Fashion Revolution`).
