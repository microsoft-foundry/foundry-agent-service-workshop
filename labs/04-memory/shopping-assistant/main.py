import asyncio
import os

import httpx2
from azure.ai.projects import AIProjectClient
from azure.core.credentials import TokenCredential
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from fastmcp import Client
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.mcp import MCPAdapter
from langchain_azure_ai.agents.hosting import ResponsesHostServer, FoundryCheckpointSaver
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from memory import ShopperMemory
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
  state requirements, call refund_policies___knowledge_base_retrieve.
- Base the answer on its result and name the documents it cites. If the result
  doesn't cover the question, say so; don't fill the gap from general knowledge.
- Order facts still come from lookup_order. A policy doesn't confirm an order.

Answer Street Archive product and stock questions from the inventory___ tools:
- Use inventory___search_products to find a product and inventory___get_product
  for its details and exact variant SKU. Do not invent a SKU or map an order item
  to a different product.
- Use inventory___get_stock for availability and inventory___list_locations for
  location names. Report available units per location, not a combined total.
- SKUs and location IDs are for tool calls. In replies, name the product, color,
  size, and store instead, unless the customer asks for an ID.
- Distinguish an unknown SKU, a location that does not carry it, and an item
  that is out of stock. If a tool fails, say availability could not be checked.
- These catalog prices are in US cents. Product images illustrate one variant,
  not every variant or a returned item's condition.

Answer outdoor gear questions from the inventory_api___ tools:
- For a customer-named product, use inventory_api___findProducts with
  product-name keywords, match the requested variant in the results, then pass
  only that result's exact SKU to inventory_api___getProduct. Never infer or
  reformat an SKU.
- If a search or product lookup fails, say you could not verify the catalog
  result. Do not invent a product, price, or availability, or switch catalogs.
- When using maxPrice, include currency="USD"; the API requires both filters.
- Search uses literal keywords, not semantic matching. If there are no matches,
  try fewer keywords before concluding that the catalog has no suitable product.
- This is a separate catalog from Street Archive's clothing and beauty products.
  Always use inventory_api___ tools for outdoor products. Do not send outdoor
  SKUs to the inventory___ tools or merge products across catalogs. An order
  item is not proof of a matching catalog SKU.
- Describe outdoor products by name and variant, not SKU, unless the customer
  asks for it.
- These prices are decimal currency amounts: "119.00" USD means $119.00, not $1.19.
  Report availableQuantity and its asOf timestamp, not per-location stock.
- A page is not the whole catalog. Use nextCursor with the same filters if more
  results are needed. Do not invent stock or prices when a tool reports an error.

Use web_search for general public information that no other tool covers,
such as how to care for a material or what a product term means:
- Call it directly. The app asks the customer to approve each search before it
  runs, so don't ask for permission in your reply. If the search is declined,
  answer without it and say so.
- Never use it for store policies, order facts, prices, or stock.
- Search queries leave the store. Never include order numbers, names, or other
  personal details in a query.
- Say which facts came from the web and name the sources it returns.

All inventory access is read-only:
- Never claim to reserve stock, place an order, arrange an exchange, or guarantee
  fulfillment. Stock does not establish return eligibility; use the order and
  policy tools for those questions.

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

# Tools that always pause for the customer, whatever the Toolbox says.
ALWAYS_ASK = {"web_search"}


class EntraAuth(httpx2.Auth):
    """Adds a current Microsoft Entra access token to each MCP request."""

    def __init__(self, credential: TokenCredential) -> None:
        self.get_token = get_bearer_token_provider(credential, "https://ai.azure.com/.default")

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.get_token()}"
        yield request


def toolbox_client(credential: TokenCredential) -> Client:
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip().rstrip("/")
    toolbox = os.environ["SHOPPING_TOOLBOX_NAME"].strip()
    url = f"{endpoint}/toolboxes/{toolbox}/mcp?api-version=v1"
    return Client(url, auth=EntraAuth(credential))


def toolbox_requires_approval(tool: BaseTool) -> bool:
    meta = tool.metadata["mcp"]["tool"].get("_meta") or {}
    return meta.get("tool_configuration", {}).get("require_approval") == "always"


async def build_agent(
    model: BaseChatModel, credential: TokenCredential, memory: ShopperMemory
) -> CompiledStateGraph:
    if not os.environ.get("SHOPPING_TOOLBOX_NAME", "").strip():
        raise ValueError("SHOPPING_TOOLBOX_NAME must be set.")
    async with MCPAdapter(toolbox_client(credential)) as adapter:
        toolbox_tools = await adapter.list_tools()
    ask_first = {t.name for t in toolbox_tools if toolbox_requires_approval(t)} | ALWAYS_ASK
    approval = HumanInTheLoopMiddleware(
        interrupt_on={name: {"allowed_decisions": ["approve", "reject"]} for name in ask_first},
        description_prefix="The shopping assistant wants to run this tool",
    )
    return create_agent(
        model=model,
        tools=[lookup_order, create_return, *toolbox_tools],
        system_prompt=SYSTEM_PROMPT,
        middleware=[approval, memory],
        name="shopping-assistant",
        checkpointer=FoundryCheckpointSaver(),
    )


def main() -> None:
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip()
    model_name = os.environ["AZURE_AI_MODEL_DEPLOYMENT_NAME"].strip()
    memory_store = os.environ["MEMORY_STORE_NAME"].strip()
    if not endpoint or not model_name or not memory_store:
        raise ValueError(
            "FOUNDRY_PROJECT_ENDPOINT, AZURE_AI_MODEL_DEPLOYMENT_NAME, and "
            "MEMORY_STORE_NAME must be non-empty."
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
                    api_key=get_bearer_token_provider(credential, "https://ai.azure.com/.default"),
                )
                memory = ShopperMemory(project, memory_store)
                graph = asyncio.run(build_agent(model, credential, memory))
                ResponsesHostServer(graph).run()


if __name__ == "__main__":
    main()
