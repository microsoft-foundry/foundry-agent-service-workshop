# Inventory MCP server

The prerequisite inventory service provisioned by [Foundry setup](../).
[Lab 03.2 - MCP](../../hosted-agent-labs/03-tools-toolbox/02-mcp/) keeps the lesson
material separate from this setup-owned Python implementation.
It uses the official [MCP Python SDK v2](https://py.sdk.modelcontextprotocol.io/),
starting with **mcp 2.3.0**, the latest stable release when this server was added.
It does not use the older `FastMCP` API.

The server reads the Street Archive catalog, locations, stock, and product
images from [`data/synthetic/records/inventory`](../../data/synthetic/records/inventory/README.md).
There is one copy of that data in the repository: the server reads it in place
when you run it locally, and the container image copies it at build time. All
tools are read-only; no Azure credentials, database, or external API is needed.

## Run locally

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/). From this
directory (`setup-foundry/inventory-mcp/`):

```bash
uv sync --locked
uv run inventory-mcp
```

uv manages Python (3.11 or later) and the project-local `.venv`; no manual
activation is needed. `uv.lock` pins the dependencies, and `uv sync` includes the
development dependency group by default. For server-only use, run
`uv sync --locked --no-dev` followed by `uv run --no-dev inventory-mcp`.

The lockfile uses public PyPI. Any organization-specific package-feed proxy
must be configured outside this repository.

The default listener is `127.0.0.1:8080`. Use `uv run inventory-mcp --port 8081`
if that port is in use. `uv run python -m inventory_mcp` is equivalent to
`uv run inventory-mcp`.

| Endpoint | Purpose |
| --- | --- |
| `http://127.0.0.1:8080/mcp` | Stateless Streamable HTTP MCP transport |
| `http://127.0.0.1:8080/health` | HTTP health probe; returns `{"status":"ok"}` |
| `http://127.0.0.1:8080/images/{product_id}.webp` | Product illustration for a known product ID; `404` otherwise |

```bash
curl http://127.0.0.1:8080/health
```

### Settings

No settings are needed to run locally. To override a default, copy
[`.env.example`](.env.example) to `.env`, uncomment the values you need, and
start the server with `uv run --env-file .env inventory-mcp`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `INVENTORY_DATA_DIR` | `data/synthetic/records/inventory` in this repository | Folder with `products.json`, `locations.json`, `stock.json`, and `images/` |
| `PUBLIC_BASE_URL` | The local listener, for example `http://127.0.0.1:8080` | Base of each `image_url` |
| `OTEL_TRACES_EXPORTER` | `console` | `console`, `otlp`, or `none`; see [Tracing](#tracing) |

On Azure Container Apps, the setup image sets `INVENTORY_DATA_DIR` to the copied
data, and [`launch.py`](launch.py) builds
image URLs from the app's public hostname.

## Tools

All tools are advertised as read-only, closed-world tools. Text inputs are
trimmed, and blank or non-string input is an MCP tool error. Prices are integer
US cents (`price_cents`, `list_price_cents`).

| Tool | Input | Result |
| --- | --- | --- |
| `search_products` | `query`; optional `category`; optional `limit` (1-20, default 10) | Products whose name, subcategory, SKU, or color contains every query word: `product_id`, `name`, `category`, lowest `price_cents`, `image_url` |
| `get_product` | `product_id` | `status` `found` with the full product, variants, `image_url`, `alt_text`, and `image_variant_id`; or `not_found` |
| `get_stock` | `sku` (exact, case-insensitive); optional `location_id` | `status` `found` with one row per location, or `unknown_sku` with no rows |
| `list_locations` | none | `location_id`, `name`, `type`, and `state` for each location |

`get_stock` reports `quantity_available = on_hand - reserved - non_sellable` for
each location, with a row status:

- `in_stock`: the location carries the SKU and has available units.
- `out_of_stock`: the location carries the SKU but has no available units.
- `not_carried`: the location does not stock the SKU at all.

It never adds locations together, because not every location can fill every
order. An unknown `location_id` is a tool error. Stock is not a reservation or
a promise to fulfill.

A product illustration shows one variant (`image_variant_id`), not every color, size,
or shade. It is a catalog illustration, not evidence of a returned item's
condition.

The MCP SDK puts list results in `structured_content["result"]`; other results
are directly in `structured_content`.

With the server running, use `uv run python` in a second terminal in this
directory, then try the tools:

```python
import asyncio

from mcp import Client


async def main():
    async with Client("http://127.0.0.1:8080/mcp") as client:
        found = await client.call_tool("search_products", {"query": "crew tee"})
        print(found.structured_content)
        product = await client.call_tool("get_product", {"product_id": "SA-PROD-0001"})
        print(product.structured_content["product"]["image_url"])
        stock = await client.call_tool("get_stock", {"sku": "SA-0001-INK-M"})
        print(stock.structured_content)


asyncio.run(main())
```

[`inventory.py`](inventory_mcp/inventory.py) loads the data and owns the lookups;
MCP handlers in [`server.py`](inventory_mcp/server.py) do not read the data files
directly. A future REST integration can replace that lookup without changing the
MCP tool contract.

## Tracing

The entry point configures OpenTelemetry once. The MCP SDK supplies operation
spans, tool names, error status, and W3C trace-context propagation; tool arguments
and inventory records are not added as span attributes by this server.

By default, spans are exported to the console on stderr. To disable exporting:

```bash
OTEL_TRACES_EXPORTER=none uv run inventory-mcp
```

To send traces to an existing OTLP/HTTP collector:

```bash
OTEL_TRACES_EXPORTER=otlp \
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 \
uv run inventory-mcp
```

The HTTP exporter uses the standard OpenTelemetry endpoint/header environment
variables. Override the service name with `OTEL_SERVICE_NAME` if needed.
When embedding `create_app()` in another host, configure that host's
OpenTelemetry provider once rather than invoking the standalone entry point.

## Checks

From this directory:

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

Tests use a real HTTP listener on an OS-assigned port and the MCP client, plus an
in-memory span exporter. They cover every tool and status, invalid inputs, the
image route, discovery, health, stateless requests, legacy clients, and
distributed trace correlation.

## Not included yet

The setup `inventorymcp` service deploys this server to Azure Container Apps
with Microsoft Entra authentication. Container Apps validates the token, and
the container entrypoint (`launch.py`) requires the `Inventory.Read` app role
on `/mcp`. Running locally with `uv run inventory-mcp` has no authentication
and listens only on localhost. Toolbox wiring, live REST integration, and
agent-level evaluations are follow-up work.
