##############################################################################
# Dockerfile — Render backend image (Docker runtime)
#
# PURPOSE:
#   Runs the TrialGuard FastAPI backend on Render.
#   The Next.js frontend is hosted on Vercel and calls this service
#   through its render.com URL (CORS is set with CORS_ORIGINS).
#
# PORT:
#   Render injects PORT and expects the service to bind it. The CMD uses
#   ${PORT:-8000}, so the same image also runs locally on port 8000.
#   EXPOSE 8000 is documentation only; it does not open the port.
#
# BUILD AND RUN LOCALLY:
#   docker build -t trialguard-api .
#   docker run --rm -p 8000:8000 --env-file .env trialguard-api
#   Then open http://localhost:8000/docs
#
# NOTE: .env is never copied into the image (see .dockerignore). Set the
# same keys as environment variables in the Render dashboard.
##############################################################################

FROM python:3.11-slim

# Unbuffered logs so Render streams them live; no .pyc files inside the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# Build tools for C extensions (asyncpg, psycopg2) and curl for health checks.
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first so the pip layer stays cached when only code changes.
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy the application. .dockerignore keeps .venv, frontend/, .git, docs/,
# __pycache__ and .env out of the build context.
COPY . .

# Run as a non-root user.
RUN useradd --create-home --uid 1000 user \
    && chown -R user:user /app

USER user
ENV HOME=/home/user

EXPOSE 8000

# Health check uses the same port expression as the CMD below.
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -fsS "http://localhost:${PORT:-8000}/api/v1/health" || exit 1

# Render sets PORT. Locally the container falls back to 8000.
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
