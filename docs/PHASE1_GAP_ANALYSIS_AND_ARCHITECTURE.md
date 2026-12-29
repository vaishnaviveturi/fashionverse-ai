# FASHIONVERSE AI — Phase 1: Reference Comparison, Gap Analysis & Upgrade Architecture

**Project:** `C:\Users\vaish\OneDrive\Desktop\FASHIONVERSE-AI`  
**Reference:** `https://strata-ai-mckm.onrender.com/#/login` (accessed publicly; **no credentials bypass, no colors/branding copied**)  
**Phase Status:** Phase 1 complete — **zero application code modified**; awaiting approval for Phase 2.

---

## 1. Reference Website Analysis (Accessible Scope Only)

`Strata AI` is a private-workspace auth portal (HTTP `200`, `0` console/network errors). Public routes inspected: `#/login`, `#/register`, `#/forgot`, and the `Help` modal.

| Area | Accessible Reference Pattern (Strata AI) | Adapted Equivalent for FASHIONVERSE AI |
|---|---|---|
| **Auth Layout** | Split 2-column portal (role-adaptive visual/summary panel + centered auth form); collapses cleanly on narrow viewports | Dedicated cream/charcoal/olive fashion auth page + modal keeping FashionVerse branding (do **not** copy Strata palette) |
| **Role Selector** | 4 role cards (`User`, `Developer`, `Admin`, `Super Admin`) switching portal preview & submit CTA | Adapted roles: `Customer`, `Stylist / Auditor`, `Admin`, `Super Admin` (strictly enforced server-side & DB RLS) |
| **Password UX** | Show/hide toggle, confirm password, min-length guidance, `Remember my email` | Add password visibility toggle, confirm password, min 12-char policy option, remember email |
| **Forgot / Reset** | `#/forgot` route with Role + Email + one-time Recovery Code + New/Confirm Password | Implement hashed one-time recovery-code password reset flow (`POST /auth/forgot` + `/auth/reset`) |
| **Self-Registration** | Restricted to lowest-privilege role (`User` only) | Already enforced (`customer` only); keep server-side enforcement |
| **Account Help** | Accessible `Help` modal explaining roles, recovery codes, data handling | Add Account & Privacy Help drawer explaining consent, sample vs. real data, recovery codes |
| **Inaccessible (Behind Login)** | Authenticated dashboards, docs, repo/dep maps, AI code Q&A, access/API key manager, team sessions, Settings | *Not guessed or claimed.* Fashion equivalents defined directly from your Master Prompt below |

> If you have authorized demo credentials for Strata AI and want authenticated screens inspected too, share them before Phase 2.

---

## 2. Current FASHIONVERSE AI Implementation vs. Master Prompt Gap Analysis

