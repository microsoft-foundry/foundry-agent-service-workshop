import base64
import binascii
import json
import os
from typing import Annotated

from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field, StringConstraints
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from inventory_mcp.inventory import (
    Category,
    Inventory,
    Location,
    ProductResult,
    ProductSummary,
    StockResult,
)

InputText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, strict=True)
]
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
ROLE_CLAIMS = {"roles", "http://schemas.microsoft.com/ws/2008/06/identity/claims/role"}


def principal_roles(header: bytes | None) -> set[str]:
    """Read app roles from the principal header that Container Apps auth adds."""
    if not header:
        return set()
    try:
        principal = json.loads(base64.b64decode(header))
        claims = principal["claims"]
        return {claim["val"] for claim in claims if claim.get("typ") in ROLE_CLAIMS}
    except (binascii.Error, ValueError, KeyError, TypeError, AttributeError):
        return set()


class RequireRole:
    """Return 403 for MCP calls whose Entra token lacks the required app role."""

    def __init__(self, app: ASGIApp, role: str) -> None:
        self.app = app
        self.role = role

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            header = dict(scope["headers"]).get(b"x-ms-client-principal")
            if self.role not in principal_roles(header):
                response = JSONResponse(
                    {"error": "forbidden", "required_role": self.role},
                    status_code=403,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(
    inventory: Inventory | None = None,
    public_base_url: str | None = None,
    required_role: str | None = None,
) -> Starlette:
    inventory = inventory or Inventory()
    base_url = public_base_url or os.environ.get(
        "PUBLIC_BASE_URL", "http://127.0.0.1:8080"
    )
    mcp = MCPServer(
        "Workshop Inventory",
        instructions=(
            "Read-only Street Archive catalog and stock. Stock is reported per "
            "location; it is not pooled, reserved, or promised. Product illustrations "
            "show one variant and are not evidence of a returned item's "
            "condition. These tools cannot reserve stock or execute refunds."
        ),
    )

    @mcp.tool(annotations=READ_ONLY)
    def search_products(
        query: InputText,
        category: Category | None = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 10,
    ) -> list[ProductSummary]:
        """Find products whose name, subcategory, SKU, or color has every query word."""
        return inventory.search_products(query, category, limit, base_url)

    @mcp.tool(annotations=READ_ONLY)
    def get_product(product_id: InputText) -> ProductResult:
        """Get a product's details, variants, prices in cents, and image URL."""
        return inventory.get_product(product_id, base_url)

    @mcp.tool(annotations=READ_ONLY)
    def get_stock(sku: InputText, location_id: InputText | None = None) -> StockResult:
        """Check available units for an exact SKU at each location, or at one."""
        return inventory.get_stock(sku, location_id)

    @mcp.tool(annotations=READ_ONLY)
    def list_locations() -> list[Location]:
        """List the store and warehouse locations that hold stock."""
        return inventory.locations

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_request: Request) -> Response:
        return JSONResponse({"status": "ok"})

    @mcp.custom_route("/images/{product_id}.webp", methods=["GET"])
    async def image(request: Request) -> Response:
        path = inventory.image_path(request.path_params["product_id"])
        if path is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return FileResponse(path, media_type="image/webp")

    app = mcp.streamable_http_app(stateless_http=True, json_response=True)
    if required_role:
        app.add_middleware(RequireRole, role=required_role)
    return app
