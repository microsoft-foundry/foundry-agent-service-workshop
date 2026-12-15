import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver

from inventory_tools import get_outdoor_product, search_outdoor_products
from main import build_agent


class ToolCallingModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        self.bound_names = {item.name for item in tools}
        return self

    bound_names: set[str] = set()


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.settings = patch.dict(
            os.environ,
            {
                "INVENTORY_API_URL": "https://inventory.example/",
                "INVENTORY_API_KEY": "test-key-not-a-real-credential",
                "INVENTORY_MCP_URL": "https://mcp.example",
                "INVENTORY_MCP_AUDIENCE": "api://tenant/inventory",
            },
        )
        self.settings.start()
        self.addCleanup(self.settings.stop)

    def test_search_builds_authenticated_filtered_get_and_keeps_pagination(self):
        page = {"items": [{"sku": "BOOT-SUMMIT-BRN-09"}], "nextCursor": "BOOT-SUMMIT-BRN-09"}
        with patch("inventory_tools.httpx.get", return_value=httpx.Response(200, json=page)) as get:
            result = search_outdoor_products.invoke(
                {
                    "query": "waterproof boot",
                    "max_price": "130.00",
                    "in_stock": False,
                    "cursor": "ABC",
                }
            )
        self.assertEqual(result, page)
        self.assertEqual(get.call_args.args, ("https://inventory.example/products",))
        self.assertEqual(
            get.call_args.kwargs["params"],
            {
                "query": "waterproof boot",
                "limit": "5",
                "maxPrice": "130.00",
                "currency": "USD",
                "inStock": "false",
                "cursor": "ABC",
            },
        )
        self.assertEqual(
            get.call_args.kwargs["headers"]["X-API-Key"],
            os.environ["INVENTORY_API_KEY"],
        )
        self.assertFalse(get.call_args.kwargs["follow_redirects"])

    def test_unknown_sku_is_a_tool_error_not_zero_stock(self):
        with patch("inventory_tools.httpx.get", return_value=httpx.Response(404)):
            result = get_outdoor_product.invoke(
                {
                    "type": "tool_call",
                    "name": "get_outdoor_product",
                    "id": "missing",
                    "args": {"sku": "NOT-A-SKU"},
                }
            )
        self.assertEqual(result.status, "error")
        self.assertIn("does not recognize", result.content)

    def test_unsafe_sku_cannot_change_the_request_path(self):
        with patch("inventory_tools.httpx.get") as get:
            for sku in ("../holds", "..", "BOOT?key=value", "https://other.example"):
                with self.subTest(sku=sku):
                    self.assertIn("Invalid outdoor SKU", get_outdoor_product.invoke({"sku": sku}))
        get.assert_not_called()

    def test_failures_do_not_return_headers_or_server_bodies(self):
        secret = os.environ["INVENTORY_API_KEY"]
        for status in (301, 400, 401, 500):
            with (
                self.subTest(status=status),
                patch(
                    "inventory_tools.httpx.get", return_value=httpx.Response(status, text=secret)
                ),
            ):
                result = search_outdoor_products.invoke({"query": "boot"})
                self.assertIsInstance(result, str)
                self.assertNotIn(secret, result)
        with patch("inventory_tools.httpx.get", side_effect=httpx.ReadTimeout(secret)):
            result = get_outdoor_product.invoke({"sku": "BOOT-SUMMIT-BRN-09"})
            self.assertIn("could not be reached", result)
            self.assertNotIn(secret, result)
        for response in (httpx.Response(200, text="not JSON"), httpx.Response(200, json=[])):
            with patch("inventory_tools.httpx.get", return_value=response):
                self.assertIn("did not succeed", get_outdoor_product.invoke({"sku": "ABC"}))

    def test_agent_retains_earlier_tools_and_calls_api_after_startup(self):
        def remote_lookup(query: str) -> str:
            """Look up inventory."""
            return query

        remote_tools = [
            tool(name)(remote_lookup)
            for name in ("search_products", "get_product", "get_stock", "list_locations")
        ]
        model = ToolCallingModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "get_outdoor_product",
                            "args": {"sku": "BOOT-SUMMIT-BRN-09"},
                            "id": "api",
                        }
                    ],
                ),
                AIMessage(content="Done."),
            ]
        )
        with (
            patch("main.MCPAdapter") as adapter,
            patch("main.FoundryCheckpointSaver", return_value=MemorySaver()),
        ):
            adapter.return_value.__aenter__.return_value.list_tools = AsyncMock(
                return_value=remote_tools
            )
            agent = asyncio.run(build_agent(model, MagicMock()))
        with patch(
            "inventory_tools.httpx.get",
            return_value=httpx.Response(
                200, json={"sku": "BOOT-SUMMIT-BRN-09", "price": {"current": "119.00"}}
            ),
        ):
            result = asyncio.run(
                agent.ainvoke(
                    {"messages": [{"role": "user", "content": "Check the boot."}]},
                    {"configurable": {"thread_id": "api-test"}},
                )
            )
        messages = [message for message in result["messages"] if isinstance(message, ToolMessage)]
        self.assertEqual(len(messages), 1)
        self.assertEqual(json.loads(messages[0].content)["price"]["current"], "119.00")
        self.assertEqual(
            model.bound_names,
            {
                "lookup_order",
                "create_return",
                "knowledge_base_retrieve",
                "search_products",
                "get_product",
                "get_stock",
                "list_locations",
                "search_outdoor_products",
                "get_outdoor_product",
            },
        )


if __name__ == "__main__":
    unittest.main()
