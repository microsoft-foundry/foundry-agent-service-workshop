import os

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from langchain.agents import create_agent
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


def build_agent(model: BaseChatModel) -> CompiledStateGraph:
    checkpointer = FoundryCheckpointSaver()
    return create_agent(
        model=model,
        tools=[lookup_order, create_return, knowledge_base_retrieve],
        system_prompt=SYSTEM_PROMPT,
        name="shopping-assistant",
        checkpointer=checkpointer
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
                graph = build_agent(model)
                ResponsesHostServer(graph).run()


if __name__ == "__main__":
    main()
