import httpx2 as httpx
import pytest
from mcp import Client

pytestmark = pytest.mark.anyio


async def test_discovery_exposes_only_read_only_inventory_tools(client: Client) -> None:
    result = await client.list_tools()

    assert {tool.name for tool in result.tools} == {
        "search_products",
        "get_product",
        "get_stock",
        "list_locations",
    }
    for tool in result.tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.open_world_hint is False
        assert tool.output_schema is not None


async def test_search_returns_brief_products_with_image_urls(
    client: Client, server_url: str
) -> None:
    result = await client.call_tool("search_products", {"query": " CREW TEE "})

    assert not result.is_error
    assert result.structured_content == {
        "result": [
            {
                "product_id": "SA-PROD-0001",
                "name": "Archive Cotton Crew Tee",
                "category": "clothing",
                "price_cents": 3800,
                "image_url": f"{server_url}/images/SA-PROD-0001.webp",
            }
        ]
    }


@pytest.mark.parametrize(
    ("query", "product_id"),
    [
        ("cotton tee", "SA-PROD-0001"),
        ("linen dress", "SA-PROD-0024"),
        ("olive utility jacket", "SA-PROD-0027"),
        ("t-shirt ink", "SA-PROD-0001"),
    ],
)
async def test_search_matches_words_in_any_order(
    client: Client, query: str, product_id: str
) -> None:
    result = await client.call_tool("search_products", {"query": query})

    assert result.structured_content is not None
    assert product_id in [p["product_id"] for p in result.structured_content["result"]]


async def test_search_matches_sku_and_respects_category_and_limit(
    client: Client,
) -> None:
    by_sku = await client.call_tool("search_products", {"query": "sa-0001-ink"})
    wrong_category = await client.call_tool(
        "search_products", {"query": "tee", "category": "beauty"}
    )
    limited = await client.call_tool("search_products", {"query": "a", "limit": 3})
    too_many = await client.call_tool("search_products", {"query": "a", "limit": 21})

    assert by_sku.structured_content is not None
    assert [p["product_id"] for p in by_sku.structured_content["result"]] == [
        "SA-PROD-0001"
    ]
    assert wrong_category.structured_content == {"result": []}
    assert limited.structured_content is not None
    assert len(limited.structured_content["result"]) == 3
    assert too_many.is_error


async def test_get_product_includes_variants_prices_and_image(
    client: Client, server_url: str
) -> None:
    result = await client.call_tool("get_product", {"product_id": "SA-PROD-0001"})

    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["status"] == "found"
    product = result.structured_content["product"]
    assert product["name"] == "Archive Cotton Crew Tee"
    assert len(product["variants"]) == 8
    assert product["variants"][0] == {
        "variant_id": "SA-VAR-0001",
        "sku": "SA-0001-INK-S",
        "attributes": {"color": "Ink", "size": "S", "size_system": "alpha"},
        "list_price_cents": 3800,
        "price_cents": 3800,
    }
    assert product["image_url"] == f"{server_url}/images/SA-PROD-0001.webp"
    assert product["image_variant_id"] == "SA-VAR-0001"
    assert product["alt_text"].startswith("Archive Cotton Crew Tee, Ink")


async def test_unknown_product_is_not_found(client: Client) -> None:
    result = await client.call_tool("get_product", {"product_id": "SA-PROD-9999"})

    assert not result.is_error
    assert result.structured_content == {
        "product_id": "SA-PROD-9999",
        "status": "not_found",
        "product": None,
    }


async def test_get_stock_reports_each_location_without_a_total(client: Client) -> None:
    result = await client.call_tool("get_stock", {"sku": " sa-0001-ink-m "})

    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["sku"] == "SA-0001-INK-M"
    assert result.structured_content["status"] == "found"
    assert result.structured_content["product_id"] == "SA-PROD-0001"
    assert [
        (row["location_id"], row["quantity_available"], row["status"])
        for row in result.structured_content["locations"]
    ] == [
        ("SA-LOC-0001", 33, "in_stock"),
        ("SA-LOC-0002", 0, "out_of_stock"),
        ("SA-LOC-0003", 11, "in_stock"),
        ("SA-LOC-0004", 7, "in_stock"),
        ("SA-LOC-0005", 0, "not_carried"),
    ]


