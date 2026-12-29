# FASHIONVERSE AI — Project Status

**Updated:** 2026-12-29  
**Project root:** `C:\Users\vaish\OneDrive\Desktop\FASHIONVERSE-AI`  
**Original backup (untouched):** `C:\Users\vaish\OneDrive\Desktop\FSI Project`  
**GitHub repository:** https://github.com/vaishnaviveturi/fashionverse-ai  
**Vercel production URL:** https://fashionverse-ai.vercel.app (project `prj_nkRdSkBNoGdycuo6TO7dXTSeMZnp`)  
**Requirements matrix:** [REQUIREMENTS_COMPLIANCE.md](REQUIREMENTS_COMPLIANCE.md)

## Verified Baseline (Latest Pass)

- **Backend tests:** `python -m pytest -v` → **18 / 18 passed** (`5.91s`), including new regression test `test_staging_seeds_public_catalog_without_demo_users`.
- **Frontend production build:** `tsc -b && vite build` → **0 errors** (`index.css` `33.75 kB`, `index.js` `396.50 kB` / gzip `117.14 kB`, lazy `StudioView` `976.78 kB`).
- **RAG evaluation:** `Hit@3: 14/14 (1.00)`, `MRR: 1.00`.
- **Critical production bug found & fixed:** Live Vercel (`APP_ENV=staging`) originally returned `items: [], total: 0` for catalog queries because sample products/brands/RAG sources were gated to `development` only. Fixed in `backend/app/db/database.py` so public `sample_seed` catalog, brands, and RAG sources seed in `staging` too (with `stock_qty = 0` strictly enforced and **zero** default dev passwords exposed in staging/production).
- **Morphisms resolved (Section 5.4):** Added `.fv-neumorphic` and `.fv-neumorphic-inset` utilities alongside `.fv-glass`, `.fv-layer-panel`, and `.fv-pill-active` (Light & Dark modes), applied across `CreatorView.tsx` and `StudioView.tsx`, and cleared `unresolved_requirements` in `/api/v1/health`.
- **AI Creator history:** Wired `GET /creator/history` into `CreatorView.tsx` so signed-in users can view and reload saved AI outfits.

## Remaining External Dependencies / Honest Limitations

- **Live database persistence:** Vercel runs ephemeral SQLite in `/tmp/fashionverse_staging.db` (resets on cold start) until `DATABASE_MODE=supabase` Postgres/pgvector adapter is implemented and connected.
- **Payments:** Razorpay test-mode flow is unit-tested with mocked HTTP (`ALLOW_LIVE_PAYMENTS=false`). Live sandbox calls return `503` until `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` are set.
- **AI image gen & VTON:** Free Pollinations/AI Horde image generation is rate-limited/watermarked; `VTON_PROVIDER=none`; 3D Studio uses real rigged GLBs (`human_model.glb`, `xbot.glb`), not dynamic 2D-to-3D cloth physics.
- **Notifications:** WhatsApp, Gmail, Outlook, Telegram run honest consent-gated `dry_run` until credentials are configured.
- **Tooling gaps:** `k6` (1,000 CCU unverified) and `@playwright/test` are not installed locally.
