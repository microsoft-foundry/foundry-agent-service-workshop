import os
import re

import uvicorn
from mcp.server.lowlevel.server import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings

from inventory_mcp.server import create_app
from inventory_mcp.telemetry import configure_tracing


def main() -> None:
    name = os.environ["CONTAINER_APP_NAME"]
    suffix = os.environ["CONTAINER_APP_ENV_DNS_SUFFIX"]
    hosts = {f"{name}.{suffix}"}
    if revision_host := os.environ.get("CONTAINER_APP_HOSTNAME"):
        hosts.add(revision_host)
    hostname = r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"
    if not all(re.fullmatch(hostname, host) for host in hosts):
        raise ValueError("Invalid Container App hostname")

    # Container Apps auth validates the token; the server checks the app role.
    app = create_app(
        public_base_url=f"https://{name}.{suffix}", required_role="Inventory.Read"
    )
    endpoints = [
        route.endpoint
        for route in app.routes
        if getattr(route, "path", None) == "/mcp"
        and isinstance(route.endpoint, StreamableHTTPASGIApp)
    ]
    if len(endpoints) != 1:
        raise RuntimeError("The inventory MCP HTTP transport was not found")
    # The reference factory enables localhost-only transport security.
    endpoints[0].session_manager.security_settings = TransportSecuritySettings(
        allowed_hosts=[
            "127.0.0.1:*",
            "localhost:*",
            *[value for host in sorted(hosts) for value in (host, f"{host}:*")],
        ],
        allowed_origins=[
            *[
                value
                for host in sorted(hosts)
                for value in (f"https://{host}", f"https://{host}:*")
            ],
        ],
    )
    provider = configure_tracing()
    try:
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
    finally:
        provider.shutdown()


if __name__ == "__main__":
    main()
