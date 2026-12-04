import os
import re

import httpx
from langchain.tools import tool
from langchain_core.tools import ToolException


def _get(path: str, params: dict[str, str] | None = None) -> dict[str, object]:
    endpoint = os.environ["INVENTORY_API_URL"].strip()
    api_key = os.environ["INVENTORY_API_KEY"].strip()
    if not endpoint or not api_key:
        raise ToolException("INVENTORY_API_URL and INVENTORY_API_KEY must be set.")
    try:
        response = httpx.get(
            endpoint.rstrip("/") + path,
            params=params,
            headers={"X-API-Key": api_key},
            timeout=15.0,
            follow_redirects=False,
        )
    except httpx.RequestError:
        raise ToolException(
            "The outdoor inventory API could not be reached. Try again later."
        ) from None
    if response.status_code == 404:
        raise ToolException("The outdoor catalog does not recognize this SKU. Check the SKU.")
    if response.status_code == 401:
        raise ToolException(
            "Inventory API authentication failed. Ask the operator to check the key."
        )
    if response.status_code == 400:
        raise ToolException(
            "Inventory API rejected the query. Check the filters, decimal price, and cursor."
        )
    if not response.is_success:
        raise ToolException(
            f"Inventory API returned HTTP {response.status_code}. The lookup did not succeed."
        )
    try:
        result = response.json()
    except ValueError:
        raise ToolException(
            "Inventory API returned invalid JSON. The lookup did not succeed."
        ) from None
    if not isinstance(result, dict):
        raise ToolException(
            "Inventory API returned an unexpected response. The lookup did not succeed."
        )
    return result


@tool
def search_outdoor_products(
    query: str,
    max_price: str | None = None,
    in_stock: bool | None = None,
    cursor: str | None = None,
) -> dict[str, object]:
    """Search the outdoor catalog for hiking boots, tents, backpacks, and other gear.

    All query words must match. Use a few keywords such as "waterproof boot",
    not a full question. max_price is a USD amount with two decimal places,
    such as "130.00". in_stock filters availability when supplied.
    Returns up to five products with exact SKUs, prices, and current availability.
    To get another page, pass nextCursor as cursor and keep the same filters.
    This is not the Street Archive clothing catalog.
    """
    params = {"query": query, "limit": "5"}
    if max_price is not None:
        params.update(maxPrice=max_price, currency="USD")
    if in_stock is not None:
        params["inStock"] = str(in_stock).lower()
    if cursor is not None:
        params["cursor"] = cursor
    return _get("/products", params)


@tool
def get_outdoor_product(sku: str) -> dict[str, object]:
    """Get one exact outdoor catalog SKU, including price and available quantity.

    Use a SKU returned by search_outdoor_products. SKUs are case-sensitive.
    Prices are decimal currency amounts, not cents. Availability is not a reservation.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", sku):
        raise ToolException("Invalid outdoor SKU. Use an exact SKU from the catalog.")
    return _get(f"/products/{sku}")


search_outdoor_products.handle_tool_error = True
get_outdoor_product.handle_tool_error = True
