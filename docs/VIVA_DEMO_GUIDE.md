# FASHIONVERSE AI — Final-Year Viva & Demo Walkthrough

## Suggested 5-Minute Live Demo Flow
1. **Home & Editorial Catalog:** Highlight the custom cream/charcoal/muted-olive design system, gender/category/price filters, and the transparent **Sample Seed** labeling (no fabricated live merchant claims).
2. **Paste Product URL & JSON Schema:** Open *Paste URL* → click **View JSON Schema** (`CanonicalProduct v1.0.0`) → explain **SSRF protection** (HTTPS-only, blocks private/loopback/metadata IPs) and demonstrate the **Manual Entry Fallback** for bot-protected retailers.
3. **AI Personal Stylist:** Run *"I need a pastel traditional-modern wedding outfit with minimal jewellery under ₹5,000."* Show parsed intent, engine label (`local_rules_kb` vs. live `gemini:*`), multi-outfit composition, and budget fit.
4. **Create an Outfit (AI-to-Commerce Matching):** Generate an office or wedding concept → point out how **AI Concept & Estimated Budget** are clearly separated from **Matched Catalog Products**. Click **Make it darker** / **Swap footwear** to demonstrate iterative slot editing.
5. **Sustainability Auditor (Corrective RAG):** Click **Audit** on *Relaxed Utility Cargo Trousers* (cotton-polyester) vs. *Relaxed Single-Breasted Linen Blazer* (100% linen). Show **Verified / Estimated / Unknown Fields**, confidence badge, and clickable GOTS / OEKO-TEX / Textile Exchange / Fairtrade citations.
6. **3D Runway Studio (Three.js):** Click **3D** on any product → orbit 360°, switch Front/Side/Back views, adjust height/shoulders/waist/hips sliders, toggle runway walk, and demonstrate the **consent-gated reference photo preview**.
7. **Auth, Commerce & Admin RBAC:** Sign in as `demo@fashionverse.app` (`Style@12345`), place a sandbox order, inspect *Profile → Orders / Privacy & Consent* → then sign in as `admin@fashionverse.app` (`Admin@12345`) to view **Admin Operations Console** (overview stats, catalog CRUD, extraction logs, audit logs).

## Smart Answers to Likely Evaluator Questions
- **Why Supabase `pgvector` instead of a separate vector DB?** One managed database handles relational data, Row-Level Security, ACID joins with price/category filters, and vector similarity—reducing operational complexity and failure modes.
- **How do you prevent sustainability hallucinations?** Corrective RAG separates verified claims from estimated material benchmarks and explicitly outputs *Unknown / Insufficient Disclosure* for missing Tier 2/3 labour, carbon, or dye data.
- **Can this handle 1,000 concurrent users?** The architecture is designed for horizontal stateless scaling, caching, and rate limiting, and includes `backend/load_tests/k6_load_test.js`—we explicitly avoid claiming 1,000 CCU until real deployed load testing proves it.
- **Why parametric 3D avatar instead of photorealistic photo-to-3D cloth physics?** Accurate single-photo rigged 3D garment physics is an open multi-GPU research problem; we deliver a truthful, responsive Three.js runway studio (Tier 1) plus a clean adapter for external 2D VTON APIs (Tier 2).
