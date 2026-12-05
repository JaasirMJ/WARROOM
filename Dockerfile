# WARROOM: one container serving the API and the built website on one URL (D-46).
# Build:  docker build -t warroom .
# Run:    docker run -p 8000:8000 warroom        -> http://localhost:8000  (mock mode, no keys needed)

# ---- 1. build the website ----
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY frontend/ ./
# empty API URL = call the API on the same origin the page came from
ENV VITE_API_URL=""
RUN npm run build

# ---- 2. the API server, which also serves the website ----
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LLM_PROVIDER=mock \
    DATA_DIR=/app/data \
    FRONTEND_DIST=/app/frontend/dist \
    PORT=8000
# OpenCV (video scout) needs glib at runtime
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/ backend/
COPY config/ config/
COPY --from=web /web/dist frontend/dist
# run as a normal user, not root
RUN useradd --create-home warroom && mkdir -p /app/data && chown -R warroom /app/data
USER warroom
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)"
# hosting platforms (Render, Railway, Fly) pass the port in $PORT
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
