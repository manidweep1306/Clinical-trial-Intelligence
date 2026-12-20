##############################################################################
# Dockerfile — Hugging Face Spaces (Docker SDK) backend image
#
# PURPOSE:
#   Runs the MOSAIC+ FastAPI backend at zero cost on Hugging Face Spaces.
#   The Next.js frontend is hosted on Vercel and talks to this container
#   through the public Space URL (CORS is set with CORS_ORIGINS).
#
# ENTRYPOINT:
#   api/main.py defines `app = FastAPI(...)`, so the ASGI target is
#   api.main:app. Spaces expects the app on port 7860 on 0.0.0.0.
#
# BUILD AND RUN LOCALLY:
#   docker build -t mosaic-api .
#   docker run --rm -p 7860:7860 --env-file .env mosaic-api
#   Then open http://localhost:7860/docs
#
# NOTE: .env is never copied into the image (see .dockerignore). On Spaces,
# set the same keys as "Secrets" / "Variables" in the Space settings.
##############################################################################

FROM python:3.11-slim

# Unbuffered logs so Space logs stream live; no .pyc files inside the image.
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

# Spaces runs the container as a non-root user with UID 1000.
RUN useradd --create-home --uid 1000 user \
    && chown -R user:user /app

USER user
ENV HOME=/home/user

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -fsS http://localhost:7860/api/v1/health || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "7860"]
