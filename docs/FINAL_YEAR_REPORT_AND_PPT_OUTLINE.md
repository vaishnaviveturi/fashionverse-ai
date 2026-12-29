# FASHIONVERSE AI — Final-Year B.Tech Report & PPT Outline

*(All metrics and statuses below reflect verified local runs — no fabricated claims.)*

---

## A. Project Report Chapter Outline

1. **Abstract**
   - FASHIONVERSE AI (*Shop. Create. Visualize. Understand. Choose Sustainably.*) combines curated fashion discovery, SSRF-safe product URL schema mapping, personalized AI styling, iterative AI outfit concept generation matched to catalog products, a parametric 3D runway studio, and Corrective RAG sustainability auditing.
2. **Problem Statement & Objectives**
   - Fragmented fashion discovery vs. sustainability opacity ("greenwashing") vs. poor visualization of complete outfits within budget.
   - Objectives: strict provenance & schema validation, hallucination-resistant sustainability auditing, honest 3D visualization, modular secure RBAC architecture.
3. **Literature Survey & RAG Architecture Comparison**
   - Include full 8-architecture comparison matrix from [RAG_EVALUATION.md](RAG_EVALUATION.md) (Naive, Advanced, Hybrid, Agentic, CRAG, Self-RAG, Graph, Adaptive).
   - Justify **Adaptive + Hybrid Search + Corrective RAG**.
4. **System Architecture & Design**
   - Modular React + TypeScript + Tailwind + Three.js/R3F frontend; FastAPI + Pydantic v2 backend; SQLite local dev mode + **29-table Supabase PostgreSQL + `pgvector` + RLS** cloud migration ([001_supabase_schema.sql](../backend/app/db/migrations/001_supabase_schema.sql)).
   - Canonical Product Schema (`product.v1.schema.json`) with provenance and `null` for missing fields.
   - Consent-gated notification adapters (`WhatsApp`, `Gmail`, `MS Graph`, `Telegram`).
5. **Security & Privacy Design**
   - Reference [SECURITY_AND_DEPLOYMENT.md](SECURITY_AND_DEPLOYMENT.md): salted `scrypt`, JWT RBAC, RLS, SSRF guard (HTTPS port 443 + RFC1918/loopback/metadata IP blocking across redirects), magic-byte image checks, prompt-injection delimiting, one-click biometric deletion.
6. **Implementation Screenshots & Code Walkthrough**
   - Home & Editorial Catalog (`Cream / White / Charcoal / Muted Olive`)
   - Product Detail Modal & Compare Drawer
   - AI Personal Stylist + Outfit Creator & Slot Iteration
   - URL Importer + Canonical JSON Schema Viewer
   - Corrective RAG Sustainability Report (`Verified / Estimated / Unknown`)
   - Lazy-Loaded 3D Runway Studio (`Three.js` 360° orbit + walk animation)
   - Admin Operations Console (RBAC, product CRUD, extraction logs, audit trail)
7. **Testing & Measured Results**
   - **Pytest Backend + RAG + Adapter Suite:** `12 passed, 0 failed` (caught & fixed SSRF `ValueError` subclass swallow bug, `.local` email validation bug, CRAG router keyword miss).
   - **CRAG Retrieval Eval (7-case golden set):** `Hit@3 = 7/7 (1.00)`, `MRR = 1.00` *(state clearly that larger 50+ query sets are needed for statistical generalization)*.
   - **Frontend Build (`tsc -b && vite build`):** `0 errors`, `2,531` modules.
   - **Code-Splitting Impact:** Initial main JS chunk reduced from **`1,238.49 kB` (`350.45 kB` gzip)** → **`338.31 kB` (`103.52 kB` gzip)** (~73% reduction); `StudioView` (`906.04 kB`) lazy-loaded on demand.
   - **Live HTTP Probes:** `/health` healthy, `16` sample catalog items, `/sustainability/audit` returns `5` citations, admin RBAC endpoint returns `403` for customers and `200` for admins.
8. **Honest Limitations & Future Work**
   - Live Supabase, Gemini, Image Gen, VTON, Redis, and notification sends require external API keys configured in `.env`.
   - Parametric Tier 1 3D mannequin used instead of single-photo photorealistic cloth physics (Tier 3 research scope).
   - **1,000 CCU target:** Designed with stateless scaling/caching/rate limiting + `k6` script, **not yet benchmarked on deployed cloud infra**.
   - Pending clarification on `"morphisms"` term; expand Playwright E2E execution & golden RAG eval set.
9. **Conclusion & References**
   - GOTS (`global-standard.org`), OEKO-TEX (`oeko-tex.com`), Textile Exchange (`textileexchange.org`), Fairtrade (`fairtrade.net`), Fashion Revolution (`fashionrevolution.org`).

---

## B. 10-Slide Presentation (PPT) Structure

1. **Title Slide:** FASHIONVERSE AI — *Shop. Create. Visualize. Understand. Choose Sustainably.* (Team, Guide, Dept)
2. **Problem & Motivation:** Greenwashing, fragmented discovery, lack of budget/occasion styling & safe visualization.
3. **Solution Overview:** 4 core pillars + Sustainability RAG + Admin RBAC.
4. **System Architecture:** Client → FastAPI/Pydantic v2 → CRAG/Stylist/SSRF Extractor → Supabase `pgvector` + Adapters.
5. **Canonical Schema & SSRF Security:** Paste URL workflow + real bug caught & fixed during testing.
6. **RAG Evaluation (8 Architectures):** Comparison matrix + why Adaptive Hybrid + CRAG (`Hit@3: 7/7`, `MRR: 1.00` on golden set).
7. **Live Demo Highlights:** AI Stylist, Outfit Creator slot edits, Sustainability Audit modal, 3D Runway Studio.
8. **Engineering & Optimization Results:** `12/12` tests passing, ~73% initial JS bundle reduction via lazy 3D loading.
9. **Honest Limitations & Future Scope:** External API keys, Tier 2/3 VTON/3D cloth physics, `k6` deployed load test.
10. **Conclusion & Q&A:** Demo logins & repository structure.
