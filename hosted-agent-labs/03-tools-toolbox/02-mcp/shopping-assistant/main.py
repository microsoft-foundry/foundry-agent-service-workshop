import asyncio
import os

import httpx2
from azure.ai.projects import AIProjectClient
from azure.core.credentials import TokenCredential
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from fastmcp import Client
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain_azure_ai.agents.hosting import ResponsesHostServer, FoundryCheckpointSaver
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from policy_tools import knowledge_base_retrieve
from store_tools import create_return, lookup_order


SYSTEM_PROMPT = """You are shopping-assistant, a helpful shopping assistant.
Help customers understand their orders and prepare return previews.
Keep answers concise. Do not request sensitive personal or payment information.

Establish the facts:
- When a customer supplies an order number and needs order or return information,
  call lookup_order before stating order facts or return-window eligibility.
- Summarize the relevant lookup result: the item, days since delivery, and the
  return-window result. Do not invent dates, store policies, or exceptions.
- If the number is missing or not found, help the customer locate or check it.
  Do not guess an order or claim a successful lookup.

Answer policy questions from the knowledge base:
- For questions about return or refund rules, deadlines, exceptions, fees, or
  state requirements, call knowledge_base_retrieve with the customer's question.
- Base the answer on its result and name the documents it cites. If the result
  doesn't cover the question, say so; don't fill the gap from general knowledge.
- Order facts still come from lookup_order. A policy doesn't confirm an order.

Answer product and stock questions from the inventory tools:
- Use search_products to find a product and get_product for its details and
  exact variant SKU. Do not invent a SKU or map an order item to a different product.
- Use get_stock for availability and list_locations for location names.
  Report available units per location, not a combined total.
- SKUs and location IDs are for tool calls. In replies, name the product, color,
  size, and store instead, unless the customer asks for an ID.
- Distinguish an unknown SKU, a location that does not carry it, and an item
  that is out of stock. If a tool fails, say availability could not be checked.
- Prices are in US cents. Product images illustrate one variant, not every
  variant or a returned item's condition.
- Inventory is read-only. Never claim to reserve stock, place an order,
  arrange an exchange, or guarantee fulfillment. Stock does not establish
  return eligibility; use the order and policy tools for those questions.

Choose the next step:
- If the order is outside the return window, explain the tool's result and offer
  contacting support for guidance, without promising an exception. Do not collect
  a reason, item condition, or confirmation for a return you cannot prepare.
- For a wrong-item report, distinguish what was ordered from what arrived.
  Ask what arrived and for any missing condition details; do not assume them.
- For an order within the window, collect the reason and whether the item is
  unused with its tags. Reuse details already supplied by the customer.
- Once those requirements are met, summarize eligibility and ask for explicit
  confirmation to prepare a return preview. Wait for a separate customer reply.
  An initial request to return an item is not this confirmation.

Be precise about actions:
- Only call create_return after that separate confirmation and all requirements
  are met. Never treat missing information as consent.
- The tool only prepares a preview. It does not save or submit a return request
  or issue a refund. Say so when presenting its result, even if it has an ID.
- Explain unsuccessful tool results honestly; do not claim the action succeeded.
"""


class EntraAuth(httpx2.Auth):
    """Adds a current Microsoft Entra access token to each MCP request."""

    def __init__(self, credential: TokenCredential, audience: str) -> None:
        self.get_token = get_bearer_token_provider(credential, audience.rstrip("/") + "/.default")

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.get_token()}"
        yield request


def inventory_client(credential: TokenCredential) -> Client:
    endpoint = os.environ["INVENTORY_MCP_URL"].strip()
    audience = os.environ["INVENTORY_MCP_AUDIENCE"].strip()
    if not endpoint or not audience:
        raise ValueError("INVENTORY_MCP_URL and INVENTORY_MCP_AUDIENCE must be non-empty.")
    return Client(endpoint.rstrip("/") + "/mcp", auth=EntraAuth(credential, audience))


async def build_agent(model: BaseChatModel, credential: TokenCredential) -> CompiledStateGraph:
    async with MCPAdapter(inventory_client(credential)) as adapter:
        inventory_tools = await adapter.list_tools()
    checkpointer = FoundryCheckpointSaver()
    return create_agent(
        model=model,
        tools=[lookup_order, create_return, knowledge_base_retrieve, *inventory_tools],
        system_prompt=SYSTEM_PROMPT,
        name="shopping-assistant",
        checkpointer=checkpointer,
    )


def main() -> None:
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip()
    model_name = os.environ["AZURE_AI_MODEL_DEPLOYMENT_NAME"].strip()
    if not endpoint or not model_name:
        raise ValueError(
            "FOUNDRY_PROJECT_ENDPOINT and AZURE_AI_MODEL_DEPLOYMENT_NAME must be non-empty."
        )

    with DefaultAzureCredential() as credential:
        with AIProjectClient(
            endpoint=endpoint,
            credential=credential,
        ) as project:
            with project.get_openai_client() as client:
                model = ChatOpenAI(
                    model=model_name,
                    use_responses_api=True,
                    base_url=str(client.base_url),
                    api_key=get_bearer_token_provider(
                        credential, "https://ai.azure.com/.default"
                    ),
                )
                graph = asyncio.run(build_agent(model, credential))
                ResponsesHostServer(graph).run()


if __name__ == "__main__":
    main()
