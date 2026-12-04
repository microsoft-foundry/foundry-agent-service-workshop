"""List the inventory API operations and send a GET request without a model."""

import argparse
import json
import os

import httpx


def list_operations(client: httpx.Client) -> int:
    spec = client.get("/openapi.json").raise_for_status().json()
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            print(f"\n{method.upper()} {path}: {operation.get('summary', '')}")
            for parameter in operation.get("parameters", []):
                if "$ref" in parameter:
                    name = parameter["$ref"].rsplit("/", 1)[-1]
                    parameter = spec["components"]["parameters"][name]
                print(f"  {parameter['in']:<6} {parameter['name']}")
    return 0


def call(client: httpx.Client, path: str, query: dict) -> int:
    response = client.get(path, params=query)
    print(f"HTTP {response.status_code}")
    try:
        print(json.dumps(response.json(), indent=2))
    except ValueError:
        print(response.text)
    return 0 if response.is_success else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", help="API path to GET, such as /products.")
    parser.add_argument("query", nargs="*", metavar="name=value", help="Query parameters.")
    args = parser.parse_args()
    url = os.environ.get("INVENTORY_API_URL", "").strip()
    key = os.environ.get("INVENTORY_API_KEY", "").strip()
    if not url or not key:
        parser.error("Inventory API settings are missing. Repeat step 1 in this terminal.")
    query = {}
    for item in args.query:
        name, separator, value = item.partition("=")
        if not name or not separator:
            parser.error("Use name=value for each query parameter.")
        query[name] = value
    with httpx.Client(base_url=url, headers={"X-API-Key": key}, timeout=15) as client:
        if args.path is None:
            return list_operations(client)
        return call(client, args.path, query)


if __name__ == "__main__":
    raise SystemExit(main())
