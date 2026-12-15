"""Discover the inventory tools and call one without a model."""

import argparse
import asyncio
import json
import os

from azure.identity import DefaultAzureCredential
from fastmcp import Client
from fastmcp.client.auth import BearerAuth
from langchain.mcp import MCPAdapter
from langchain_core.messages import ToolMessage


async def explore(url: str, name: str | None, arguments: dict) -> int:
    # The server only accepts a Microsoft Entra token issued for its audience.
    audience = os.environ["INVENTORY_MCP_AUDIENCE"].strip()
    with DefaultAzureCredential() as credential:
        token = credential.get_token(audience.rstrip("/") + "/.default").token
    client = Client(url.rstrip("/") + "/mcp", auth=BearerAuth(token))
    async with MCPAdapter(client) as adapter:
        tools = await adapter.list_tools()
    if name is None:
        for tool in tools:
            print(f"\n{tool.name}: {tool.description}")
            print(json.dumps(tool.args, indent=2))
        return 0
    selected = next((tool for tool in tools if tool.name == name), None)
    if selected is None:
        print(f"Tool not found: {name}. Run without --tool to discover the tools.")
        return 1
    result = await selected.ainvoke(
        {"type": "tool_call", "name": selected.name, "id": "explore", "args": arguments}
    )
    if not isinstance(result, ToolMessage):
        raise ValueError(f"{name} did not return a tool message.")
    if result.status == "error":
        print(f"Tool error: {result.text}")
        return 1
    print(json.dumps(result.artifact["structured_content"], indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Inventory base URL from setup, without /mcp.")
    parser.add_argument("--tool", help="Name of a discovered tool to call.")
    parser.add_argument("arguments", nargs="*", metavar="name=value", help="String tool arguments.")
    args = parser.parse_intermixed_args()
    arguments = {}
    for argument in args.arguments:
        key, separator, value = argument.partition("=")
        if not key or not separator:
            parser.error("Use name=value for each string argument.")
        arguments[key] = value
    return asyncio.run(explore(args.url, args.tool, arguments))


if __name__ == "__main__":
    raise SystemExit(main())
