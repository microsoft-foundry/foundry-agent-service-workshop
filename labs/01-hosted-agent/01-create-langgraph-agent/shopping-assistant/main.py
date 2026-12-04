import json
import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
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
    return create_agent(
        model=model,
        tools=[lookup_order, create_return],
        system_prompt=SYSTEM_PROMPT,
        name="shopping-assistant",
        checkpointer=MemorySaver(),
    )


def run_local_chat(graph: CompiledStateGraph) -> None:
    config = {"configurable": {"thread_id": "local-chat"}}
    message_count = 0
    print("Chat with the shopping assistant. Type 'exit' to stop.")

    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if user_input.lower() in {"exit", "quit"}:
            return
        if not user_input:
            continue

        result = graph.invoke(
            {"messages": [{"role": "user", "content": user_input}]}, config
        )
        new_messages = result["messages"][message_count:]
        for message in new_messages:
            if isinstance(message, AIMessage) and message.tool_calls:
                for tool_call in message.tool_calls:
                    arguments = json.dumps(tool_call["args"], sort_keys=True)
                    print(f"\nTool call: {tool_call['name']}({arguments})")
            elif isinstance(message, ToolMessage):
                print(f"Tool result ({message.name}): {message.content}")
            elif isinstance(message, AIMessage):
                print(f"\nAssistant: {message.text}")
        message_count = len(result["messages"])


def main() -> None:
    load_dotenv(Path(__file__).with_name(".env"))
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip()
    model_name = os.environ["MODEL_DEPLOYMENT_NAME"].strip()
    if not endpoint or not model_name:
        raise ValueError(
            "FOUNDRY_PROJECT_ENDPOINT and MODEL_DEPLOYMENT_NAME must be non-empty."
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
                run_local_chat(graph)


if __name__ == "__main__":
    main()
