FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.7.20 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_NO_CACHE=1
WORKDIR /app

COPY setup-foundry/inventory-mcp/pyproject.toml setup-foundry/inventory-mcp/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY setup-foundry/inventory-mcp/inventory_mcp ./inventory_mcp
COPY setup-foundry/inventory-mcp/launch.py ./launch.py
COPY data/synthetic/records/inventory/products.json data/synthetic/records/inventory/locations.json data/synthetic/records/inventory/stock.json ./data/
COPY data/synthetic/records/inventory/images ./data/images

ENV PATH="/app/.venv/bin:${PATH}" PORT=8080 OTEL_TRACES_EXPORTER=none \
    INVENTORY_DATA_DIR=/app/data
USER 10001:10001
EXPOSE 8080
CMD ["python", "launch.py"]
