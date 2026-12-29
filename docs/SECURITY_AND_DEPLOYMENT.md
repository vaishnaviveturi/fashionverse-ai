# FASHIONVERSE AI — Security, Privacy & Deployment Guide

## 1. Security & Privacy Controls Implemented
- **Authentication & RBAC:** Salted `scrypt` password hashing (local mode) / Supabase Auth (cloud mode), signed JWT bearer tokens, strict server-side `require_role("admin")` checks on `/api/v1/admin/*`, plus Supabase **Row-Level Security (RLS)** on all user-owned tables.
- **SSRF Protection (`backend/app/core/ssrf.py`):** Enforces HTTPS-only port 443, rejects embedded credentials, blocks `localhost`/`.local`/`.internal` and RFC1918/loopback/link-local/metadata IPs (`169.254.169.254`) both on initial URL and across redirects, enforces timeout & max response byte caps.
- **Prompt-Injection Defense:** External HTML/JSON-LD descriptions and user text are stripped of markup and delimited as untrusted data before LLM calls.
- **Biometric & Photo Privacy:** Reference photo upload requires explicit consent (`user_consent_records`), validates JPEG/PNG magic bytes and size cap, and provides one-click deletion (`DELETE /api/v1/profile/biometric-data`).
- **API Keys & Secrets:** All credentials live in server-side `.env` only; zero secret keys in frontend code or Git.
- **Security Headers & Rate Limiting:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, CORS allowlist, and per-scope sliding-window rate limits (Redis swap-ready).

## 2. Cloud Deployment Steps
1. **Supabase:** Create project → run `backend/app/db/migrations/001_supabase_schema.sql` → create private bucket `user-avatars`.
2. **Backend (Google Cloud Run / Render / Railway):**
   - Build container running `uvicorn app.main:app --host 0.0.0.0 --port 8080`.
   - Set environment variables from `backend/.env.example` (`APP_ENV=production`, strong `JWT_SECRET`, `CORS_ORIGINS=https://your-frontend.vercel.app`, Supabase + Gemini keys).
3. **Frontend (Vercel):**
   - Root directory: `frontend/`, build command `npm run build`, output `dist/`.
   - Set `VITE_API_BASE_URL=https://your-backend-url/api/v1`.
4. **Load Testing Before Claiming 1,000 CCU:**
   - Run `k6 run -e BASE_URL=https://your-backend-url backend/load_tests/k6_load_test.js` and record actual p50/p95/p99, RPS, and error rates.
