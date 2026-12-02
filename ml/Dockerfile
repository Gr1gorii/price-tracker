# Scoring API for the empty-label classifier.
# Build from the repository root:  docker build -f ml/Dockerfile -t bfp-scorer .
# Run:                             docker run -p 8000:8000 bfp-scorer
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.19 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    BFP_MODEL_DIR=/app/ml/artifacts

WORKDIR /app

# dependencies first, so code changes do not reinstall them
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --group ml --no-install-project

COPY src ./src
COPY ml/artifacts ./ml/artifacts
RUN uv sync --frozen --no-dev --group ml

# uid 1000: the user Hugging Face Spaces runs containers as
RUN useradd --create-home --uid 1000 scorer
USER scorer

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["/app/.venv/bin/uvicorn", "bfp.ml.serve:app", "--host", "0.0.0.0", "--port", "8000"]
