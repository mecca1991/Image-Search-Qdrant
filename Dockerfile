FROM python:3.14-slim-bookworm

# System libraries required by OpenCV and onnxruntime on slim images.
# `insightface` also pulls native extensions during `uv sync`, so we need
# a compiler toolchain available at build time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install uv from the official distroless image.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# uv configuration: copy instead of hardlinking (bind-mount safe), bytecode compile,
# and never try to fetch a different Python interpreter at runtime.
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

# Install dependencies in a cache-friendly layer (no project code yet).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy the app.
COPY main.py ./
COPY templates/ ./templates/
COPY static/ ./static/

# Finalize the venv with the project code installed.
RUN uv sync --frozen --no-dev

EXPOSE 8000

CMD ["uv", "run", "main.py"]
