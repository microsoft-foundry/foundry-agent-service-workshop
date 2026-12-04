import asyncio
import os
import unittest
from typing import ClassVar
from unittest.mock import patch

from azure.identity import DefaultAzureCredential
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from main import build_agent


class ToolCallingModel(FakeMessagesListChatModel):
    bound_tool_names: ClassVar[set[str]] = set()

    def bind_tools(self, tools, **kwargs):
        type(self).bound_tool_names = {tool.name for tool in tools}
        return self


@unittest.skipUnless(
    os.environ.get("INVENTORY_MCP_URL") and os.environ.get("INVENTORY_MCP_AUDIENCE"),
    "Requires a running inventory server",
)
class InventoryIntegrationTests(unittest.TestCase):
    def test_agent_calls_discovered_tool_after_startup_loop_closes(self):
        model = ToolCallingModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "get_stock",
                            "args": {"sku": "SA-0001-INK-M"},
                            "id": "stock-call",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="Done."),
            ]
        )
        with patch("main.FoundryCheckpointSaver", return_value=MemorySaver()):
            agent = asyncio.run(build_agent(model, DefaultAzureCredential()))
        result = asyncio.run(
            agent.ainvoke(
                {"messages": [{"role": "user", "content": "Check stock."}]},
                {"configurable": {"thread_id": "test-inventory"}},
            )
        )
        messages = [message for message in result["messages"] if isinstance(message, ToolMessage)]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].status, "success")
        self.assertEqual(messages[0].artifact["structured_content"]["sku"], "SA-0001-INK-M")
        self.assertEqual(
            model.bound_tool_names,
            {
                "lookup_order",
                "create_return",
                "knowledge_base_retrieve",
                "search_products",
                "get_product",
                "get_stock",
                "list_locations",
            },
        )


if __name__ == "__main__":
    unittest.main()
