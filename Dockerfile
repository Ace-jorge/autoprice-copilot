# AutoPrice Copilot: one image for the API (default) and the Streamlit demo.
#
#   docker build -t autoprice-copilot .
#   docker run --rm -p 8000:8000 --env-file .env autoprice-copilot
#   docker run --rm -p 8501:8501 --env-file .env --no-healthcheck autoprice-copilot \
#     streamlit run app/streamlit_app.py --server.address 0.0.0.0
#
# The data, the baseline price model and the document index are built inside the image
# (they are never in git). Keys are passed only at run time with --env-file.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app

# Dependencies first: this heavy layer is rebuilt only when the lock file changes.
# uv's download cache lives in a BuildKit cache mount, so it never enters the image
# (it would add ~2 GB on top of the ~2.3 GB virtual environment).
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

# The project itself (uv_build needs README.md, declared as the package's readme).
COPY README.md ./
COPY src/ src/
COPY scripts/ scripts/
COPY data_docs/ data_docs/
COPY app/ app/
COPY .streamlit/ .streamlit/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# A non-root user owns only what it must write: the data and the Hugging Face cache.
# Chroma opens its SQLite file read-write, so data/ must belong to this user.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data /app/.cache \
    && chown appuser:appuser /app/data /app/.cache
USER appuser

# The embedding model stays in the image; the raw dataset cache does not (only the
# Parquet files in data/listings are read at run time).
ENV HF_HOME=/app/.cache/huggingface \
    HF_DATASETS_CACHE=/tmp/hf_datasets \
    HF_HUB_DISABLE_TELEMETRY=1
RUN python scripts/download_data.py \
    && python scripts/train_price_model.py \
    && python scripts/build_index.py \
    && rm -rf /tmp/hf_datasets "$HF_HOME"/hub/datasets--*

# From here on the container never reaches the Hugging Face Hub.
ENV HF_HUB_OFFLINE=1

EXPOSE 8000 8501
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"]
CMD ["uvicorn", "--factory", "autoprice_copilot.api.main:build_app", "--host", "0.0.0.0", "--port", "8000"]
