"""Ask the deployed agent a question and approve or reject the tools it pauses on."""

import argparse
import json
import os

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", help="Deployed agent name, such as shopping-assistant-<LAB_ID>.")
    parser.add_argument("question", help="Question for the shopping assistant.")
    args = parser.parse_args()
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip()
    if not endpoint:
        parser.error("FOUNDRY_PROJECT_ENDPOINT is missing. Repeat step 1 in this terminal.")

    with (
        AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential()) as project,
        project.get_openai_client(agent_name=args.agent) as client,
    ):
        response = client.responses.create(input=args.question)
        session = {"agent_session_id": (response.model_extra or {}).get("agent_session_id")}
        while requests := [i for i in response.output if i.type == "mcp_approval_request"]:
            answers = []
            for request in requests:
                # The hosting adapter wraps the paused tool calls in the request arguments.
                for action in json.loads(request.arguments)["value"]["action_requests"]:
                    print(f"\nThe assistant wants to run {action['name']} with {action['args']}")
                approve = input("Approve? [y/N] ").strip().lower() == "y"
                answers.append(
                    {
                        "type": "mcp_approval_response",
                        "approval_request_id": request.id,
                        "approve": approve,
                    }
                )
            response = client.responses.create(
                input=answers, previous_response_id=response.id, extra_body=session
            )
        print(f"\nassistant> {response.output_text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
