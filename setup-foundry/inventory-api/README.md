# Sales Inventory API

Setup-owned prerequisite service. `azd up` in [`setup-foundry`](../) remotely
builds and deploys it to Azure Container Apps.

**Find it. Check availability. Recommend a deal.**

A read-only JavaScript API for a sales assistant. The included outdoor catalog
has **50 sellable SKUs** across nine categories: hiking boots, backpacks, tents,
sleeping bags, camping mattresses, chairs, water bottles/hydration gear, lights,
and camp cookware/stoves.

The API reads `data/catalog.json` at startup, validates it, and loads products
into memory. There is no database or external inventory connection. Replace the
catalog with another retailer's inventory without changing the API code.
There are no package dependencies, reservation endpoints, purchase operations,
or inventory mutations.

## Architecture

```mermaid
flowchart LR
    Shopper[Shopper] --> Agent[Sales assistant backend]
    Agent -->|GET with API key| API[Node.js HTTP API]
    API --> Service[Read-only inventory service]
    Seed[Bundled catalog JSON] -->|Startup| Service
    API -->|Product JSON with imageUris| UI[Shopping UI]
    UI -->|Public GET| Images[Bundled JPEG/PNG assets]
```

- `src/http.js`: routes, shared-key authentication, and response handling.
- `src/inventory.js`: catalog validation, search, pricing, and availability.
- `src/server.js`: startup configuration and graceful termination.
- `data/catalog.json`: swappable 50-SKU catalog, loaded once at startup.
- `data/catalog.schema.json`: catalog JSON Schema, with additional startup checks.
- `data/images/`: nine category-level PNG illustrations shared across products.
- `openapi.json`: canonical OpenAPI **3.0.3** contract.
- `Dockerfile`: non-root Node.js container including the catalog and images.
- `sample-queries.sh` and `curl-commands.txt`: read-only curl examples.
- `test/`: built-in Node.js API, schema, image, and live curl tests.

## API contract

| Method | Path | operationId | Description |
| --- | --- | --- | --- |
| GET | `/products` | `findProducts` | List, search, filter, discover markdowns |
| GET | `/products/{sku}` | `getProduct` | SKU details and available quantity |
| GET | `/openapi.json` | `getOpenApiSpec` | Public OpenAPI document |

Static `GET /images/<filename>` delivery is public and read-only, separate from
the three OpenAPI operations. Product routes require `X-API-Key`.

**Trust boundary:** keep the key in the backend's secret/connection settings,
not in prompts or browser code. All operations are read-only, even with a
valid key.

### Search parameters

| Parameter | Meaning |
| --- | --- |
| `query` | Whitespace-separated keywords; all must occur in product text, ignoring case |
| `brand`, `category` | Exact match, ignoring case |
| `attributes` | URL-encoded JSON object of string values, e.g. `{"size":"9"}` |
| `inStock` | `true` or `false` |
| `overstockMarkdown` | Filter approved `OVERSTOCK_MARKDOWN` promotions |
| `maxPrice`, `currency` | Maximum current price, e.g. `130.00`, and required currency, e.g. `USD` |
| `limit` | Page size 1-100, default 20 |
| `cursor` | Last returned SKU (`nextCursor`); reuse the same filters |

Prices are decimal strings with two fractional digits. Attribute values are
strings. `nextCursor` is omitted on the last page, and `promotion` is omitted
when a product has no promotion. Results sort by ascending SKU; lookup is
case-sensitive. Search text and ordinary parameters are limited to 200
characters, attributes JSON to 2,000. Unknown or repeated parameters are
rejected.

Availability is `onHand - safetyStock` from the loaded catalog. Low stock means
1-3 available units. Reading availability does not reserve stock. The catalog
does not update until the service restarts or redeploys with a changed file;
`inventory.asOf` is the response time, not evidence of a live stock feed.

Input errors return `400`, missing/invalid keys `401`, and unknown products,
routes, or unsupported methods `404`, using this JSON envelope:

```json
{
  "error": {
    "code": "PRODUCT_NOT_FOUND",
    "message": "No product has this SKU."
  }
}
```

## Run locally

Requires Node.js 20.16+; Node.js 24 LTS is recommended. No npm dependencies
need restoring. Run from this folder:

=== "macOS / Linux (bash)"

    ```bash
    IFS= read -r -s -p 'API key: ' API_KEY
    printf '\n'
    export API_KEY HOST=127.0.0.1 PORT=3000
    node ./src/server.js
    ```

=== "Windows (PowerShell)"

    ```powershell
    $key = Read-Host 'API key' -AsSecureString
    $env:API_KEY = [System.Net.NetworkCredential]::new('', $key).Password
    $env:HOST = '127.0.0.1'
    $env:PORT = '3000'
    node .\src\server.js
    ```

Stop with **Ctrl+C**. Startup loads the catalog again.

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `API_KEY` | Required | 16-256 printable ASCII characters, no spaces; secret |
| `HOST` | `127.0.0.1` locally; `0.0.0.0` in Docker | Listener address |
| `PORT` | `3000` | HTTP port; `0` selects an available local test port |
| `CATALOG_FILE` | Bundled `data/catalog.json` | Catalog file path |
| `PUBLIC_BASE_URL` | Azure Container App HTTPS origin or local listening origin | Absolute image URL origin; no credentials, path, query, or fragment |

### Tests

=== "macOS / Linux (bash)"

    ```bash
    npm test
    npm run check
    ```

=== "Windows (PowerShell)"

    ```powershell
    npm test
    npm run check
    ```

Tests preserve product reads and verify that authenticated write requests
return errors without changing inventory. They also cover schemas, filtering,
pagination, invalid inputs, images, and swapping catalogs.

