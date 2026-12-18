"""Send a two-turn conversation to the deployed hosted agent via the Responses API."""

import argparse
import os

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "agent",
        help="Deployed agent name, such as shopping-assistant-<LAB_ID>.",
    )
    args = parser.parse_args()

    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip()
    if not endpoint:
        parser.error(
            "FOUNDRY_PROJECT_ENDPOINT is missing. "
            "Set it from `azd env get-value FOUNDRY_PROJECT_ENDPOINT`."
        )

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential) as project,
        project.get_openai_client(agent_name=args.agent) as client,
    ):
        first = client.responses.create(
            input="What did I buy in order ORD-1001?",
        )
        print(f"Turn 1> {first.output_text}")

        session_id = (first.model_extra or {}).get("agent_session_id")
        extra_body = {"agent_session_id": session_id} if session_id else None
        follow_up = client.responses.create(
            input="How much did I pay for it?",
            previous_response_id=first.id,
            extra_body=extra_body,
        )
        print(f"Turn 2> {follow_up.output_text}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