| Requirement | Current Status | Concrete Gap to Close | Target Phase |
|---|---|---|---|
| **Branding & Theme** | Cream/White/Charcoal/Muted Olive editorial UI | Missing **Light / Dark mode** toggle, bubble micro-interactions, Context API state store | Phase 2 |
| **Responsive + PWA** | Mobile drawer, bottom quick-nav, `manifest.webmanifest`, `sw.js`, PNG icons | Needs Playwright mobile viewport verification & offline polish | Phase 2 / 9 |
| **Frontend Architecture** | React 18 + TS + Tailwind + lazy `StudioView` + `ErrorBoundary` | Add shared `AuthContext` / `ThemeContext` / `CatalogContext` + custom hooks (`useAuth`, `useCatalog`, `useTheme`) | Phase 2 |
| **Auth & Roles** | Register, login, JWT, salted `scrypt`, `customer`/`admin`/`auditor` | Missing **forgot/reset password**, **show/hide + confirm password**, **remember email**, **session/activity log**, **Super Admin** role, backend role-management UI | Phase 2 / 3 |
| **Plugin & API Key Mgmt** | Read-only env boolean flags in Admin Overview | Missing DB-backed **encrypted integration registry** (add/edit/validate/disable, usage limits, error counts, admin-only secrets) | Phase 3 |
| **Database** | 20 SQLite tables + 29-table Supabase SQL (`pgvector` + RLS) | Add `subcategories`, `integration_configs`, `api_usage_logs`, `password_reset_tokens`, `reviews`, `payments`, `returns`, `activity_logs` | Phase 3 |
| **Gender & Category Separation** | `women` (7), `men` (4), `unisex` (5); 7 flat categories | **Missing `kids` (boys & girls)**, **missing subcategories**, missing `sports/gym`, wishlist/cart/compare category filter preservation, admin category/subcategory CRUD | Phase 5 |
| **AI Stylist & Outfit Creator** | Working API + persona fields + Pollinations free / AI Horde fallback + disk cache | **Live AI Horde fallback timed out at 65s** during browser Test 3; prompt-compaction fix written but unverified live; Pollinations free tier adds watermark & ~1 req/45s limit; needs async background jobs + retry UX | Phase 4 |
| **E-Commerce & Filters** | 16 Pexels-backed sample items, search, category, gender, price sort, wishlist, bag, sandbox checkout, compare drawer | Missing **brand/size/colour/material/occasion/style/sustainability/availability** backend filters, **returns/cancellations**, real **reviews**, full URL-import UI refinement | Phase 5 |
| **AI Fashion Twin & 3D** | `human_model.glb` (`Michelle.glb`) + `xbot.glb` walk-cycle rig + 360° orbit | Honest limitation: `Michelle.glb` plays `SambaDance`/`TPose` & `xbot.glb` is robotic mannequin—not realistic garment draping; needs better CC0 clothed fashion assets if available + clearer 2D vs. 3D try-on label | Phase 6 |
| **RAG (8 Architectures)** | Evaluated in [RAG_EVALUATION.md](RAG_EVALUATION.md); Adaptive + Hybrid + CRAG implemented (`Hit@3: 7/7`, `MRR: 1.00` on 7-case set) | Expand golden eval set (30–50+ queries), add reranking & product/sizing KB chunks, connect live `pgvector` + `Sentence Transformers` when moving to Supabase | Phase 7 |
| **Recommendation Ranking** | Multi-factor score + diversity pass + feedback endpoint | Surface **explicit score breakdown** in UI (preference, budget, occasion, trend, sustainability) & consume `recommendation_feedback` weights dynamically | Phase 7 |
| **External Integrations** | Consent-gated dry-run adapters for WhatsApp, Gmail, MS Graph, Telegram (`adapters.py`) | Wire to Admin Integration Registry + user channel preferences + live send triggers on orders/alerts (requires user API keys/verification) | Phase 8 |
| **Security & Encryption** | `scrypt`, JWT, RBAC, SSRF guard, magic-byte upload check, prompt delimiters, biometric delete, headers, rate limit | Add encrypted-at-rest API key storage (`Fernet` via master env secret), CSRF review, Git checkpoints, full security test pass | Phase 3 / 9 |
| **1,000 CCU Scalability** | Stateless FastAPI design + `k6_load_test.js` written | **NOT yet verified via k6**; `k6`, `redis`, and `git` CLI not installed; add Redis cache adapter + background worker queue before load testing | Phase 9 |
| **Morphisms** | Flagged unresolved in `/api/v1/health` | **Clarification required before design/coding (see Section 4)** | Hold |

---

## 3. Target Upgrade Architecture (Incremental — Reusing Existing Project)

```text
React 18 + TS + Tailwind (Light/Dark Cream-Charcoal-Olive + Context API + Custom Hooks + PWA + Lazy 3D)
   │  REST (HTTPS / Bearer JWT / Strict Pydantic v2)
FastAPI Modular Backend (Auth/RBAC · Integrations Registry · Catalog/Kids/Subcats · SSRF Extractor
                         · Async AI Job Queue · Image Gen w/ Cache · Stylist/Ranker · CRAG · Notifications)
   │
Data Layer: SQLite (local dev) ──► Supabase PostgreSQL + pgvector + RLS (production) + Optional Redis Cache
```

