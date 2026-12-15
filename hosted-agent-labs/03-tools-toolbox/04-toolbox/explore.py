"""List the shopping Toolbox's tools, or call one, without a model."""

import argparse
import asyncio
import os

import httpx2
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from fastmcp import Client
from fastmcp.exceptions import ToolError
from mcp.shared.exceptions import MCPError


class EntraAuth(httpx2.Auth):
    def __init__(self) -> None:
        self.get_token = get_bearer_token_provider(
            DefaultAzureCredential(), "https://ai.azure.com/.default"
        )

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.get_token()}"
        yield request


async def run(url: str, tool: str | None, arguments: dict) -> int:
    async with Client(url, auth=EntraAuth()) as client:
        if tool is None:
            for item in await client.list_tools():
                config = (item.meta or {}).get("tool_configuration", {})
                approval = config.get("require_approval", "not set")
                print(f"{item.name:<45} approval: {approval}")
            return 0
        try:
            result = await client.call_tool(tool, arguments)
        except (MCPError, ToolError) as error:
            print(f"Tool error: {error}")
            return 1
        for block in result.content:
            text = block.resource.text if block.type == "resource" else getattr(block, "text", "")
            print(text[:2000])
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", nargs="?", help="Tool to call, such as inventory___list_locations.")
    parser.add_argument("arguments", nargs="*", help="Tool arguments as name=value pairs.")
    parser.add_argument("--version", help="Use this Toolbox version instead of the default.")
    args = parser.parse_args()
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip().rstrip("/")
    toolbox = os.environ.get("SHOPPING_TOOLBOX_NAME", "").strip()
    if not endpoint or not toolbox:
        parser.error("Toolbox settings are missing. Repeat step 1 in this terminal.")
    version = f"/versions/{args.version}" if args.version else ""
    url = f"{endpoint}/toolboxes/{toolbox}{version}/mcp?api-version=v1"
    if any("=" not in pair for pair in args.arguments):
        parser.error("Write each tool argument as name=value.")
    arguments = dict(pair.split("=", 1) for pair in args.arguments)
    return asyncio.run(run(url, args.tool, arguments))


if __name__ == "__main__":
    raise SystemExit(main())
