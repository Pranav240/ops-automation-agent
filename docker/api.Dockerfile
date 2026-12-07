# The HTTP API for GovernedDesk (python -m api), for Cloud Run. Built by Cloud Build
# (cloudbuild.yaml), deployed with deploy/cloudrun/ops-api.yaml. Same base, uv and baked-in models
# as the worker image. The mock shop runs in the same container as a second process on
# 127.0.0.1:8000 (not reachable from outside): a sidecar container would need its own vCPU, and
# with instance-based billing that doubles the CPU billed for a fake shop.
FROM python:3.13-slim

RUN pip install --no-cache-dir uv==0.13.7

WORKDIR /app
ENV UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv PATH=/app/.venv/bin:$PATH \
    FASTEMBED_CACHE_PATH=/app/models PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
RUN rm -rf /root/.cache

COPY agent agent
COPY integrations integrations
COPY retrieval retrieval
COPY api api
COPY mock_api mock_api
# The API reuses two helpers from the dashboard's backend (headers, edit check); not its web build.
COPY dashboard/__init__.py dashboard/app.py dashboard/store.py dashboard/

# Models go in the image so that a cold start downloads nothing.
RUN python -c "from agent.config import EMBED_MODEL, RERANK_MODEL; \
from fastembed import TextEmbedding; \
from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextEmbedding(model_name=EMBED_MODEL); TextCrossEncoder(model_name=RERANK_MODEL)"

ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=$GIT_COMMIT

RUN useradd --uid 1000 --create-home api && chown -R api /app/models
USER 1000

# Cloud Run sets PORT (8080). No secrets in the image: Cloud Run injects them from Secret Manager.
# The shop gets only its read and write tokens (no admin token: nobody can reset it in the cloud).
CMD ["sh", "-c", "uvicorn mock_api.app:app --host 127.0.0.1 --port 8000 --log-level warning & exec python -m api --host 0.0.0.0 --port ${PORT:-8080}"]