async def test_get_stock_can_filter_to_one_location(client: Client) -> None:
    result = await client.call_tool(
        "get_stock", {"sku": "SA-0001-INK-M", "location_id": "SA-LOC-0005"}
    )

    assert result.structured_content is not None
    assert result.structured_content["locations"] == [
        {
            "location_id": "SA-LOC-0005",
            "location_name": "Texas Outlet",
            "quantity_available": 0,
            "status": "not_carried",
        }
    ]


async def test_unknown_sku_is_distinct_from_unknown_location(client: Client) -> None:
    unknown_sku = await client.call_tool("get_stock", {"sku": "SA-9999-NOPE"})
    unknown_location = await client.call_tool(
        "get_stock", {"sku": "SA-0001-INK-M", "location_id": "SA-LOC-9999"}
    )

    assert not unknown_sku.is_error
    assert unknown_sku.structured_content == {
        "sku": "SA-9999-NOPE",
        "status": "unknown_sku",
        "product_id": None,
        "product_name": None,
        "locations": [],
    }
    assert unknown_location.is_error


async def test_list_locations(client: Client) -> None:
    result = await client.call_tool("list_locations", {})

    assert result.structured_content is not None
    locations = result.structured_content["result"]
    assert len(locations) == 5
    assert locations[0] == {
        "location_id": "SA-LOC-0001",
        "name": "Online Warehouse",
        "type": "warehouse",
        "state": "TX",
    }


@pytest.mark.parametrize(
    ("tool", "argument"),
    [("search_products", "query"), ("get_product", "product_id"), ("get_stock", "sku")],
)
@pytest.mark.parametrize("invalid_value", [" \t ", 42])
async def test_tools_reject_blank_or_non_string_input(
    client: Client, tool: str, argument: str, invalid_value: object
) -> None:
    result = await client.call_tool(tool, {argument: invalid_value})

    assert result.is_error
    assert result.structured_content is None


async def test_image_route_serves_only_known_products(server_url: str) -> None:
    async with httpx.AsyncClient() as http:
        found = await http.get(f"{server_url}/images/SA-PROD-0001.webp")
        unknown = await http.get(f"{server_url}/images/SA-PROD-9999.webp")
        traversal = await http.get(f"{server_url}/images/..%2Fproducts.webp")

    assert found.status_code == 200
    assert found.headers["content-type"] == "image/webp"
    assert found.content[:4] == b"RIFF"
    assert unknown.status_code == 404
    assert traversal.status_code == 404


async def test_health_endpoint_is_independent_of_mcp(server_url: str) -> None:
    async with httpx.AsyncClient() as http:
        response = await http.get(f"{server_url}/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_legacy_client_can_use_the_stateless_server(server_url: str) -> None:
    async with Client(f"{server_url}/mcp", mode="legacy") as legacy:
        result = await legacy.call_tool("get_stock", {"sku": "SA-0001-INK-M"})

    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["status"] == "found"


async def test_http_tool_call_does_not_create_a_session(server_url: str) -> None:
    async with httpx.AsyncClient() as http:
        response = await http.post(
            f"{server_url}/mcp",
            headers={
                "Accept": "application/json, text/event-stream",
                "Mcp-Protocol-Version": "2025-11-25",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "get_stock", "arguments": {"sku": "SA-0001-INK-M"}},
            },
        )

    assert response.status_code == 200
    assert "mcp-session-id" not in response.headers
    assert response.json()["result"]["structuredContent"]["status"] == "found"


def principal_header(*roles: str) -> bytes:
    import base64
    import json

    claims = [{"typ": "roles", "val": role} for role in roles]
    return base64.b64encode(json.dumps({"claims": claims}).encode())


@pytest.mark.parametrize(
    ("path", "headers", "status"),
    [
        ("/mcp", [], 403),
        ("/mcp", [(b"x-ms-client-principal", principal_header("Other"))], 403),
        ("/mcp", [(b"x-ms-client-principal", b"not base64")], 403),
        ("/mcp", [(b"x-ms-client-principal", principal_header("Inventory.Read"))], 200),
        ("/health", [], 200),
    ],
)
async def test_required_role_guards_only_the_mcp_transport(
    path: str, headers: list[tuple[bytes, bytes]], status: int
) -> None:
    from inventory_mcp.server import RequireRole

    async def downstream(scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    async def receive() -> dict:
        return {"type": "http.request", "body": b""}

    scope = {"type": "http", "path": path, "headers": headers, "method": "POST"}
    await RequireRole(downstream, "Inventory.Read")(scope, receive, send)

    assert sent[0]["status"] == status