### Sample requests

In a second Bash terminal, run `bash ./sample-queries.sh`, optionally with
`--base-url` followed by the deployed HTTPS URL. Requires Bash 4.4+, curl 7.76+,
and jq. The script prompts for the key without echo and passes it to curl through
stdin headers, not process arguments. Live curl tests skip if their tools are
unavailable.

In a second PowerShell terminal:

```powershell
$baseUrl = 'http://127.0.0.1:3000' # Or the deployed INVENTORY_API_URL.
$key = Read-Host 'API key' -AsSecureString
$headers = @{ 'X-API-Key' = [System.Net.NetworkCredential]::new('', $key).Password }
Invoke-RestMethod "$baseUrl/openapi.json"
$attributes = [Uri]::EscapeDataString('{"size":"9"}')
Invoke-RestMethod "$baseUrl/products?query=waterproof%20hiking%20boot&attributes=$attributes&maxPrice=130.00&currency=USD&inStock=true" -Headers $headers
Invoke-RestMethod "$baseUrl/products/BOOT-SUMMIT-BRN-09" -Headers $headers
$headers.Clear()
Remove-Variable key
```

## Product images

Product list and detail responses include absolute `imageUris`. Missing catalog
images return `[]`. The catalog accepts up to eight unique, flat
`/images/name.png`, `.jpg`, or `.jpeg` paths, with lowercase extensions.
Uploads, nested paths, external image URLs, and inline Base64 are not supported.
Files come from bundled `data/images`, independently of `CATALOG_FILE`.

The nine included 640x480 PNGs are category-level illustrations, not individual
product photographs. Replace them with approved photography before rebuilding
if needed. Only trusted image files should be bundled; keep symlinks and private
files out of this directory. Missing files return `404`.

The source or generation details and usage rights for these illustrations are
not recorded here. Confirm and document their provenance and any applicable
license or attribution before external publication; inclusion in the repository
does not establish permission to use them.

The server uses `PUBLIC_BASE_URL`, the Azure Container App hostname with HTTPS,
or the local listening origin to expand image paths. It does not trust request
Host or forwarding headers. Override the origin for custom domains or mapped
Docker ports. Public images need no key; this does not enable cross-origin
JavaScript access to the protected product routes.

## Swap catalogs

Use `data/catalog.schema.json` as the contract. Each SKU is a sellable variant
with product identity, attributes, prices, promotion, and inventory.
Promotions are `SALE` or `OVERSTOCK_MARKDOWN`, with current price below original;
safety stock cannot exceed on-hand stock.

Prepare a catalog with `schemaVersion: 1`, a unique `catalogId`, and a products
array. Stop the server, then select the file and restart:

=== "macOS / Linux (bash)"

    ```bash
    export CATALOG_FILE="$PWD/data/cameras.json"
    node ./src/server.js
    ```

=== "Windows (PowerShell)"

    ```powershell
    $env:CATALOG_FILE = (Resolve-Path .\data\cameras.json).Path
    node .\src\server.js
    ```

`cameras.json` is an example file, not bundled. For Azure, replace
`data/catalog.json` before rebuilding. There is no public reset endpoint.

## Docker

Azure builds remotely; Docker is needed only for this local option. Set
`API_KEY` in your shell as above, then:

=== "macOS / Linux (bash)"

    ```bash
    docker build -t sales-inventory:demo .
    docker run --name sales-inventory --rm -p 127.0.0.1:3000:3000 --stop-timeout 30 -e API_KEY sales-inventory:demo
    ```

=== "Windows (PowerShell)"

    ```powershell
    docker build -t sales-inventory:demo .
    docker run --name sales-inventory --rm -p 127.0.0.1:3000:3000 --stop-timeout 30 -e API_KEY sales-inventory:demo
    ```

Stop from another terminal with `docker stop --time 30 sales-inventory`.

## Azure deployment

Don't deploy this folder on its own. [`setup-foundry/azure.yaml`](../azure.yaml)
defines the `inventoryapi` service and remote build.
[`infra/inventory.bicep`](../infra/inventory.bicep) creates its registry,
Container Apps environment, identity, and Container App. The generated key is
stored as a Container Apps secret. Setup hooks drain the previous revision
before deployment and check `/openapi.json`.

Follow the [setup README](../README.md) and
[Setting up Foundry lesson](../../labs/00-getting-ready/03-setting-up-foundry/README.md)
for deployment, cost, opt-out, and cleanup. The setup environment records the
non-secret `INVENTORY_API_URL`. Existing deployments retain the old endpoints
until the API is redeployed.

### Troubleshooting

- `401`: the key differs from the configured Container Apps secret.
- Catalog error: check `data/catalog.schema.json` and the startup message.
- Image pull error: check the managed identity's `AcrPull` assignment.

## Agent integration

Use the deployed `/openapi.json` contract. Its relative server URL `/` resolves
against the document's origin; connectors importing a local file may need an
explicit deployed HTTPS origin. Keep `X-API-Key` in backend connection settings.
Search first, then inspect the exact SKU; do not claim a reservation or purchase.

OpenAPI nullable fields use explicitly typed `nullable: true` schemas. The
standalone catalog schema is JSON Schema 2020-12, not an OpenAPI schema.

## Further reading

- [OpenAPI 3.0.3 specification](https://spec.openapis.org/oas/v3.0.3.html)
- [Azure Container Registry remote builds](https://learn.microsoft.com/azure/container-registry/container-registry-quickstart-task-cli)
- [Azure Container Apps revisions](https://learn.microsoft.com/azure/container-apps/revisions)