**Selected RAG Architecture:** **Adaptive + Hybrid Search + Corrective RAG (CRAG)** across 5 isolated pipelines (`fashion`, `product`, `sustainability`, `size_fit`, `style`), justified over Naive/Self/Graph/full-Agentic RAG in [RAG_EVALUATION.md](RAG_EVALUATION.md).

---

## 4. Morphisms Requirement (Explicitly Unresolved)

Per your instructions, **`"morphisms"` is NOT assumed to mean microservices** or any other pattern. Please confirm which meaning you intend before we design that module:
- **Option A:** Functional/category-theoretic code architecture (pure data transformations/pipelines).
- **Option B:** UI/UX morphing transitions (shared-element motion between cards, modals, views).
- **Option C:** 3D avatar/garment body-morph targets (real-time blend shapes for measurements).
- **Option D:** Something else — please describe briefly.

---

## 5. External API Requirements & Costs (None Added Automatically)

| Service | Free / Zero-Key Option | Paid / Production Cost Driver | Current State |
|---|---|---|---|
| **Image Gen (`pollinations`)** | \$0/no key (watermark, soft faces, ~1 req/45s) | Paid key removes limits/watermark | Active default |
| **Image Gen (`aihorde` fallback)** | \$0 anonymous (variable 30–90s+ queue) | Free account kudos improve priority | Active fallback |
| **Hugging Face / Gemini Image / OpenAI** | HF has limited free inference quota | Gemini/OpenAI billed per image/token | Inactive (needs approval + key) |
| **Supabase (PG + `pgvector` + Auth + Storage)** | Generous free tier | Pro plan ~\$25/mo | SQL migration ready |
| **Redis (Upstash)** | Free dev tier | Volume-based | Adapter ready in Phase 3/9 |
| **WhatsApp / Gmail / Outlook / Telegram** | Telegram Bot free; others need app review | WhatsApp charges per conversation | Dry-run adapters built |

---

## 6. Phased Upgrade Roadmap (Waiting Approval for Phase 2)

- **Phase 1 (Now — Complete):** Reference inspection, gap analysis, architecture, `PROGRESS.md`.
- **Phase 2:** Light/Dark theme + Context API/hooks + Strata-inspired auth portal UX (role cards, show/hide, confirm pw, `#/forgot` recovery-code flow, Help modal, account settings) + mobile polish.
- **Phase 3:** Encrypted Admin Plugin & API Key Management + expanded DB tables/migrations + background AI job queue + activity logs + Super Admin RBAC.
- **Phase 4:** Reliable AI outfit & persona model pipeline (verify compacted Pollinations + faster retries + async polling UX + Stylist 10-step flow).
- **Phase 5:** Mandatory **Women / Men / Unisex / Kids (Boys & Girls)** + subcategory separation, full multi-facet backend filters, reviews, returns/cancellations, URL extraction polish.
- **Phase 6:** AI Fashion Twin enhancements, improved 3D assets (if CC0 fashion-clad models available), clear 2D vs. 3D try-on separation.
- **Phase 7:** Expanded RAG (30+ golden eval queries, product/size/fit KB, reranker) + explainable feedback-weighted recommendation ranking.
- **Phase 8:** Admin-configurable WhatsApp, Gmail, Outlook, Telegram wiring & consent triggers.
- **Phase 9:** Security audit, Pytest + Playwright execution, install/run `k6` load tests (actual throughput, P95, error rate).
- **Phase 10:** Deployment configs (`Dockerfile`, `vercel.json`, `render.yaml`) & final documentation.

### Approval Needed Before Starting Phase 2
1. Confirm **approval to start Phase 2** (frontend Context/hooks, Light/Dark Cream-Charcoal-Olive theme, upgraded auth portal UX with Forgot Password/Recovery Code & Account Help).
2. Clarify **`"morphisms"`** (Option A/B/C/D above).
3. Optional: share authorized **Strata AI demo credentials** if you want authenticated screens analyzed, and let me know if you want **Git** installed for checkpoints (`git` CLI is currently missing on this PC).
