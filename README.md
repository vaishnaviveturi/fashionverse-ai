# FASHIONVERSE AI
### *Shop. Create. Visualize. Understand. Choose Sustainably.*

An AI-powered editorial fashion ecosystem built with **React, TypeScript, Tailwind CSS, Framer Motion, Three.js / React Three Fiber**, **Python FastAPI, Pydantic v2**, **Supabase PostgreSQL + `pgvector` + RLS**, **Google Gemini**, and **Adaptive Hybrid + Corrective RAG**.

> **Status Note:** This workspace contains the full modular **backend + frontend + Supabase migration + k6 load test + Pytest suite**. The FastAPI backend is tested and runnable immediately in local SQLite mode with zero cloud keys required. Installing **Node.js LTS** is required locally to install npm packages and run the Vite React/Three.js frontend dev server.

---

## Quick Start — Backend (Ready Now)

```powershell
cd "c:\Users\vaish\OneDrive\Desktop\FSI Project\backend"
pip install -r requirements.txt
Copy-Item .env.example .env   # optional — runs out of the box in local dev mode
python -m uvicorn app.main:app --reload --port 8000
```

- OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/v1/health`
- Run Tests: `python -m pytest -v`

### Demo Accounts (Seeded Locally)
- **Customer:** `demo@fashionverse.app` / `Style@12345`
- **Admin (RBAC):** `admin@fashionverse.app` / `Admin@12345`

---

## Quick Start — Frontend (Requires Node.js LTS)

Node.js was not detected on this machine during setup. Install Node.js LTS (`winget install OpenJS.NodeJS.LTS`), reopen your terminal, then run:

```powershell
cd "c:\Users\vaish\OneDrive\Desktop\FSI Project\frontend"
npm install
Copy-Item .env.example .env
npm run dev
```

Frontend runs at `http://localhost:5173`.

---

## Switching to Supabase Cloud & Live AI Keys

1. Run [001_supabase_schema.sql](backend/app/db/migrations/001_supabase_schema.sql) in your Supabase SQL Editor (creates all 29 normalized tables, `pgvector` columns, FTS indexes, and RLS policies).
2. Set `DATABASE_MODE=supabase`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `GEMINI_API_KEY` in `backend/.env`.
3. Optionally configure `IMAGE_GEN_PROVIDER` / `IMAGE_GEN_API_KEY`, `VTON_PROVIDER` / `VTON_API_KEY`, `REDIS_URL`, and notification provider tokens (WhatsApp / Gmail / MS Graph / Telegram).

---

## Architecture Highlights & Honest Limitations

- **Canonical URL Extraction & SSRF Protection:** Only public HTTPS URLs (port 443) are accepted; private/loopback/metadata IPs are blocked before fetch and on redirects. Extracted `schema.org/Product` / OpenGraph metadata is validated against `CanonicalProduct v1.0.0` with `null` for missing fields.
- **Corrective RAG Sustainability Auditor:** Separates **Verified/Referenced Claims**, **Estimated Material Indicators**, and **Unknown/Undisclosed Fields**, with source citations to GOTS, OEKO-TEX, Textile Exchange, Fairtrade, and Fashion Revolution.
- **AI Outfit Creator vs. Real Products:** Clearly distinguishes *AI-Generated Outfit Concepts* and *Estimated Concept Budgets* from matched catalog products. No stock photos are misrepresented as AI-generated images.
- **3D Runway Studio (Tier 1 Parametric):** Interactive Three.js mannequin with height/shoulder/waist/hip scaling, skin/hair/garment palette previews, Front/Side/Back views, 360° orbit, and runway walk animation. Photorealistic single-photo face-to-3D cloth physics is outside local scope and documented as future work.
- **Load Testing (1,000 CCU Target):** Use [k6_load_test.js](backend/load_tests/k6_load_test.js) against a deployed instance before claiming 1,000-CCU support.
- **Unresolved Requirement:** The term **`"morphisms"`** from the original prompt has not yet been clarified and is intentionally left unassumed.
