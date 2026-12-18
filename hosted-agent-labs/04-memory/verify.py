"""Verify Lab 04: the shopping assistant is wired to the Foundry memory store."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT_FOLDER = "hosted-agent-labs/04-memory/shopping-assistant"
API_VERSION = "2025-11-15-preview"
AZ = shutil.which("az") or "az"
AZD = shutil.which("azd") or "azd"
FOUNDRY_USER_ROLE_ID = "53ca6127-db72-4b80-b1b0-d745d6d5456d"


def run(*command: str) -> str | None:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def setting(name: str) -> str | None:
    return run(AZD, "env", "get-value", name)


def check(label: str, ok: bool) -> bool:
    print(f"{'PASS' if ok else 'FAIL'}: {label}")
    return ok


def main() -> int:
    results = []
    names = ("LAB_ID", "FOUNDRY_PROJECT_ENDPOINT", "MEMORY_STORE_NAME", "AZURE_AI_PROJECT_ID")
    values = {name: setting(name) for name in names}
    for name in names:
        results.append(check(f"{name} is set", bool(values[name])))
    if not all(values.values()):
        print("RESULT: FAIL")
        return 1
    agent = f"shopping-assistant-{values['LAB_ID']}"

    config = (ROOT / "azure.yaml").read_text(encoding="utf-8")
    service = config.split(f"    {agent}:\n", 1)[-1].split("\n    shopping-assistant", 1)[0]
    results.append(check("azure.yaml points the agent at this lab's folder",
                         f"project: {AGENT_FOLDER}" in service))
    results.append(check("azure.yaml passes the memory store name",
                         "MEMORY_STORE_NAME:" in service))

    endpoint = values["FOUNDRY_PROJECT_ENDPOINT"].rstrip("/")
    store = run(AZ, "rest", "--resource", "https://ai.azure.com", "--url",
                f"{endpoint}/memory_stores/{values['MEMORY_STORE_NAME']}"
                f"?api-version={API_VERSION}")
    options = (json.loads(store or "{}").get("definition") or {}).get("options") or {}
    results.append(check("Memory store exists with user profile and chat summary memory",
                         options.get("user_profile_enabled") is True
                         and options.get("chat_summary_enabled") is True))
    results.append(check("Memory store has 30-day default retention",
                         options.get("default_ttl_seconds") == 2592000))

    shown = run(AZD, "ai", "agent", "show", agent, "--output", "json")
    deployed = json.loads(shown or "{}")
    env = (deployed.get("definition") or {}).get("environment_variables") or {}
    results.append(check("Latest agent version uses the memory store",
                         env.get("MEMORY_STORE_NAME") == values["MEMORY_STORE_NAME"]))
    principal = (deployed.get("instance_identity") or {}).get("principal_id")
    project_id = values["AZURE_AI_PROJECT_ID"].rstrip("/")
    project_scope = re.fullmatch(
        r"/subscriptions/[^/]+/resourceGroups/[^/]+/providers/"
        r"Microsoft\.CognitiveServices/accounts/[^/]+/projects/[^/]+",
        project_id, re.IGNORECASE,
    )
    assignments = None
    if principal and project_scope:
        assignments = run(AZ, "role", "assignment", "list",
                          "--assignee-object-id", principal, "--scope", project_id,
                          "--fill-principal-name", "false",
                          "--output", "json")
    results.append(check(
        "Agent identity has Foundry User assigned on this project",
        bool(assignments) and any(
            grant.get("principalId", "").lower() == principal.lower()
            and grant.get("scope", "").rstrip("/").lower() == project_id.lower()
            and grant.get("roleDefinitionId", "").lower().endswith("/" + FOUNDRY_USER_ROLE_ID)
            for grant in json.loads(assignments)
        ),
    ))

    passed = all(results)
    print(f"RESULT: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
