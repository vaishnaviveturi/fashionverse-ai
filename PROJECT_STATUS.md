# FASHIONVERSE AI — Project Status

**Updated:** 2026-12-30  
**Project root:** `C:\Users\vaish\OneDrive\Desktop\FASHIONVERSE-AI`  
**Original backup (untouched):** `C:\Users\vaish\OneDrive\Desktop\FSI Project`  
**GitHub repository:** https://github.com/vaishnaviveturi/fashionverse-ai  
**Public website URL:** https://fashionverse-ai.vercel.app  
**Requirements matrix:** [REQUIREMENTS_COMPLIANCE.md](REQUIREMENTS_COMPLIANCE.md)  
**ComfyUI setup guide:** [docs/COMFYUI_WINDOWS_AMD_SETUP.md](docs/COMFYUI_WINDOWS_AMD_SETUP.md)

## Verified Final Baseline

- **Backend `python -m pytest -q`:** **28 / 28 passed** (`12.73s`).
- **Frontend `tsc -b && vite build`:** **0 errors** (`dist/assets/StudioView` `15.91 kB`, main `index.js` `421.09 kB`).
- **Live production checks (`https://fashionverse-ai.vercel.app`):**
  - `GET /` → `200 OK`
  - `GET /api/v1/health` → `200 OK` (`cod_checkout: true`, `image_gen: true`, `comfyui: false`)
  - `GET /api/v1/payments/status` → `200 OK` (`payment_mode: "cod_only"`, `online_payments_enabled: false`)
  - `GET /api/v1/creator/image-status` → `200 OK` (`primary_provider: "pollinations"`, `classic_free`, `max_retries: 2`, `max_concurrency: 2`)
  - `GET /api/v1/sellers/me` → `401 Authentication required.`
  - `GET /api/v1/catalog/products?page_size=25` → `200 OK` (`total: 20` labelled `sample_seed` items)

## Completed Final Fixes

- **5-role RBAC:** `customer`, `seller`, `admin`, `auditor`, `super_admin`.
- **Multi-vendor Marketplace:** `sellers` table, `POST /sellers/register`, `GET /sellers/me`, `POST/DELETE /sellers/products`, `GET /sellers/orders`, admin approval tab (`PATCH /admin/sellers/{id}/status`), and `10%` platform commission computed only from `COLLECTED` COD orders.
- **COD-ONLY Checkout & Address CRUD:** `POST /api/v1/orders/cod-checkout` (atomic stock deduction, idempotency, coupons, `payment_status='PENDING'`), `POST /api/v1/admin/orders/{id}/cod-collected` (`COLLECTED`), cancel restores stock, Add/Edit/Delete/Select delivery addresses in `App.tsx`, online payments disabled.
- **Pollinations Resilience & Free Local ComfyUI:** `Retry-After` parsing, cooldowns, exponential backoff, permanent HTTP error cutoff, concurrency queue, in-flight deduplication, cache, binary image signature validation, invalid anonymous AI Horde key removed, and local ComfyUI API adapter (`COMFYUI_ENABLED`, `COMFYUI_URL`, `COMFYUI_CHECKPOINT`).
- **Production API Safety:** `frontend/src/lib/api.ts` never falls back to `localhost` in production builds.

## Remaining External Blockers / Missing Credentials

- **Supabase PostgreSQL (no `backend/.env` exists locally):** Missing `DATABASE_MODE=supabase`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` — Vercel currently runs ephemeral `/tmp` SQLite until a Supabase adapter is connected.
- **ComfyUI local service:** Not enabled (`COMFYUI_ENABLED=false`) and not verified running locally on `127.0.0.1:8188`. Requires your Windows 11 PC to remain switched on.
- **Optional keys (not set):** `INTEGRATION_ENCRYPTION_KEY`, `JWT_SECRET` (prod), `POLLINATIONS_API_KEY`, `HF_TOKEN`, `GEMINI_API_KEY`, `AI_HORDE_API_KEY`, `VTON_API_KEY`, `VIDEO_GEN_API_KEY`, `REDIS_URL`, `WHATSAPP_*`, `GMAIL_*`, `MS_GRAPH_*`, `TELEGRAM_BOT_TOKEN`.
- **3D Studio:** Photorealistic adult human multi-angle previews only (cartoon GLBs removed per earlier request; no fake cloth physics or photo-to-3D claimed).
- **Load testing:** 1,000 CCU is **not** verified (`k6` is not installed locally).
