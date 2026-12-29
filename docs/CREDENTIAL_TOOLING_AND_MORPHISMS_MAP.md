# FASHIONVERSE AI — Credentials, Tooling, AI/3D & Morphisms Mapping

**Updated:** 2026-12-29  
**Purpose:** Single reference mapping every optional credential, missing local CLI, free-tier AI/3D caveat, and candidate meaning of `"morphisms"` directly to the FashionVerse AI codebase.

---

## 1. Environment Variables & Optional Live Credentials Map

> **Security rule:** Never commit `.env` or paste secret values into frontend code or Git. Leave live Razorpay payments disabled (`ALLOW_LIVE_PAYMENTS=false`, `RAZORPAY_MODE=test`).

| Env Variable | Module / Endpoint | Behavior When Unset | Where to Get It | Cost / Tier |
|---|---|---|---|---|
| `JWT_SECRET` | `app/core/security.py` | Ephemeral random key in `development`; **blocks startup** in `production` (< 32 chars) | Generate locally (`secrets.token_urlsafe(48)`) | Free |
| `INTEGRATION_ENCRYPTION_KEY` | `app/core/security.py`, `api/v1/integrations.py` | Raises `RuntimeError` when saving/reading encrypted admin API keys | Generate with `Fernet.generate_key().decode()` | Free |
| `RAZORPAY_KEY_ID` | `api/v1/payments.py` (`/payments/checkout`, `/payments/verify`) | Returns `503 Service Unavailable` (no fake order created) | Razorpay Dashboard → Test Mode API Keys | Free in test mode |
| `RAZORPAY_KEY_SECRET` | `api/v1/payments.py` (HMAC signature verify + API auth) | Returns `503` | Razorpay Dashboard → Test Mode API Keys | Free in test mode |
| `RAZORPAY_WEBHOOK_SECRET` | `api/v1/payments.py` (`/payments/webhooks/razorpay`) | Returns `503` | Razorpay Dashboard → Webhooks (test mode) | Free in test mode |
| `GEMINI_API_KEY` | `api/v1/stylist.py`, `outfit_creator.py`, `sustainability.py` | Deterministic local stylist + CRAG RAG fallback | Google AI Studio | Free tier / paid quota |
| `SUPABASE_URL` / `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_DB_URL` | `app/core/config.py` (future Postgres/pgvector adapter) | Runs local SQLite (`DATABASE_MODE=sqlite`); setting `supabase` currently fails loudly until adapter is wired | Supabase Dashboard | Free tier / paid |
| `REDIS_URL` | `app/core/config.py` | Uses in-memory rate limits / local disk cache | Upstash Redis / Render Redis | Free tier / paid |
| `HF_TOKEN` | `services/image_gen_service.py` (FLUX inference) | Falls back to free Pollinations / AI Horde (if enabled) or honest note | Hugging Face Settings → Access Tokens | Free tier / paid |
| `IMAGE_GEN_PROVIDER` / `IMAGE_GEN_API_KEY` | `services/image_gen_service.py` | Off by default (`none`) until explicitly configured | Pollinations (free), Gemini, HF, or OpenAI | Varies |
| `WHATSAPP_ACCESS_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID` | `services/notifications/adapters.py` | Honest `dry_run` (consent-gated) | Meta Business Cloud API | Free tier + per-msg fees |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` / `GMAIL_REFRESH_TOKEN` | `services/notifications/adapters.py` | Honest `dry_run` (consent-gated) | Google Cloud OAuth 2.0 | Free quota |
| `MS_GRAPH_CLIENT_ID` / `MS_GRAPH_CLIENT_SECRET` / `MS_GRAPH_TENANT_ID` | `services/notifications/adapters.py` | Honest `dry_run` (consent-gated) | Microsoft Entra App Registration | Free quota |
| `TELEGRAM_BOT_TOKEN` | `services/notifications/adapters.py` | Honest `dry_run` (consent-gated) | Telegram `@BotFather` | Free |

---

## 2. Local CLI & Testing Tools Map

| Tool | Status on This PC | What It Unlocks | Install Command (PowerShell / npm) | Project Target |
|---|---|---|---|---|
| `git` | Not installed | Local commits, branches, checkpoints, pushes | `winget install --id Git.Git -e` | Repo root (`FASHIONVERSE-AI/`) |
| `k6` | Not installed | Real concurrency / P95 latency / error-rate testing for 1,000 CCU target | `winget install --id GrafanaLabs.k6 -e` | Target `/api/v1/health`, `/api/v1/catalog/products`, `/api/v1/stylist/chat` |
| `@playwright/test` | Not installed | Automated E2E browser regression tests (auth, nav, filters, cart, admin) | `cd frontend; npm i -D @playwright/test; npx playwright install chromium` | Frontend (`http://127.0.0.1:5173` or deployed URL) |
| `pytest` | **Installed** (17/17 passing) | Backend unit & integration tests | Already ready | `backend/tests/` |
| `node` / `npm` / `tsc` / `vite` | **Installed** (0 errors) | TypeScript check & production build | Already ready | `frontend/` |

