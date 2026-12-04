import argparse
import os

import uvicorn

from inventory_mcp.server import create_app
from inventory_mcp.telemetry import configure_tracing


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the workshop inventory MCP server."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    public_base_url = os.environ.get("PUBLIC_BASE_URL") or (
        f"http://{args.host}:{args.port}"
    )
    provider = configure_tracing()
    try:
        uvicorn.run(
            create_app(public_base_url=public_base_url), host=args.host, port=args.port
        )
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
