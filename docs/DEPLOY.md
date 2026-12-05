# Deploying WARROOM

One container serves the API and the built website on a single URL (`Dockerfile`, D-46). The default is
**mock mode**: no API keys, no cost, safe to share publicly. CI builds the image and probes it on every push
(`docker` job), so a green CI means the image starts and serves both the site and the API.

## Render (free, from GitHub)

1. Push the repo to GitHub (with `frontend/package-lock.json` committed).
2. Sign in at https://render.com with GitHub.
3. **New + → Blueprint**, pick the WARROOM repo. Render reads `render.yaml` and proposes one free web service
   called `warroom`. Leave the secret fields empty for a mock-mode demo and press **Apply**.
4. The first build takes about 5-10 minutes (Node build, then Python packages including OpenCV).
5. Open `https://<your-service>.onrender.com` (sign-in page) and `.../demo` (judges' autopilot demo).

Every push to `main` redeploys automatically.

### What to know about the free plan

- **It sleeps after about 15 minutes idle**; the next visit wakes it in roughly a minute. Open the site a few
  minutes before judging.
- **Storage is temporary**: history, scan list and saved rules reset when the service restarts or redeploys.
  The demo recreates everything it needs, so it always works.
- **Clash of Clans API keys are locked to one IP**, and free hosting has no fixed outgoing IP, so sign-in by
  player tag will usually fail with "Token rejected" there. Use **Continue as guest** or the demo online, and
  use the API from your laptop (a key for your own IP) when you want real player data.

## Turning on a real AI model online (optional)

Anyone with the link can run analyses, and there is no login. Only enable a real model if you accept that:

1. In the Render dashboard → the service → **Environment**: set `LLM_PROVIDER=anthropic`, `LLM_API_KEY`,
   `LLM_MODEL` (a vision model), and `COST_PER_MTOK_IN` / `COST_PER_MTOK_OUT` from your provider's price page
   so the budget guard can count money.
2. Keep the caps: `MAX_RUN_BUDGET_USD` (per run), `MAX_LLM_CALLS_PER_RUN`, `MAX_CONCURRENT_RUNS`.
3. Set a monthly spending limit in your provider's console as the final safety net.
4. Switch back to `mock` after judging.

Secrets go only in the dashboard: `render.yaml` marks them `sync: false`, and `.env` is never copied into the
image (`.dockerignore`).

## Run the same image on your own machine

```bash
docker build -t warroom .
docker run -p 8000:8000 warroom
# open http://localhost:8000 and http://localhost:8000/demo
```

## Other hosts

Any host that runs a Dockerfile and passes `$PORT` works the same way (Railway, Fly.io, Google Cloud Run,
Azure Container Apps): build from the repo root, health check `/health`, no extra settings needed for mock mode.
