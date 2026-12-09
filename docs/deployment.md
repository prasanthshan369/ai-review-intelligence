# Production Demo Deployment Guide

This guide covers deploying **ProManage AI Review Intelligence (Agent 3 + Agent 4)** for a live demo using:
- **Frontend**: Vercel (`web/`)
- **Backend**: Render Docker Web Service (`Dockerfile` + `render.yaml`)
- **Database**: Render Managed PostgreSQL (`alembic upgrade head`)
- **Vector Store**: Qdrant Cloud (managed persistent cluster)
- **LLM & Embeddings**: Google Gemini API

---

## 1. Prerequisites & Important Limitations

- **GBP Publishing & Import are Mock**: `MockGBPPublisher` and `MockGBPReviewSource` are used (`GBP publishing: Mock`). Nothing is posted to Google.
- **Shared Demo Auth Only**: `DEMO_ACCESS_TOKEN` + 7-day `HS256` JWT protects all API routes except `GET /health` and `POST /auth/verify`. There are no individual user accounts or RBAC.
- **Gemini Model & Quota**: Default `gemini-3.8-flash` hit `429 RESOURCE_EXHAUSTED` on test keys. Use `GEMINI_MODEL=gemini-3.5-flash-lite` (with `REVIEW_INTELLIGENCE_CONCURRENCY=1` and `RESPONSE_CONCURRENCY=1` on free-tier keys) unless a key with verified `gemini-3.8-flash` quota is configured.
- **Fake Mode Fallback**: Setting `LLM_MODE=fake` and `RESPONSE_EMBEDDING_PROVIDER=fake` lets the UI run deterministically without Gemini quota (Mock outputs only).
- **In-Process Background Jobs**: FastAPI `BackgroundTasks` run in-process (`--workers 1`). Any server restart marks interrupted `pending`/`running` jobs as `failed` on startup.

---

## 2. Provision External Services

### A. Qdrant Cloud
1. Create a Qdrant Cloud Free Tier cluster.
2. Copy the cluster HTTPS URL (`https://<cluster>.aws.cloud.qdrant.io:6333` or `:443`) -> `RESPONSE_QDRANT_URL`.
3. Create an API key -> `RESPONSE_QDRANT_API_KEY`.
4. Set `RESPONSE_QDRANT_COLLECTION=responses` and `RESPONSE_EMBEDDING_DIMENSIONS=768`.
   - Do not mix `fake` and `gemini` embeddings in the same collection.

### B. Render PostgreSQL + FastAPI Backend
1. In Render, deploy via **Blueprint** (`render.yaml`) or create a **Managed PostgreSQL** database and a **Docker Web Service** pointing to the repo root `Dockerfile`.
2. Render runs `alembic upgrade head` automatically via `preDeployCommand` before starting Uvicorn (`--host 0.0.0.0 --port $PORT --workers 1`).
   - `postgres://` and `postgresql://` URLs are automatically normalized to `postgresql+psycopg://`.
3. Configure required Render environment variables (never commit values):
   - `DATABASE_URL` (from Render PostgreSQL)
   - `CORS_ORIGINS` (set to your Vercel URL, e.g. `https://your-app.vercel.app`)
   - `DEMO_ACCESS_TOKEN` (shared demo passcode for reviewers)
   - `JWT_SECRET_KEY` (random 32+ char secret; auto-generated in `render.yaml`)
   - `JWT_EXPIRE_MINUTES` (`10080` = 7 days)
   - `LLM_MODE` (`gemini` or `fake`)
   - `GEMINI_API_KEY`
   - `GEMINI_MODEL` (`gemini-3.5-flash-lite`)
   - `RESPONSE_EMBEDDING_PROVIDER` (`gemini` or `fake`)
   - `RESPONSE_EMBEDDING_MODEL` (`gemini-embedding-2`)
   - `RESPONSE_EMBEDDING_DIMENSIONS` (`768`)
   - `RESPONSE_QDRANT_URL`, `RESPONSE_QDRANT_API_KEY`, `RESPONSE_QDRANT_COLLECTION`
   - `REVIEW_INTELLIGENCE_CONCURRENCY=1`, `RESPONSE_CONCURRENCY=1`, `MAX_UPLOAD_ROWS=500`
4. Verify backend health:
   ```bash
   curl https://<your-render-service>.onrender.com/health
   # Expected: {"status":"ok","database":"ok"}
   ```

### C. Vercel Frontend (`web/`)
1. Import the GitHub repository in Vercel.
2. Set **Root Directory** to `web`.
3. Framework Preset: `Vite` (`npm run build`, output `dist`). `web/vercel.json` handles React Router SPA rewrites.
4. Add Environment Variable:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com` (no trailing slash)
   - Optional `VITE_SHOW_API_STATUS=true` to show the green "API ok" header badge during the demo (default off; a "Service unavailable" indicator always appears when the API is down)
5. Deploy, then update `CORS_ORIGINS` on Render to match the exact Vercel production URL.

---

## 3. Post-Deploy Smoke Test

1. Open the Vercel URL -> the header shows no status while healthy (or `API ok` if `VITE_SHOW_API_STATUS=true`).
2. Enter an invalid passcode -> verify `401` error message; enter the valid `DEMO_ACCESS_TOKEN` -> verify the dashboard unlocks.
3. Reload the browser and open `/responses` or `/brands` directly -> verify SPA routing works and the 7-day JWT stays signed in without re-prompting.
4. Click **Try with sample data**: the shared 9-review sample workbook (`GET /response/template`, served from `data/samples/response_sample_input.xlsx`) is uploaded with `demo=true`, so the analysis, the replies generated from it and edits to those replies run on **simulated AI** (fake LLM + fake embeddings) and use no Gemini quota, even with `LLM_MODE=gemini`. Results and Replies pages show "Demo data: simulated AI results, no live model". Then click **Generate replies**, approve/edit/mock-publish on `/responses`, and download the `.xlsx` exports.
5. Upload your own `.xlsx` (or the downloaded sample) normally to exercise the live model: normal uploads use the configured `GEMINI_MODEL`.
6. Click **Log out** -> verify the passcode gate returns and protected routes require re-authentication.
