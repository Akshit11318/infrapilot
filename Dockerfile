# --- build stage: install deps into a venv with uv ---
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Cache deps separately from source for faster rebuilds.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

# --- runtime stage ---
FROM python:3.11-slim
WORKDIR /app
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" \
    INFRAPILOT_STATE_DIR=/data
EXPOSE 8501
# Served under /chat behind nginx; --headless avoids trying to open a browser.
CMD ["chainlit", "run", "src/infrapilot/ui/chainlit_app.py", \
     "--host", "0.0.0.0", "--port", "8501", "--headless", "--root-path", "/chat"]
