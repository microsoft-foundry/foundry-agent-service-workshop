import os

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from langchain.agents import create_agent
from langchain_azure_ai.agents.hosting import ResponsesHostServer, FoundryCheckpointSaver
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph

from store_tools import create_return, lookup_order


SYSTEM_PROMPT = """You are shopping-assistant, a helpful shopping assistant.
Be clear and concise.
Do not request sensitive personal or payment information.
Do not claim to save a return or issue a refund.
For a return request with an order number, ask the customer to confirm it
in a separate reply before looking it up. If they do not have an order
number, help them locate it.
For a wrong-item report, ask what item arrived.
"""


def build_agent(model: BaseChatModel) -> CompiledStateGraph:
    checkpointer = FoundryCheckpointSaver()
    return create_agent(
        model=model,
        tools=[lookup_order, create_return],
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