> **Honest note:** Until `k6` is run against a representative deployed environment, **1,000 concurrent users is a design target, not a verified result**.

---

## 3. Free AI Image Generation & 3D Model Caveats Map

| Area | Current Implementation | Honest Limitation | Production Upgrade Path |
|---|---|---|---|
| **AI Outfit Image Gen** | `services/image_gen_service.py` + SHA-256 disk cache (`backend/generated_images/`), Pollinations (zero-key default) + AI Horde anonymous fallback | Pollinations adds a small watermark and rate-limits (~1 req/45s/IP); AI Horde queue can time out; faces can be soft | Configure `HF_TOKEN` (FLUX.1-schnell), `GEMINI_API_KEY` (Imagen), or `OPENAI` key via `.env` / Admin Integrations |
| **Virtual Try-On (VTON)** | Disabled (`VTON_PROVIDER=none`) | No fake overlay claiming realistic garment draping on uploaded user photos | Connect a real VTON provider API with explicit user photo consent & retention controls |
| **3D Human Model Studio** | `frontend/src/features/StudioView.tsx` (lazy Three.js chunk) with real rigged assets `public/models/human_model.glb` (`Michelle.glb`) & `xbot.glb` (walk-cycle rig) | Supports 360° orbit & walking/idle/dance animations with outfit color tinting — **NOT** dynamic 2D-image-to-3D garment cloth physics | Add modular GLB garment meshes or server-side 3D mesh/garment fitting pipeline |
| **Catalog Photography** | 16 representative Pexels sample photos + 4 Kids sample items with honest fallback swatch (`images=[]`) | Sample items are labelled `sample_seed` and blocked from cart/purchase (`409 Conflict`) | Import real merchant feeds or verified product SKUs via Admin Dashboard |

---

## 4. Candidate Mapping for `"morphisms"` (Awaiting Confirmation)

Because `"morphisms"` was not defined in the prompt, it is **never silently replaced with microservices**. Here are the four concrete meanings it could map to in **FASHIONVERSE AI**, alongside what already exists vs. what would be added once you confirm:

| Interpretation | Meaning in This Project | Already Built in Code | Gap / Next Step If Selected |
|---|---|---|---|
| **A. UI / Visual Morphisms** | Layered glassmorphism, neumorphic depth, and morphing view/modal transitions (Starta-inspired UI) | `.fv-glass`, `.fv-layer-panel`, `.fv-pill-active`, Light/Dark palette, collapsible sidebar | Add richer CSS layout-morph animations (`view-transition` / card-to-modal morphs) |
| **B. Schema / Data Morphisms** | Typed structure-preserving transformations across layers (HTML → JSON-LD → `CanonicalProduct` v1.0.0 → DB Row → API DTO → RAG Chunk) | `app/schemas/product.py`, `extraction_service.py`, `serialize_product()` | Add formal morphism registry doc & bidirectional contract tests |
| **C. 3D Body / Garment Morphisms** | Parametric avatar morph targets (shape keys blending height, waist, chest, hips, pose, and garment fit) | Parametric `avatars` table + rigged `human_model.glb` / `xbot.glb` | Replace/augment GLB with morph-target-enabled avatar + measurement sliders |
| **D. Functional / Pipeline Morphisms** | Composable pure transformation stages in AI Stylist, CRAG retrieval, and feedback-weighted ranking | `crag_graph.py` router/retrieve/grade/abstain graph, `recommendation_service.py` breakdown | Document pipeline stage signatures as explicit typed morphisms |

**Next step:** Tell me which letter(s) (**A, B, C, D**, or a custom definition) you meant by `"morphisms"`, and I will implement and label only that exact scope.
