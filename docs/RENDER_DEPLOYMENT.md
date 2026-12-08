# Deploying SpecRipple Safely on Render (Free Tier)

This guide explains how to host SpecRipple as a **restricted, zero-cost public demonstration** from the isolated `render-deployment` branch without modifying the submitted `main` branch.

---

## Architecture & Free-Tier Fit

- **Single Shared-Origin Service:** A multi-stage [`Dockerfile`](../Dockerfile) compiles the React + TypeScript frontend and serves it directly alongside the FastAPI backend on `0.0.0.0:$PORT`.
- **Single-Worker Footprint:** Measured local memory on Project Meridian is **~226–231 MB RSS**, leaving safe headroom within Render's **512 MB** free-instance limit when running a strict single Uvicorn worker (`--workers 1`).
- **Ephemeral SQLite Storage:** Runs with `SPECRIPPLE_DB_PATH=/tmp/specripple_demo.db` and pre-ingests synthetic `project-meridian` at container startup. No paid disks or managed databases are required.

---

## Step-by-Step Render Setup

1. **Create / Sign In to Render:** Open [https://dashboard.render.com/](https://dashboard.render.com/) using a free account (no credit card / paid tier required).
2. **Connect GitHub with Scoped Permission:**
   - Click **New +** -> **Web Service** -> **Connect GitHub**.
   - When authorizing the Render GitHub App, choose **Only select repositories** and grant access **only** to `Eanshnexus/SpecRipple`.
3. **Select Repository & Isolated Branch:**
   - Repository: `Eanshnexus/SpecRipple`
   - Branch: **`render-deployment`** *(never select `main`)*
   - Runtime / Language: **`Docker`** *(detected automatically via `Dockerfile`)*
4. **Verify Instance & Cost Settings:**
   - Instance Type: **`Free` ($0/month)**
   - Do **not** add any Persistent Disk, PostgreSQL database, background worker, custom domain, or auto-scaling rule.
5. **Confirm Build, Start & Health Check:**
   - **Dockerfile Path:** `./Dockerfile` *(multi-stage Node + Python build)*
   - **Docker Command:** Leave blank to use the Dockerfile `CMD` (`exec uvicorn specripple.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 64`)
   - **Health Check Path:** `/api/health`
6. **Set Required Environment Variables:**
   - `SPECRIPPLE_PUBLIC_DEMO_MODE` = `true`
   - `SPECRIPPLE_ENABLE_LLM` = `false`
   - `SPECRIPPLE_DB_PATH` = `/tmp/specripple_demo.db`
   - `SPECRIPPLE_RATE_LIMIT_RPM` = `60`
   - `SPECRIPPLE_COMPUTE_RATE_LIMIT_RPM` = `15`
   - `SPECRIPPLE_MAX_CONCURRENT_COMPUTES` = `2`
   - `SPECRIPPLE_COMPUTE_TIMEOUT_SEC` = `15`
   - `SPECRIPPLE_MAX_JSON_BYTES` = `262144`
   - Optionally after receiving your service URL, set `SPECRIPPLE_ALLOWED_ORIGINS` = `https://<your-service>.onrender.com`. Never upload `GEMINI_API_KEY`.
7. **Disable Automatic Deployments (Important):**
   - Under **Settings -> Build & Deploy -> Auto-Deploy**, select **`No`** (or `Off`). This prevents unexpected rebuilds.
8. **Deploy & Verify Logs:**
   - Click **Deploy Web Service**. Note that the first Docker build compiles Python dependencies and Vite frontend assets (~4–6 minutes).
   - Confirm logs show `Application startup complete.` and `/api/health` returning `200 OK`.
9. **Test the Public URL:**
   - Visit `https://<your-service>.onrender.com/` -> verify the SpecRipple Landing Page loads cleanly.
   - Click **Launch Live Demo** -> verify Project Meridian (`5` POs, `17` links, Copper & Ink Overview), **Ripple Graph**, **Recovery Intelligence**, **Evidence Drawer**, **Counterfactual Simulator**, and **Decision Certificate (PDF)** download work cleanly.
   - Verify **Bring Your Own Docs** shows the public demonstration restriction banner and rejects uploads at the backend (`HTTP 403`).
10. **Suspend or Delete Safely When Finished:**
    - Navigate to your service **Settings** -> click **Suspend Web Service** to pause immediately, or **Delete Web Service** to permanently remove the hosted instance.

---

## Known Free-Tier Limitations

- Render Free instances spin down after ~15 minutes of inactivity; the next visitor experiences a ~30–60s cold boot.
- `/tmp/specripple_demo.db` is ephemeral and resets on every spin-up or redeploy.
- Document uploads, persistent review writes, external LLMs, and `/api/mcp/tools` introspection are intentionally disabled on the public endpoint.
