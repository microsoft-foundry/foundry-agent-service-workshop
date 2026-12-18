#!/usr/bin/env python3
"""azd workflow hooks for the Foundry setup quick path."""

import copy
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from argparse import Namespace
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from setup_foundry.shared import (
    AZ,
    ACCOUNT_MISMATCH,
    AZD,
    DEFAULTS,
    HOSTED_AGENT_REGIONS,
    PICKER_SKUS,
    available_quota,
    azure_cli_token_claims,
    az_json,
    az_rest,
    chat_model_options,
    embedding_model_options,
    get_setting,
    has_role_assignment,
    monitoring_names,
    quick_account_name,
    quick_monitoring_names,
    quick_name_id,
    quick_name_label,
    quick_owner_token,
    quick_project_name,
    quick_resource_group,
    quick_search_name,
    resolve_learner_identity,
    search_name,
    signed_in_accounts_differ,
    SUBSCRIPTION_NOT_RESOLVED,
    valid_name_id,
    model_offered,
    validate_model_and_search,
    validate_search_region,
)


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
LAB_MODEL_KEYS = (
    "MODEL_DEPLOYMENT_NAME",
    "FOUNDRY_MODEL",
    "AZURE_AI_MODEL_DEPLOYMENT_NAME",
)
GRAPH = "https://graph.microsoft.com/v1.0"
ARM = "https://management.azure.com"
AZURE_CLI_CLIENT_ID = "04b07795-8ddb-461a-bbee-02f9e1bf7b46"
# Entra roles that can register apps when the tenant blocks user registration.
APP_REGISTRATION_ROLES = {
    "62e90394-69f5-4237-9190-012177145e10",  # Global Administrator
    "9b895d92-2cd3-44c7-9d02-a6ac2d5ea5c3",  # Application Administrator
    "158c047a-c907-4556-b7ef-446551a6b5f7",  # Cloud Application Administrator
    "cf1c38e5-3621-4004-a7cb-879624dced7c",  # Application Developer
}
# One ID, such as a Service Tree ID. The allowlist also keeps the value safe for
# azd to substitute into main.parameters.json.
SERVICE_REFERENCE = re.compile(r"[A-Za-z0-9._:/-]{1,128}")
DEFAULT_WEBCHAT_ORIGIN = "http://localhost:5173"
WEBCHAT_ORIGINS = (DEFAULT_WEBCHAT_ORIGIN, "https://localhost:5173")
ROLE_SUMMARY = (
    "Foundry User (you and project identity), Foundry Project Manager (you), "
    "Search Service Contributor, Search Index Data Contributor, Search Index Data "
    "Reader, Cognitive Services OpenAI User, Monitoring Metrics Publisher, and Log "
    "Analytics Reader"
)


def setting(name: str, fallback: str | None = None) -> str | None:
    value = get_setting(name, os.environ.get("AZURE_ENV_NAME", ""))
    return value if value else fallback


def set_settings(values: dict[str, str], environment: str) -> bool:
    for name, value in values.items():
        result = subprocess.run(
            [AZD, "env", "set", name, value, "--environment", environment],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            print(f"Could not save azd setting {name}.")
            return False
    return True


def lab_env_files(labs: Path) -> list[Path]:
    files = []
    for folder, children, names in os.walk(labs):
        children[:] = [
            child for child in children
            if child not in {".venv", "node_modules", "__pycache__"}
        ]
        if ".env" in names:
            files.append(Path(folder) / ".env")
    return sorted(files)


def update_lab_env_files(old: str, new: str, labs: Path) -> list[Path]:
    """Point lab .env model settings that still use the old deployment at the new one."""
    updated = []
    for path in lab_env_files(labs):
        with path.open(encoding="utf-8", newline="") as file:
            lines = file.read().splitlines(keepends=True)
        changed = False
        for index, line in enumerate(lines):
            key, separator, value = line.partition("=")
            if (
                separator
                and key.strip() in LAB_MODEL_KEYS
                and value.strip().strip("\"'") == old
            ):
                ending = line[len(line.rstrip("\r\n")):]
                lines[index] = f"{key.strip()}={new}{ending}"
                changed = True
        if changed:
            with path.open("w", encoding="utf-8", newline="") as file:
                file.write("".join(lines))
            updated.append(path)
    return updated


def update_root_model_setting(old: str, new: str, repo: Path) -> bool:
    """Update the repository root azd environment used by `azd deploy`."""
    if not (repo / "azure.yaml").exists():
        return False
    name = "AZURE_AI_MODEL_DEPLOYMENT_NAME"
    root_env = os.environ.copy()
    # The setup hook's environment must not override the root project's selection.
    root_env.pop("AZURE_ENV_NAME", None)
    current = subprocess.run(
        [AZD, "env", "get-value", name, "--no-prompt"],
        cwd=repo,
        env=root_env,
        capture_output=True,
        text=True,
        check=False,
    )
    if current.returncode or current.stdout.strip() != old:
        return False
    result = subprocess.run(
        [AZD, "env", "set", name, new, "--no-prompt"],
        cwd=repo,
        env=root_env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Could not update the root azd model setting.")
    return True


def sync_chat_model(old: str | None, new: str) -> None:
    if not old or old == new:
        return
    for path in update_lab_env_files(old, new, REPO / "hosted-agent-labs"):
        print(f"Updated the chat model in {path.relative_to(REPO).as_posix()}.")
    if update_root_model_setting(old, new, REPO):
        print(
            "Updated AZURE_AI_MODEL_DEPLOYMENT_NAME in the repository root azd "
            "environment. Run azd deploy from the repository root to move your "
            "hosted agents to the new model."
        )


def current_subscription() -> str | None:
    subscription = os.environ.get("AZURE_SUBSCRIPTION_ID")
    if subscription:
        return subscription
    result = subprocess.run(
        [AZ, "account", "show", "--query", "id", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def subscription_name(subscription: str) -> str | None:
    result = subprocess.run(
        [
            AZ,
            "account",
            "show",
            "--subscription",
            subscription,
            "--query",
            "name",
            "--output",
            "tsv",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def learner_identity():
    return resolve_learner_identity(
        os.environ.get("AZURE_PRINCIPAL_ID"), current_subscription()
    )


def current_principal_id() -> str | None:
    return learner_identity().principal_id


def quick_preexisting_resources(plan: Namespace, owner_token: str) -> set[str] | None:
    group_id = (
        f"/subscriptions/{plan.subscription}/resourceGroups/{plan.resource_group}"
    )
    account_id = (
        f"{group_id}/providers/Microsoft.CognitiveServices/accounts/{plan.account}"
    )
    search_service_name = getattr(plan, "search_service_name", None) or search_name(
        plan.account
    )
    workspace_name = (
        getattr(plan, "workspace_name", None) or monitoring_names(plan.account)[0]
    )
    app_insights_name = (
        getattr(plan, "app_insights_name", None) or monitoring_names(plan.account)[1]
    )
    search_id = (
        f"{group_id}/providers/Microsoft.Search/searchServices/{search_service_name}"
    )
    expected_ids = {
        account_id.lower(),
        f"{account_id}/projects/{plan.project}".lower(),
        f"{account_id}/deployments/{plan.model_deployment}".lower(),
        f"{account_id}/deployments/{plan.embedding_model}".lower(),
        search_id.lower(),
        f"{group_id}/providers/Microsoft.OperationalInsights/workspaces/"
        f"{workspace_name}".lower(),
        f"{group_id}/providers/Microsoft.Insights/components/"
        f"{app_insights_name}".lower(),
    }
    inventory_suffix = getattr(plan, "inventory_suffix", None)
    if inventory_suffix:
        expected_ids.update(
            f"{group_id}/providers/{resource_type}/{name}".lower()
            for resource_type, name in (
                ("Microsoft.App/managedEnvironments", f"cae-{inventory_suffix}"),
                ("Microsoft.App/containerApps", f"api-inventory-{inventory_suffix}"),
                ("Microsoft.App/containerApps", f"mcp-inventory-{inventory_suffix}"),
                ("Microsoft.ContainerRegistry/registries", f"cr{inventory_suffix}"),
                (
                    "Microsoft.ManagedIdentity/userAssignedIdentities",
                    f"id-inventory-{inventory_suffix}",
                ),
            )
        )
    resources = az_json(
        "resource",
        "list",
        "--resource-group",
        plan.resource_group,
        "--subscription",
        plan.subscription,
        "--query",
        "[].{id:id,tags:tags,location:location}",
    )
    if not isinstance(resources, list):
        print("Could not verify existing setup resources; no resources were changed.")
        return None
    preexisting: set[str] = set()
    for resource in resources:
        if not isinstance(resource, dict):
            continue
        resource_id = resource.get("id", "").rstrip("/").lower()
        if resource_id not in expected_ids:
            continue
        tags = resource.get("tags") or {}
        if tags.get("workshop-setup-owner") != owner_token:
            print(
                f"An existing resource is not owned by this setup: {resource_id}. "
                "It was left unchanged."
            )
            return None
        if resource_id == search_id.lower():
            existing_location = (
                str(resource.get("location") or "").replace(" ", "").lower()
            )
            requested_location = (
                str(getattr(plan, "search_location", "") or "")
                .replace(" ", "")
                .lower()
            )
            if (
                existing_location
                and requested_location
                and existing_location != requested_location
            ):
                print(
                    f"This environment's Azure AI Search service {search_service_name} "
                    f"already exists in {existing_location}, not {plan.search_location}. "
                    "Keep the existing region "
                    f"(azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION "
                    f"{existing_location}), or delete this environment's resources "
                    "with azd -C setup-foundry down --purge and start again. "
                    "No Azure resources were changed."
                )
                return None
        preexisting.add(resource_id)

    if account_id.lower() in preexisting:
        deployments = az_json(
            "cognitiveservices",
            "account",
            "deployment",
            "list",
            "--name",
            plan.account,
            "--resource-group",
            plan.resource_group,
            "--subscription",
            plan.subscription,
        )
        projects = az_json(
            "cognitiveservices",
            "account",
            "project",
            "list",
            "--name",
            plan.account,
            "--resource-group",
            plan.resource_group,
            "--subscription",
            plan.subscription,
        )
        if not isinstance(deployments, list) or not isinstance(projects, list):
            print("Could not verify Foundry child resources; no resources were changed.")
            return None
        deployment_names = {plan.model_deployment.lower(), plan.embedding_model.lower()}
        for item in deployments:
            if not isinstance(item, dict):
                continue
            name = item.get("name", "").split("/")[-1]
            if name.lower() not in deployment_names:
                continue
            if (item.get("tags") or {}).get("workshop-setup-owner") != owner_token:
                print(f"Foundry deployment {name} is not owned by this setup.")
                return None
            preexisting.add(f"{account_id}/deployments/{name}".lower())
        for project in projects:
            if not isinstance(project, dict):
                continue
            if project.get("name", "").split("/")[-1].lower() != plan.project.lower():
                continue
            if (project.get("tags") or {}).get("workshop-setup-owner") != owner_token:
                print(f"Foundry project {plan.project} is not owned by this setup.")
                return None
            project_id = f"{account_id}/projects/{plan.project}"
            preexisting.add(project_id.lower())
            connections = az_json(
                "cognitiveservices",
                "account",
                "project",
                "connection",
                "list",
                "--name",
                plan.account,
                "--project-name",
                plan.project,
                "--resource-group",
                plan.resource_group,
                "--subscription",
                plan.subscription,
            )
            if not isinstance(connections, list):
                print(
                    "Could not verify the monitoring connection; "
                    "no resources were changed."
                )
                return None
            for connection in connections:
                if connection.get("name", "").lower() != "workshop-monitoring":
                    continue
                metadata = (connection.get("properties") or {}).get("metadata") or {}
                if metadata.get("WorkshopSetupOwner") != owner_token:
                    print("The monitoring connection is not owned by this setup.")
                    return None
    return preexisting


def discard_pending_input() -> None:
    # Drop keystrokes typed while the checks ran, so a stray Enter can't answer the next prompt.
    if not sys.stdin.isatty():
        return
    try:
        import termios
    except ImportError:
        termios = None
    if termios is not None:
        try:
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        except (termios.error, OSError, ValueError):
            pass
        return
    try:
        import msvcrt
    except ImportError:
        return
    while msvcrt.kbhit():
        msvcrt.getwch()


def read_answer(prompt: str) -> str | None:
    """Return a non-empty lowercase answer, re-asking on blank lines; None on EOF."""
    for _ in range(3):
        try:
            answer = input(prompt).strip().lower()
        except EOFError:
            return None
        if answer:
            return answer
    return None


def prompt_for_approval() -> bool:
    explicit = os.environ.get("WORKSHOP_APPROVE_PROVISION")
    if explicit is not None:
        return explicit.strip().lower() in {"yes", "y", "true"}
    discard_pending_input()
    for _ in range(3):
        answer = read_answer("Approve these changes? [yes/no]: ")
        if answer in {"yes", "y"}:
            return True
        if answer is None or answer in {"no", "n"}:
            return False
        print("Please type yes or no.")
    return False


def show_app_registration_metadata_notice(
    deploy_inventory: str,
    deploy_webchat_auth: str,
    service_reference: str,
) -> None:
    if (
        not sys.stdin.isatty()
        or os.environ.get("WORKSHOP_APPROVE_PROVISION") is not None
        or service_reference not in {"", "__none__"}
        or (deploy_inventory != "true" and deploy_webchat_auth != "true")
    ):
        return
    print(
        "Notice: Some organizations require a service management reference or "
        "other metadata on new app registrations. Ask your tenant administrator "
        "for the value and set WORKSHOP_SERVICE_MANAGEMENT_REFERENCE before "
        "approving. Setup will not guess or block. App registrations run before "
        "billable resources; later provisioning failures may leave billable "
        "resources behind."
    )


def read_line(prompt: str) -> str | None:
    try:
        return input(prompt).strip()
    except EOFError:
        return None


def print_model_options(options, models, deployed: bool) -> None:
    for number, (name, version, sku, quota) in enumerate(options, 1):
        if number == 1 and deployed:
            status = "already deployed"
        elif number == 1 and not model_offered(models, name, version, sku):
            status = "not offered in this region"
        else:
            status = f"{'unknown' if quota is None else quota} available"
        print(f"  {number}. {name} {version} ({sku}), {status}")


def ask_capacity(name: str, quota: int, planned: int, risk: str) -> int | None:
    print(
        f"Only {quota} capacity is left for {name}; {planned} was planned. "
        f"Lower capacity works but can cause rate-limit errors during {risk}."
    )
    for _ in range(3):
        answer = read_line(f"Capacity [{quota}]: ")
        if answer is None:
            return None
        capacity = quota if answer == "" else int(answer) if answer.isdigit() else 0
        if 1 <= capacity <= quota:
            return capacity
        print(f"Type a number from 1 to {quota}.")
    return None


def choose_chat_model(plan: Namespace, models, usage, deployed: bool) -> bool:
    """Let the learner pick the chat model; Enter keeps the planned one."""
    planned = (plan.model, plan.model_version, plan.sku)
    options = [planned + (available_quota(usage, f"OpenAI.{plan.sku}.{plan.model}"),)]
    options += [item for item in chat_model_options(models, usage) if item[:3] != planned]
    print(
        "Chat model for the workshop agents. Quota is in thousands of tokens "
        "per minute in this region:"
    )
    print_model_options(options, models, deployed)
    print("  o. Another model: type its name, version, and SKU")
    discard_pending_input()
    for _ in range(3):
        answer = read_line("Model [1]: ")
        if answer is None:
            return False
        if answer.lower() in {"o", "other"}:
            name = read_line("Model name: ")
            version = read_line("Model version: ")
            sku = read_line(f"SKU [{plan.sku}]: ")
            if not name or not version or sku is None:
                print("A model name and version are required.")
                continue
            sku = next(
                (item for item in PICKER_SKUS if item.lower() == sku.lower()),
                sku or plan.sku,
            )
            choice = (name, version, sku, available_quota(usage, f"OpenAI.{sku}.{name}"))
            break
        if answer == "" or (answer.isdigit() and 1 <= int(answer) <= len(options)):
            choice = options[int(answer or "1") - 1]
            break
        print("Type a number from the list, o for another model, or press Enter.")
    else:
        return False

    name, version, sku, quota = choice
    if name != plan.model:
        plan.model_deployment = name
    plan.model, plan.model_version, plan.sku = name, version, sku
    if (deployed and choice[:3] == planned) or quota is None or not 0 < quota < plan.capacity:
        return True
    capacity = ask_capacity(name, quota, plan.capacity, "evaluations")
    if capacity is None:
        return False
    plan.capacity = capacity
    return True


def choose_embedding_model(plan: Namespace, models, usage, deployed: bool) -> bool:
    """Let the learner pick the embedding model; Enter keeps the planned one."""
    planned = (plan.embedding_model, plan.embedding_model_version, plan.embedding_sku)
    options = [
        planned
        + (available_quota(usage, f"OpenAI.{plan.embedding_sku}.{plan.embedding_model}"),)
    ]
    options += [
        item for item in embedding_model_options(models, usage) if item[:3] != planned
    ]
    print(
        "Embedding model for knowledge search and memory. Quota is in thousands "
        "of tokens per minute in this region:"
    )
    print_model_options(options, models, deployed)
    discard_pending_input()
    for _ in range(3):
        answer = read_line("Embedding model [1]: ")
        if answer is None:
            return False
        if answer == "" or (answer.isdigit() and 1 <= int(answer) <= len(options)):
            choice = options[int(answer or "1") - 1]
            break
        print("Type a number from the list, or press Enter.")
    else:
        return False

    name, version, sku, quota = choice
    if deployed and name != plan.embedding_model:
        print(
            f"Search indexes and memory stores already built with "
            f"{plan.embedding_model} keep using it; rebuild them to use {name}."
        )
    plan.embedding_model, plan.embedding_model_version, plan.embedding_sku = name, version, sku
    if (
        (deployed and choice[:3] == planned)
        or quota is None
        or not 0 < quota < plan.embedding_capacity
    ):
        return True
    capacity = ask_capacity(name, quota, plan.embedding_capacity, "indexing")
    if capacity is None:
        return False
    plan.embedding_capacity = capacity
    return True


def can_register_apps() -> bool | None:
    policy = az_rest("GET", f"{GRAPH}/policies/authorizationPolicy")
    if not isinstance(policy, dict):
        return None
    allowed = (policy.get("defaultUserRolePermissions") or {}).get("allowedToCreateApps")
    if not isinstance(allowed, bool):
        return None
    if allowed:
        return True
    roles = az_rest(
        "GET", f"{GRAPH}/me/transitiveMemberOf/microsoft.graph.directoryRole"
    )
    if not isinstance(roles, dict) or not isinstance(roles.get("value"), list):
        return None
    return any(
        role.get("roleTemplateId") in APP_REGISTRATION_ROLES for role in roles["value"]
    )


def has_app_role(resource_id: str, principal_id: str, role_id: str) -> bool | None:
    base = f"{GRAPH}/servicePrincipals/{resource_id}/appRoleAssignedTo"
    url = base
    seen = set()
    while url not in seen:
        seen.add(url)
        assignments = az_rest("GET", url)
        if not isinstance(assignments, dict) or not isinstance(assignments.get("value"), list):
            return None
        if any(
            isinstance(item, dict)
            and item.get("principalId") == principal_id
            and item.get("appRoleId") == role_id
            for item in assignments["value"]
        ):
            return True
        next_page = assignments.get("@odata.nextLink")
        if not next_page:
            return False
        if not isinstance(next_page, str) or not next_page.startswith(f"{base}?"):
            return None
        url = next_page
    return None


def has_service_principal_owner(resource_id: str, principal_id: str) -> bool | None:
    base = f"{GRAPH}/servicePrincipals/{resource_id}/owners"
    url = base
    seen = set()
    while url not in seen:
        seen.add(url)
        owners = az_rest("GET", url)
        if not isinstance(owners, dict) or not isinstance(owners.get("value"), list):
            return None
        if any(
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and item["id"].casefold() == principal_id.casefold()
            for item in owners["value"]
        ):
            return True
        next_page = owners.get("@odata.nextLink")
        if not next_page:
            return False
        if not isinstance(next_page, str) or not next_page.startswith(f"{base}?"):
            return None
        url = next_page
    return None


def assign_app_role(resource_id: str, principal_id: str, role_id: str) -> str:
    body = {"principalId": principal_id, "resourceId": resource_id, "appRoleId": role_id}
    denied = False

    def capture_error(detail: str) -> None:
        nonlocal denied
        denied = "Authorization_RequestDenied" in detail

    # A new app can take a minute to replicate across Entra.
    for _ in range(6):
        assigned = has_app_role(resource_id, principal_id, role_id)
        if assigned:
            return "assigned"
        if assigned is False:
            created = az_rest(
                "POST",
                f"{GRAPH}/servicePrincipals/{resource_id}/appRoleAssignedTo",
                body=body,
                allow_empty=True,
                on_error=capture_error,
            )
            if created is not None:
                return "assigned"
            if denied:
                verified = has_app_role(resource_id, principal_id, role_id)
                if verified is True:
                    return "assigned"
                return "denied" if verified is False else "unknown"
        time.sleep(10)
    return "unknown"


def grant_inventory_mcp_access() -> bool:
    """Give you and the project identity, which the Toolbox uses, Inventory.Read."""
    resource_id = setting("INVENTORY_MCP_SP_ID")
    role_id = setting("INVENTORY_MCP_READ_ROLE_ID")
    user_id = current_principal_id()
    project_id = setting("AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID")
    if not resource_id or not role_id or not user_id or not project_id:
        print("Inventory MCP access: not ready; setup settings are missing.")
        return False
    principals = (
        ("you", user_id, "user"),
        ("the project identity", project_id, "service principal"),
    )
    grant = (setting("WORKSHOP_GRANT_ROLES", "true") or "true").lower() != "false"
    ready = True
    for label, principal_id, principal_type in principals:
        assignment = has_app_role(resource_id, principal_id, role_id)
        if assignment is True:
            print(f"Inventory MCP access: ready (Inventory.Read assigned to {label})")
            continue
        if grant and assignment is False:
            assignment = assign_app_role(resource_id, principal_id, role_id)
            if assignment == "assigned":
                print(f"Inventory MCP access: ready (Inventory.Read assigned to {label})")
                continue

        ready = False
        body = json.dumps(
            {"principalId": principal_id, "resourceId": resource_id, "appRoleId": role_id}
        )
        command = (
            f"  az rest --method post --url {GRAPH}/servicePrincipals/{resource_id}"
            f"/appRoleAssignedTo --body '{body}'"
        )
        if principal_type == "user":
            owner = has_service_principal_owner(resource_id, principal_id)
            if owner is True and grant:
                print(
                    f"Inventory MCP access for {label}: not ready; your app ownership "
                    "was confirmed, but the assignment may not have replicated yet. "
                    "Wait, then rerun azd up."
                )
            elif owner is True:
                print(
                    f"Inventory MCP access for {label}: not ready; automatic role "
                    "grants are disabled. As the app's owner, you can run this command "
                    "to assign Inventory.Read to yourself, then rerun azd up:\n"
                    f"{command}"
                )
            elif owner is False:
                print(
                    f"Inventory MCP access for {label}: not ready; you aren't an owner "
                    "of the app. Ask a current app owner or a Cloud Application "
                    f"Administrator to run this command, then rerun azd up:\n{command}"
                )
            else:
                print(
                    f"Inventory MCP access for {label}: not ready; the assignment or "
                    "app ownership couldn't be verified. Retry setup; if it persists, "
                    "ask a Cloud Application Administrator to investigate."
                )
        elif not grant:
            print(
                f"Inventory MCP access for {label}: not ready; automatic role grants "
                "are disabled. Assigning an app role to a service principal grants an "
                "application permission. Ask a Cloud Application Administrator or "
                f"Application Administrator to run this command, then rerun azd up:\n{command}"
            )
        elif assignment == "denied":
            print(
                f"Inventory MCP access for {label}: not ready; your account can't "
                "grant application permissions. Ask a Cloud Application Administrator "
                f"or Application Administrator to run this command, then rerun azd up:\n{command}"
            )
        else:
            print(
                f"Inventory MCP access for {label}: not ready; the cause couldn't be "
                "verified. Retry setup; if it persists, ask a Cloud Application "
                "Administrator or Application Administrator to run this command:\n"
                f"{command}"
            )
    return ready


TOOLBOX_NAME = "shopping-assistant-toolbox"
FOUNDRY_RESOURCE = "https://ai.azure.com"
CONNECTION_API = "2025-09-01"
INVENTORY_AUTH_EXPECTATIONS_HELP = (
    "The expected tenant, app registration, or Entra authority could not be resolved. "
    "Ask the setup operator to check the selected tenant and Azure cloud, directory "
    "access, and app registration."
)


def normalized_id(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


def inventory_auth_url(subscription: str, group: str, app: str) -> str:
    return (
        f"{ARM}/subscriptions/{quote(subscription, safe='')}"
        f"/resourceGroups/{quote(group, safe='')}"
        f"/providers/Microsoft.App/containerApps/{quote(app, safe='')}"
        "/authConfigs/current?api-version=2024-03-01"
    )


def inventory_auth_expectations(audience: str) -> tuple[str, str] | None:
    try:
        uri = urlsplit(audience)
    except ValueError:
        return None
    tenant = normalized_id(uri.hostname)
    if uri.scheme != "api" or not tenant or not uri.path.startswith("/street-archive-inventory-"):
        return None
    app_id = normalized_id(az_json("ad", "sp", "show", "--id", audience, "--query", "appId"))
    if not app_id:
        return None
    authority = az_json("cloud", "show", "--query", "endpoints.activeDirectory")
    if not isinstance(authority, str) or not re.fullmatch(
        r"https://[A-Za-z0-9][A-Za-z0-9.-]*/?", authority
    ):
        return None
    return app_id, f"{authority.rstrip('/')}/{tenant}/v2.0"


def inventory_auth_clients(config: dict) -> list[str] | None:
    try:
        validation = config["properties"]["identityProviders"]["azureActiveDirectory"]["validation"]
        policy = validation.get("defaultAuthorizationPolicy")
        if policy is None:
            policy = {}
        clients = policy.get("allowedApplications")
        if clients is None:
            clients = []
        if not isinstance(clients, list):
            return None
        normalized = []
        for client in clients:
            client_id = normalized_id(client)
            if client_id is None:
                return None
            normalized.append(client_id)
        return list(dict.fromkeys(normalized))
    except (AttributeError, KeyError, TypeError):
        return None


def inventory_auth_is_safe(config: dict, audience: str, expected: tuple[str, str]) -> bool:
    app_id, issuer = expected
    try:
        properties = config["properties"]
        global_validation = properties["globalValidation"]
        providers = properties["identityProviders"]
        aad = providers["azureActiveDirectory"]
        registration = aad["registration"]
        audiences = aad["validation"]["allowedAudiences"]
        excluded_paths = global_validation["excludedPaths"]
        return (
            properties["platform"]["enabled"] is True
            and global_validation["unauthenticatedClientAction"] == "Return401"
            and isinstance(excluded_paths, list)
            and set(excluded_paths) == {"/health", "/images/*"}
            and aad["enabled"] is True
            and not any(
                name != "azureActiveDirectory"
                and isinstance(provider, dict)
                and provider.get("enabled") is True
                for name, provider in providers.items()
            )
            and normalized_id(registration["clientId"]) == app_id
            and registration["openIdIssuer"].rstrip("/") == issuer
            and isinstance(audiences, list)
            and set(audiences) == {app_id, audience}
            and inventory_auth_clients(config) is not None
        )
    except (AttributeError, KeyError, TypeError):
        return False


def existing_inventory_auth(url: str) -> tuple[str, dict | None]:
    token = az_json("account", "get-access-token", "--resource", ARM)
    if not isinstance(token, dict) or not token.get("accessToken"):
        return "unavailable", None
    request = Request(url, headers={"Authorization": f"Bearer {token['accessToken']}"})
    try:
        with urlopen(request, timeout=30) as response:
            config = json.load(response)
        return ("found", config) if isinstance(config, dict) else ("unavailable", None)
    except HTTPError as error:
        code = error.code
        error.close()
        return ("missing", None) if code == 404 else ("unavailable", None)
    except (OSError, ValueError, HTTPException):
        return "unavailable", None


def check_existing_inventory_auth(subscription: str, group: str, suffix: str) -> bool:
    url = inventory_auth_url(subscription, group, f"mcp-inventory-{suffix}")
    state, config = existing_inventory_auth(url)
    if state == "missing":
        return True
    if state != "found" or config is None:
        print(
            "Could not read the existing inventory MCP authentication configuration; "
            "ask the Container App operator to check access. No Azure resources were changed."
        )
        return False
    tenant = normalized_id(
        az_json("account", "show", "--subscription", subscription, "--query", "tenantId")
    )
    audience = f"api://{tenant}/street-archive-inventory-{suffix}" if tenant else ""
    expected = inventory_auth_expectations(audience) if tenant else None
    if expected is None:
        print(
            "Could not verify existing inventory MCP authentication. "
            f"{INVENTORY_AUTH_EXPECTATIONS_HELP} No Azure resources were changed."
        )
        return False
    if not inventory_auth_is_safe(config, audience, expected):
        print(
            "Existing inventory MCP authentication does not match the setup's Entra "
            "security settings. Ask the Container App operator to restore them before "
            "retrying. No Azure resources were changed."
        )
        return False
    return True


def allow_inventory_mcp_clients(client_ids: list[str]) -> bool:
    subscription = setting("AZURE_SUBSCRIPTION_ID")
    group = setting("AZURE_RESOURCE_GROUP")
    app = setting("SERVICE_INVENTORYMCP_RESOURCE_NAME")
    audience = setting("INVENTORY_MCP_AUDIENCE")
    clients = []
    for client_id in client_ids:
        normalized = normalized_id(client_id)
        if normalized is None:
            print("Inventory MCP client authorization: not ready; a client ID is invalid.")
            return False
        clients.append(normalized)
    if not subscription or not group or not app or not audience:
        print("Inventory MCP client authorization: not ready; a setting or client ID is missing or invalid.")
        return False
    expected = inventory_auth_expectations(audience)
    if expected is None:
        print(
            "Inventory MCP client authorization: not ready; authentication could not be verified. "
            f"{INVENTORY_AUTH_EXPECTATIONS_HELP}"
        )
        return False
    url = inventory_auth_url(subscription, group, app)
    current = az_rest("GET", url)
    if not isinstance(current, dict):
        print(
            "Inventory MCP client authorization: not ready; the Container App "
            "authentication could not be read. Ask the Container App operator to check access."
        )
        return False
    if not inventory_auth_is_safe(current, audience, expected):
        print(
            "Inventory MCP client authorization: not ready; the existing authentication "
            "does not match the setup's Entra security settings. Ask the Container App "
            "operator to restore them before retrying."
        )
        return False
    existing = inventory_auth_clients(current)
    if existing is None:
        print("Inventory MCP client authorization: not ready; the client list is invalid.")
        return False
    required = list(dict.fromkeys([AZURE_CLI_CLIENT_ID, *clients]))
    if all(client in existing for client in required):
        print("Inventory MCP client authorization: ready")
        return True

    latest = az_rest("GET", url)
    if not isinstance(latest, dict) or latest.get("properties") != current.get("properties"):
        print(
            "Inventory MCP client authorization: not ready; the authentication configuration "
            "changed or could not be reread. Retry updates one at a time."
        )
        return False
    properties = copy.deepcopy(latest["properties"])
    validation = properties["identityProviders"]["azureActiveDirectory"]["validation"]
    policy = validation.get("defaultAuthorizationPolicy") or {}
    policy["allowedApplications"] = list(dict.fromkeys([*existing, *required]))
    validation["defaultAuthorizationPolicy"] = policy
    if az_rest("PUT", url, body={"properties": properties}, allow_empty=True) is None:
        print(
            "Inventory MCP client authorization: not ready; the Container App authentication "
            "could not be updated. Ask an operator with access to the Container App."
        )
        return False
    verified = az_rest("GET", url)
    verified_clients = inventory_auth_clients(verified) if isinstance(verified, dict) else None
    if (
        not isinstance(verified, dict)
        or not inventory_auth_is_safe(verified, audience, expected)
        or verified_clients is None
        or not set(existing + required).issubset(verified_clients)
    ):
        print(
            "Inventory MCP client authorization: not ready; the update could not be verified. "
            "Ask the Container App operator to check the client list and retry updates one at a time."
        )
        return False
    print("Inventory MCP client authorization: ready")
    return True


def allow_inventory_project_client() -> bool:
    principal = normalized_id(setting("AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID"))
    if not principal:
        print("Inventory MCP client authorization: not ready; the project identity is missing.")
        return False
    identity = az_rest("GET", f"{GRAPH}/servicePrincipals/{principal}?$select=appId")
    client = normalized_id(identity.get("appId")) if isinstance(identity, dict) else None
    if not client:
        print(
            "Inventory MCP client authorization: not ready; the project identity's client ID "
            "could not be read. Ask the setup operator for help."
        )
        return False
    return allow_inventory_mcp_clients([client])


def ensure_inventory_api_connection() -> bool:
    """Store the inventory API key in a project connection without printing it."""
    subscription = os.environ.get("AZURE_SUBSCRIPTION_ID") or setting("AZURE_SUBSCRIPTION_ID")
    project_id = setting("AZURE_AI_PROJECT_ID")
    group = setting("AZURE_RESOURCE_GROUP")
    app = setting("SERVICE_INVENTORYAPI_RESOURCE_NAME")
    api_url = setting("INVENTORY_API_URL")
    if not all((subscription, project_id, group, app, api_url)):
        return False
    secrets = az_rest(
        "POST",
        f"{ARM}/subscriptions/{subscription}/resourceGroups/{group}"
        f"/providers/Microsoft.App/containerApps/{app}/listSecrets?api-version=2024-03-01",
    )
    key = next(
        (
            item.get("value")
            for item in (secrets or {}).get("value", [])
            if isinstance(item, dict) and item.get("name") == "api-key"
        ),
        None,
    )
    if not key:
        return False
    metadata = {"WorkshopSetupOwner": setting("WORKSHOP_OWNER_TOKEN", "") or ""}
    body = {
        "properties": {
            "category": "CustomKeys",
            "authType": "CustomKeys",
            "target": api_url,
            "isSharedToAll": True,
            # The header name matches the API key scheme in inventory-api/openapi.json.
            "credentials": {"keys": {"X-API-Key": key}},
            "metadata": metadata,
        }
    }
    return az_rest(
        "PUT",
        f"{ARM}{project_id}/connections/inventory-api?api-version={CONNECTION_API}",
        body=body,
    ) is not None


def shopping_toolbox_tools(search_endpoint: str, mcp_url: str, api_url: str) -> list[dict]:
    spec = json.loads((ROOT / "inventory-api" / "openapi.json").read_text(encoding="utf-8"))
    spec["servers"] = [{"url": api_url.rstrip("/")}]
    spec["paths"].pop("/openapi.json", None)
    return [
        {
            "type": "mcp",
            "server_label": "refund_policies",
            "server_url": (
                f"{search_endpoint.rstrip('/')}/knowledgebases/refund-policies/mcp"
                "?api-version=2026-11-01-preview"
            ),
            "project_connection_id": "refund-policies-kb",
            "allowed_tools": ["knowledge_base_retrieve"],
            "require_approval": "never",
        },
        {
            "type": "mcp",
            "server_label": "inventory",
            "server_url": f"{mcp_url.rstrip('/')}/mcp",
            "project_connection_id": "inventory-mcp",
            "require_approval": "never",
        },
        {
            "type": "openapi",
            "openapi": {
                "name": "inventory_api",
                "description": "Read-only product and stock lookups.",
                "spec": spec,
                "auth": {
                    "type": "project_connection",
                    "security_scheme": {"project_connection_id": "inventory-api"},
                },
            },
        },
    ]


class McpProbeError(ValueError):
    def __init__(self, step: str, detail: str, *, status: int | None = None):
        super().__init__(f"{step}: {detail}")
        self.status = status


def mcp_call(
    url: str, token: str, method: str, session: str | None, request_id: int | None,
    params: dict | None = None,
):
    message = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        message["id"] = request_id
        message["params"] = (
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "workshop-setup", "version": "1.0"},
            }
            if method == "initialize"
            else params or {}
        )
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    request = Request(url, data=json.dumps(message).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=60) as response:
            session = response.headers.get("Mcp-Session-Id") or session
            text = response.read().decode("utf-8")
    except HTTPError as error:
        detail = f"HTTP {error.code}"
        with error:
            if error.code == 403 and error.fp is not None:
                try:
                    body = json.loads(error.read(1024))
                except (ValueError, OSError, HTTPException):
                    body = None
                if body == {"error": "forbidden", "required_role": "Inventory.Read"}:
                    detail += " (Inventory MCP did not receive the Inventory.Read role)"
        raise McpProbeError(method, detail, status=error.code) from None
    except (TimeoutError, URLError) as error:
        timed_out = isinstance(error, TimeoutError) or isinstance(
            getattr(error, "reason", None), TimeoutError
        )
        raise McpProbeError(
            method, "request timed out" if timed_out else "connection failed"
        ) from None
    except (OSError, HTTPException):
        raise McpProbeError(method, "HTTP transport failed") from None
    except UnicodeDecodeError:
        raise McpProbeError(method, "response is not valid UTF-8") from None
    if request_id is None:
        return None, session
    # Streamable HTTP can answer with plain JSON or a single server-sent event.
    payloads = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
    try:
        document = json.loads(payloads[-1] if payloads else text)
    except json.JSONDecodeError:
        raise McpProbeError(method, "response is not valid JSON") from None
    if not isinstance(document, dict):
        raise McpProbeError(method, "invalid MCP response")
    if document.get("error"):
        error = document["error"]
        code = error.get("code") if isinstance(error, dict) else None
        detail = "MCP server returned a JSON-RPC error"
        if type(code) is int and -32768 <= code <= -32000:
            detail += f" (code {code})"
        raise McpProbeError(method, detail)
    return document.get("result"), session


def inspect_mcp_tools(url: str, token: str, required: set[str], call_tool: str) -> list[str]:
    _, session = mcp_call(url, token, "initialize", None, 1)
    mcp_call(url, token, "notifications/initialized", session, None)
    result, _ = mcp_call(url, token, "tools/list", session, 2)
    if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
        raise McpProbeError("tools/list", "invalid tool discovery response")
    names = sorted(
        tool["name"] for tool in result["tools"]
        if isinstance(tool, dict) and isinstance(tool.get("name"), str)
    )
    if not required.issubset(names):
        raise McpProbeError("tools/list", "required MCP tools were not discovered")
    response, _ = mcp_call(
        url, token, "tools/call", session, 3,
        {"name": call_tool, "arguments": {}},
    )
    if (
        not isinstance(response, dict)
        or response.get("isError") is True
        or not (response.get("content") or response.get("structuredContent"))
    ):
        raise McpProbeError("tools/call", "the inventory MCP tool call failed")
    return names


def verify_inventory_mcp_call(environment: str | None = None) -> bool | None:
    """Return None when Azure CLI's cached token predates the Inventory.Read grant."""
    environment = environment or os.environ.get("AZURE_ENV_NAME", "")
    audience = get_setting("INVENTORY_MCP_AUDIENCE", environment)
    endpoint = get_setting("INVENTORY_MCP_URL", environment)
    if not audience or not endpoint:
        print("Inventory MCP authenticated call: not ready; setup settings are missing.")
        return False
    token = az_json("account", "get-access-token", "--resource", audience)
    if not isinstance(token, dict) or not token.get("accessToken"):
        print("Inventory MCP authenticated call: not ready; run az login and retry.")
        return False
    claims = azure_cli_token_claims(token)
    if isinstance(claims, dict) and "Inventory.Read" not in (claims.get("roles") or []):
        # Azure CLI reuses a cached access token until it expires, so retrying can't help.
        expires = token.get("expires_on")
        when = (
            datetime.fromtimestamp(int(expires), timezone.utc).strftime("%H:%M UTC")
            if str(expires).isdigit() else "it expires"
        )
        print(
            "Inventory MCP authenticated call: deferred. Azure CLI cached your "
            "inventory token before Inventory.Read was assigned and reuses it until "
            f"{when}. After that, run: python setup-foundry/hooks.py "
            f"verify-inventory-mcp {environment}"
        )
        return None
    for attempt in range(6):
        try:
            inspect_mcp_tools(
                f"{endpoint.rstrip('/')}/mcp", token["accessToken"],
                {"search_products", "get_product", "get_stock", "list_locations"},
                "list_locations",
            )
            break
        except McpProbeError as error:
            if error.status == 403 and attempt < 5:
                if attempt == 0:
                    print("Inventory MCP client authorization may be propagating; retrying.")
                time.sleep(5)
                continue
            print(
                f"Inventory MCP authenticated call: not ready ({error}). "
                "Check the role and client authorization."
            )
            return False
    print("Inventory MCP authenticated call: ready (discovery and list_locations)")
    return True


def list_toolbox_tools(endpoint: str, version: str) -> list[str] | str:
    token = az_json("account", "get-access-token", "--resource", FOUNDRY_RESOURCE)
    if not isinstance(token, dict) or not token.get("accessToken"):
        return "could not get a Foundry access token"
    url = f"{endpoint}/toolboxes/{TOOLBOX_NAME}/versions/{version}/mcp?api-version=v1"
    try:
        return inspect_mcp_tools(
            url, token["accessToken"], {"inventory___list_locations"},
            "inventory___list_locations",
        )
    except McpProbeError as error:
        return str(error)


def ensure_shopping_toolbox() -> bool:
    """Publish the platform-owned Toolbox for Lab 03.4 and check what it exposes."""
    endpoint = (setting("FOUNDRY_PROJECT_ENDPOINT") or "").rstrip("/")
    search_endpoint = setting("AZURE_AI_SEARCH_ENDPOINT")
    mcp_url = setting("INVENTORY_MCP_URL")
    api_url = setting("INVENTORY_API_URL")
    environment = os.environ.get("AZURE_ENV_NAME", "")
    if not all((endpoint, search_endpoint, mcp_url, api_url, environment)):
        print("Shopping Toolbox: not ready; setup settings are missing.")
        return False
    if not ensure_inventory_api_connection():
        print(
            "Shopping Toolbox: not ready; the inventory API connection could not "
            "be saved. Check your access to the Container App and project, then rerun azd up."
        )
        return False
    tools = shopping_toolbox_tools(search_endpoint, mcp_url, api_url)
    digest = hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest()
    base = f"{endpoint}/toolboxes/{TOOLBOX_NAME}"
    current = az_rest("GET", f"{base}?api-version=v1", resource=FOUNDRY_RESOURCE)
    version = (current or {}).get("default_version")
    existing = (
        az_rest("GET", f"{base}/versions/{version}?api-version=v1", resource=FOUNDRY_RESOURCE)
        if version else None
    )
    if (existing or {}).get("metadata", {}).get("workshop_definition") != digest:
        created = az_rest(
            "POST",
            f"{base}/versions?api-version=v1",
            resource=FOUNDRY_RESOURCE,
            body={
                "description": (
                    "Shopping assistant tools published by the platform team: refund "
                    "policies, inventory MCP server, and inventory web API."
                ),
                "tools": tools,
                "metadata": {"workshop_definition": digest, "owner": "platform-team"},
            },
        )
        previous, version = version, (created or {}).get("version")
        if not version:
            print("Shopping Toolbox: not ready; the Toolbox version could not be created.")
            return False
        # The first version becomes the default; later versions are promoted explicitly.
        if previous and az_rest(
            "PATCH",
            f"{base}?api-version=v1",
            resource=FOUNDRY_RESOURCE,
            body={"default_version": version},
        ) is None:
            print("Shopping Toolbox: not ready; the new version could not be made the default.")
            return False
        print(f"Shopping Toolbox: published version {version}")
    else:
        print(f"Shopping Toolbox: version {version} is current")
    if not set_settings(
        {
            "SHOPPING_TOOLBOX_NAME": TOOLBOX_NAME,
            "SHOPPING_TOOLBOX_ENDPOINT": f"{base}/mcp?api-version=v1",
        },
        environment,
    ):
        print("Shopping Toolbox: not ready; its settings could not be saved.")
        return False
    names = list_toolbox_tools(endpoint, version)
    if isinstance(names, str):
        print(f"Shopping Toolbox inventory call: not ready; version {version}: {names}")
        return False
    print(f"Shopping Toolbox tools ({len(names)}): {', '.join(names) or 'none'}")
    print("Shopping Toolbox inventory call: ready")
    return True


def ask_for_location() -> str | None:
    print(
        "Azure region for the workshop resources. Supported regions:\n  "
        + ", ".join(sorted(HOSTED_AGENT_REGIONS))
    )
    for _ in range(3):
        answer = read_answer("Region (for example swedencentral): ")
        if answer is None:
            break
        if answer in HOSTED_AGENT_REGIONS:
            return answer
        print(f"{answer} isn't in the supported list.")
    print(
        "No supported region was chosen; no Azure resources were changed. "
        "Choose one, then run azd up again:\n"
        "  azd env set AZURE_LOCATION <region>"
    )
    return None


def preprovision() -> int:
    environment = os.environ.get("AZURE_ENV_NAME", "").strip()
    if not environment:
        print("AZURE_ENV_NAME is missing; create or select an azd environment first.")
        return 1
    mode = setting("WORKSHOP_SETUP_MODE")
    if mode == "advanced" or (
        ROOT / ".azure" / environment / "foundation.json"
    ).exists():
        print("Advanced setup owns this provision run; quick-path checks are skipped.")
        return 0
    deploy_inventory = (setting("WORKSHOP_DEPLOY_INVENTORY_APPS", "true") or "").lower()
    if deploy_inventory not in {"true", "false"}:
        print("WORKSHOP_DEPLOY_INVENTORY_APPS must be true or false.")
        return 1
    deploy_webchat_auth = (setting("WORKSHOP_DEPLOY_WEBCHAT_AUTH", "true") or "").lower()
    if deploy_webchat_auth not in {"true", "false"}:
        print("WORKSHOP_DEPLOY_WEBCHAT_AUTH must be true or false.")
        return 1
    webchat_origin = (
        setting("WORKSHOP_WEBCHAT_ORIGIN", DEFAULT_WEBCHAT_ORIGIN) or ""
    ).strip().rstrip("/")
    if webchat_origin not in WEBCHAT_ORIGINS:
        print(
            "WORKSHOP_WEBCHAT_ORIGIN must be http://localhost:5173 or "
            "https://localhost:5173."
        )
        return 1
    service_reference = setting("WORKSHOP_SERVICE_MANAGEMENT_REFERENCE", "__none__")
    if service_reference != "__none__" and not SERVICE_REFERENCE.fullmatch(service_reference):
        print(
            "WORKSHOP_SERVICE_MANAGEMENT_REFERENCE must be one ID, such as a Service "
            "Tree ID, with only letters, digits, periods, underscores, colons, "
            "slashes, or hyphens. No Azure resources were changed."
        )
        return 1

    subscription = current_subscription()
    location = os.environ.get("AZURE_LOCATION") or setting("AZURE_LOCATION")
    if not subscription:
        print(SUBSCRIPTION_NOT_RESOLVED)
        return 1
    identity = learner_identity()
    if not identity.principal_id:
        print(identity.message)
        return 1
    principal_id = identity.principal_id
    if signed_in_accounts_differ():
        print(ACCOUNT_MISMATCH)
        return 1
    if not location:
        # azd runs this hook before it prompts for a region, so a new
        # environment has none yet. Ask here and save it for this run.
        location = ask_for_location()
        if not location:
            return 1
        if not set_settings(
            {"AZURE_LOCATION": location, "AZURE_SUBSCRIPTION_ID": subscription},
            environment,
        ):
            return 1
    if location.lower() not in HOSTED_AGENT_REGIONS:
        print(
            f"{location} is not a supported hosted-agent region; "
            "no Azure resources were changed."
        )
        return 1
    if deploy_inventory == "true" or deploy_webchat_auth == "true":
        region_checks = []
        if deploy_inventory == "true":
            region_checks = [
                ("Microsoft.App", "managedEnvironments", "Container Apps"),
                ("Microsoft.ContainerRegistry", "registries", "Container Registry"),
            ]
        for namespace, resource_type, label in region_checks:
            regions = az_json(
                "provider", "show", "--namespace", namespace,
                "--subscription", subscription,
                "--query", f"resourceTypes[?resourceType=='{resource_type}'].locations | [0]",
            )
            if not isinstance(regions, list):
                print(f"Could not check {label} region availability; no Azure resources were changed.")
                return 1
            if re.sub(r"[^a-z0-9]", "", location.lower()) not in {
                re.sub(r"[^a-z0-9]", "", region.lower())
                for region in regions if isinstance(region, str)
            }:
                print(
                    f"{label} is not available in {location}. Choose another "
                    "supported region; no Azure resources were changed."
                )
                return 1
        if can_register_apps() is False:
            print(
                "This setup needs a Microsoft Entra app registration, and this tenant "
                "does not let you create one. Ask an administrator for the required "
                "application-registration permission. No Azure resources were changed."
            )
            return 1
    print(
        "Checking the region, model quota, and resource names. "
        "This can take a minute..."
    )

    explicit_name_settings = {
        name: setting(name)
        for name in (
            "WORKSHOP_RESOURCE_GROUP",
            "WORKSHOP_ACCOUNT",
            "WORKSHOP_PROJECT",
            "WORKSHOP_SEARCH_SERVICE",
            "WORKSHOP_LOG_ANALYTICS_WORKSPACE",
            "WORKSHOP_APPLICATION_INSIGHTS",
            "WORKSHOP_OWNER_TOKEN",
            "WORKSHOP_DEPLOYMENT_ID",
            "WORKSHOP_SEARCH_LOCATION",
        )
    }
    configured_name_id = setting("WORKSHOP_NAME_ID")
    if configured_name_id and not valid_name_id(configured_name_id):
        print(
            "WORKSHOP_NAME_ID must be five lowercase characters from the naming alphabet."
        )
        return 1
    if configured_name_id:
        name_id = configured_name_id
    elif setting("AZURE_RESOURCE_GROUP") or all(
        explicit_name_settings[name]
        for name in (
            "WORKSHOP_RESOURCE_GROUP",
            "WORKSHOP_ACCOUNT",
            "WORKSHOP_PROJECT",
        )
    ):
        name_id = None
    else:
        name_id = quick_name_id(subscription, environment, principal_id)
    name_label = quick_name_label(environment) if name_id else None
    values = {
        "WORKSHOP_RESOURCE_GROUP": setting(
            "WORKSHOP_RESOURCE_GROUP",
            quick_resource_group(environment, principal_id, name_id),
        ),
        "WORKSHOP_ACCOUNT": setting(
            "WORKSHOP_ACCOUNT",
            quick_account_name(subscription, environment, principal_id, name_id),
        ),
        "WORKSHOP_PROJECT": setting(
            "WORKSHOP_PROJECT", quick_project_name(environment, name_id)
        ),
        **DEFAULTS,
    }
    if name_id is not None:
        values["WORKSHOP_NAME_ID"] = name_id
        values["WORKSHOP_NAME_LABEL"] = name_label or quick_name_label(environment)
    search_service_name = setting(
        "WORKSHOP_SEARCH_SERVICE",
        quick_search_name(values["WORKSHOP_ACCOUNT"], environment, name_id),
    )
    workspace_name, app_insights_name = quick_monitoring_names(
        values["WORKSHOP_ACCOUNT"], environment, name_id
    )
    workspace_name = setting("WORKSHOP_LOG_ANALYTICS_WORKSPACE", workspace_name)
    app_insights_name = setting("WORKSHOP_APPLICATION_INSIGHTS", app_insights_name)
    values.update(
        {
            "WORKSHOP_SEARCH_SERVICE": search_service_name,
            "WORKSHOP_LOG_ANALYTICS_WORKSPACE": workspace_name,
            "WORKSHOP_APPLICATION_INSIGHTS": app_insights_name,
        }
    )
    search_location = setting("WORKSHOP_SEARCH_LOCATION", location)
    if not search_location:
        print("Azure AI Search region is missing.")
        return 1
    values.update(
        {
            "WORKSHOP_SEARCH_LOCATION": search_location,
            "WORKSHOP_OWNER_TOKEN": setting(
                "WORKSHOP_OWNER_TOKEN",
                quick_owner_token(subscription, environment, principal_id),
            ),
            "WORKSHOP_DEPLOYMENT_ID": setting(
                "WORKSHOP_DEPLOYMENT_ID",
                quick_owner_token(subscription, environment, principal_id),
            ),
            "WORKSHOP_REUSE_RESOURCE_GROUP": setting(
                "WORKSHOP_REUSE_RESOURCE_GROUP", "false"
            ),
            "WORKSHOP_REUSE_FOUNDRY_PROJECT": setting(
                "WORKSHOP_REUSE_FOUNDRY_PROJECT", "false"
            ),
            "WORKSHOP_SETUP_MODE": "quick",
            "WORKSHOP_DEPLOY_INVENTORY_APPS": deploy_inventory,
            "WORKSHOP_DEPLOY_WEBCHAT_AUTH": deploy_webchat_auth,
            "WORKSHOP_WEBCHAT_ORIGIN": webchat_origin,
        }
    )
    owner_token = values["WORKSHOP_OWNER_TOKEN"]
    # Parameters that the advanced setup can override are read from azd settings too.
    for name in (
        "WORKSHOP_MODEL_NAME",
        "WORKSHOP_MODEL",
        "WORKSHOP_MODEL_VERSION",
        "WORKSHOP_MODEL_SKU",
        "WORKSHOP_MODEL_CAPACITY",
        "WORKSHOP_EMBEDDING_MODEL",
        "WORKSHOP_EMBEDDING_MODEL_VERSION",
        "WORKSHOP_EMBEDDING_SKU",
        "WORKSHOP_EMBEDDING_CAPACITY",
        "WORKSHOP_GRANT_ROLES",
    ):
        values[name] = setting(name, values[name]) or values[name]
    plan = Namespace(
        subscription=subscription,
        location=location,
        resource_group=values["WORKSHOP_RESOURCE_GROUP"],
        account=values["WORKSHOP_ACCOUNT"],
        project=values["WORKSHOP_PROJECT"],
        model=values["WORKSHOP_MODEL_NAME"],
        model_deployment=values["WORKSHOP_MODEL"],
        model_version=values["WORKSHOP_MODEL_VERSION"],
        sku=values["WORKSHOP_MODEL_SKU"],
        capacity=int(values["WORKSHOP_MODEL_CAPACITY"]),
        search_location=search_location,
        embedding_model=values["WORKSHOP_EMBEDDING_MODEL"],
        embedding_model_version=values["WORKSHOP_EMBEDDING_MODEL_VERSION"],
        embedding_sku=values["WORKSHOP_EMBEDDING_SKU"],
        embedding_capacity=int(values["WORKSHOP_EMBEDDING_CAPACITY"]),
        reuse_chat_deployment=False,
        search_service_name=search_service_name,
        workspace_name=workspace_name,
        app_insights_name=app_insights_name,
    )
    if deploy_inventory == "true":
        source = f"{subscription.lower()}|{plan.resource_group.lower()}"
        plan.inventory_suffix = hashlib.sha256(source.encode()).hexdigest()[:13]
        values["WORKSHOP_INVENTORY_SUFFIX"] = plan.inventory_suffix
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", environment):
        print("The azd environment name contains unsupported characters.")
        return 1
    group_exists = az_json(
        "group", "exists", "--name", plan.resource_group, "--subscription", subscription
    )
    preexisting: set[str] = set()
    if group_exists is True:
        group = az_json(
            "group",
            "show",
            "--name",
            plan.resource_group,
            "--subscription",
            subscription,
            "--query",
            "{tags:tags, location:location}",
        )
        group_tags = group.get("tags") if isinstance(group, dict) else None
        if not isinstance(group_tags, dict) or (
            group_tags.get("workshop-setup-owner") != owner_token
        ):
            print(
                "The resource group exists but is not owned by this quick setup. "
                "Choose a new environment name; no Azure resources were changed."
            )
            return 1
        group_location = str(group.get("location") or "").lower()
        if group_location and group_location != location.lower():
            print(
                f"This environment's resource group {plan.resource_group} already "
                f"exists in {group_location}, not {location}. Use the same region "
                f"(azd env set AZURE_LOCATION {group_location}), or delete it with "
                "azd down --purge first. No Azure resources were changed."
            )
            return 1
        preexisting = quick_preexisting_resources(plan, owner_token)
        if preexisting is None:
            return 1
    elif group_exists is not False:
        print(
            "Could not verify the resource group state; no Azure resources were changed."
        )
        return 1
    if deploy_inventory == "true":
        group_id = f"/subscriptions/{subscription}/resourceGroups/{plan.resource_group}"
        mcp_id = (
            f"{group_id}/providers/Microsoft.App/containerApps/"
            f"mcp-inventory-{plan.inventory_suffix}"
        ).lower()
        if mcp_id in preexisting and not check_existing_inventory_auth(
            subscription, plan.resource_group, plan.inventory_suffix
        ):
            return 1
        resource_name = f"cr{plan.inventory_suffix}"
        resource_id = (
            f"{group_id}/providers/Microsoft.ContainerRegistry/registries/{resource_name}"
        ).lower()
        if resource_id not in preexisting:
            availability = az_json(
                "acr", "check-name", "--name", resource_name, "--subscription", subscription
            )
            if not isinstance(availability, dict) or not isinstance(
                availability.get("nameAvailable"), bool
            ):
                print("Could not check the Container Registry name; no Azure resources were changed.")
                return 1
            if not availability["nameAvailable"]:
                print(
                    "The Container Registry name is unavailable. Choose a different environment "
                    "name; no Azure resources were changed."
                )
                return 1
    if not validate_search_region(plan.search_location):
        return 1
    account_id = (
        f"/subscriptions/{subscription}/resourceGroups/{plan.resource_group}"
        f"/providers/Microsoft.CognitiveServices/accounts/{plan.account}"
    ).lower()
    if sys.stdin.isatty() and os.environ.get("WORKSHOP_APPROVE_PROVISION") is None:
        models = az_json(
            "cognitiveservices", "model", "list",
            "--location", location, "--subscription", subscription,
        )
        usage = az_json(
            "cognitiveservices", "usage", "list",
            "--location", location, "--subscription", subscription,
        )
        if not isinstance(models, list) or not isinstance(usage, list):
            print("Cannot list models and quota for this region; no Azure resources were changed.")
            return 1
        deployed = f"{account_id}/deployments/{plan.model_deployment.lower()}" in preexisting
        if not choose_chat_model(plan, models, usage, deployed):
            print("No chat model was chosen; no Azure resources were changed.")
            return 1
        deployed = (
            f"{account_id}/deployments/{plan.embedding_model.lower()}" in preexisting
        )
        if not choose_embedding_model(plan, models, usage, deployed):
            print("No embedding model was chosen; no Azure resources were changed.")
            return 1
    if not validate_model_and_search(
        plan, preexisting=preexisting, check_search_region=False
    ):
        return 1
    values.update(
        {
            "WORKSHOP_MODEL_NAME": plan.model,
            "WORKSHOP_MODEL": plan.model_deployment,
            "WORKSHOP_MODEL_VERSION": plan.model_version,
            "WORKSHOP_MODEL_SKU": plan.sku,
            "WORKSHOP_MODEL_CAPACITY": str(plan.capacity),
            "WORKSHOP_EMBEDDING_MODEL": plan.embedding_model,
            "WORKSHOP_EMBEDDING_MODEL_VERSION": plan.embedding_model_version,
            "WORKSHOP_EMBEDDING_SKU": plan.embedding_sku,
            "WORKSHOP_EMBEDDING_CAPACITY": str(plan.embedding_capacity),
        }
    )
    if account_id not in preexisting:
        account_availability = az_rest(
            "post",
            f"https://management.azure.com/subscriptions/{subscription}"
            "/providers/Microsoft.CognitiveServices/checkDomainAvailability"
            "?api-version=2017-04-18",
            body={
                "subdomainName": plan.account,
                "type": "Microsoft.CognitiveServices/accounts",
            },
        )
        if not isinstance(account_availability, dict):
            print(
                "The Foundry account name could not be checked; "
                "no resources were changed."
            )
            return 1
        if account_availability.get("isSubdomainAvailable") is not True:
            print(
                "The Foundry account name is unavailable. Choose a different "
                "environment name before provisioning; no Azure resources were changed."
            )
            return 1

    show_app_registration_metadata_notice(
        deploy_inventory, deploy_webchat_auth, service_reference
    )
    print("Proposed resources:")
    name = subscription_name(subscription)
    label = f"{name} ({subscription})" if name else subscription
    print(f"  Subscription: {label}")
    print(f"  Resource group: {plan.resource_group} ({location})")
    print(f"  Foundry account/project: {plan.account}/{plan.project}")
    print(
        f"  Chat model: {plan.model} {plan.model_version} "
        f"({plan.sku}, capacity {plan.capacity})"
    )
    print(
        f"  Embedding model: {plan.embedding_model} {plan.embedding_model_version} "
        f"({plan.embedding_sku}, capacity {plan.embedding_capacity})"
    )
    print(f"  Azure AI Search Basic in {search_location}: {search_service_name}")
    print(
        f"  Monitoring: {app_insights_name} and {workspace_name} "
        "(Application Insights and Log Analytics, 30-day retention)"
    )
    print(
        "  Audit logs: a Foundry account and Search service that setup creates send "
        "resource logs to the workspace. Search logs include query text."
    )
    print(
        "  Foundry Memory: shopping-assistant-memory "
        "(user profiles and chat summaries, 30-day default retention)"
    )
    if deploy_inventory == "true":
        print(
            "  Inventory: Container Apps environment, REST API, MCP server, "
            "Container Registry Basic, and managed identity"
        )
        print(
            "  A new inventory environment sends its logs to the Log Analytics "
            "workspace through an Azure Monitor diagnostic setting, without the "
            "workspace key. An existing environment keeps its current log routing."
        )
        print(
            "  API inventory, holds, and retry history reset on restart. "
            "Retries pause the existing revision; do not run concurrent deployments."
        )
        print(
            "  MCP access permits the Azure CLI and project identity's client IDs; "
            "existing authorized clients are retained. Run client updates one at a time."
        )
        print(
            "  Azure can briefly run extra API replicas during maintenance; "
            "they have independent inventories."
        )
        print(
            "  Inventory MCP Entra app registration with an Inventory.Read app role; "
            "the MCP endpoint requires a Microsoft Entra token with that role, "
            "serves a read-only catalog, and can scale to zero."
        )
        if service_reference != "__none__":
            print(
                "  The app registration gets service management reference "
                f"{service_reference} from WORKSHOP_SERVICE_MANAGEMENT_REFERENCE."
            )
    else:
        print("  Inventory apps and their dedicated infrastructure: skipped")
    if deploy_webchat_auth == "true" and mode != "advanced":
        print(
            f"  Local web chat: single-tenant SPA app registration with redirect URI "
            f"{webchat_origin}/, the Foundry delegated user_impersonation permission, and "
            "delegated Log Analytics Data.Read and Azure Monitor AMA.Ingest permissions "
            "for trace annotations; no client secret. Consent may require an administrator."
        )
        if service_reference != "__none__":
            print(
                "  The web chat app registration gets the service management "
                "reference from WORKSHOP_SERVICE_MANAGEMENT_REFERENCE."
            )
    elif mode != "advanced":
        print("  Local web chat app registration: skipped")
    role_summary = ROLE_SUMMARY + (
        ", plus AcrPull for the inventory registry identity and the "
        "Inventory.Read app role for you and the project identity"
        if deploy_inventory == "true"
        else ""
    )
    print(f"Proposed role grants: {role_summary}")
    role_assignments = (
        "enabled"
        if values["WORKSHOP_GRANT_ROLES"].lower() == "true"
        else "disabled"
    )
    print(f"Automatic role assignments: {role_assignments}")
    print("Cost references:")
    print("  Azure AI Search Basic bills hourly while the service exists.")
    print("  Foundry Memory model and memory operations can incur charges.")
    if deploy_inventory == "true":
        print(
            "  Container Registry, monitoring, remote builds, and one "
            "running API replica can incur additional charges; MCP usage also costs money."
        )
    if deploy_webchat_auth == "true":
        print("  The web chat app registration has no Azure resource or runtime charge.")
    if deploy_inventory == "true":
        print("  https://azure.microsoft.com/pricing/details/container-apps/")
        print("  https://azure.microsoft.com/pricing/details/container-registry/")
    print(
        "  https://azure.microsoft.com/pricing/details/cognitive-services/"
        "openai-service/"
    )
    print("  https://azure.microsoft.com/pricing/details/search/")
    print("  https://azure.microsoft.com/pricing/details/monitor/")
    print(
        "To use a different subscription, answer no, then run:\n"
        "  azd env set AZURE_SUBSCRIPTION_ID <subscription-id>"
    )
    if not prompt_for_approval():
        print("No Azure resources were changed.")
        return 1

    # Bicep outputs overwrite the model alias before postprovision runs.
    last_synced_model = setting("WORKSHOP_LAST_SYNCED_MODEL") or setting(
        "AZURE_AI_MODEL_DEPLOYMENT_NAME"
    )
    if last_synced_model:
        values["WORKSHOP_LAST_SYNCED_MODEL"] = last_synced_model
    values.update(
        {
            "AZURE_LOCATION": location,
            "AZURE_SUBSCRIPTION_ID": subscription,
        }
    )
    for name, explicit_value in explicit_name_settings.items():
        if not explicit_value:
            values.pop(name, None)
    if not set_settings(values, environment):
        return 1
    return 0


def postprovision() -> int:
    environment = os.environ.get("AZURE_ENV_NAME", "").strip()
    if not environment:
        print("AZURE_ENV_NAME is missing; cannot verify the provisioned setup.")
        return 1
    identity = learner_identity()
    if not identity.principal_id:
        print(identity.message)
        return 1
    principal_id = identity.principal_id
    if setting("WORKSHOP_SETUP_MODE") == "advanced" or (
        ROOT / ".azure" / environment / "foundation.json"
    ).exists():
        print("Advanced setup performs its own readiness checks.")
        return 0

    required = (
        "FOUNDRY_PROJECT_ENDPOINT",
        "FOUNDRY_MODEL",
        "AZURE_AI_PROJECT_ID",
        "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID",
        "AZURE_AI_SEARCH_SERVICE_ID",
        "AZURE_AI_SEARCH_ENDPOINT",
        "AZURE_AI_SEARCH_PRINCIPAL_ID",
        "AZURE_AI_EMBEDDING_DEPLOYMENT",
    )
    outputs = {name: get_setting(name, environment) for name in required}
    if not all(outputs.values()):
        print("Provisioned settings: not ready")
        return 1
    print("Provisioned settings: ready")

    spec = importlib.util.spec_from_file_location("workshop_setup", ROOT / "setup.py")
    if spec is None or spec.loader is None:
        print("Could not load the shared setup readiness checks.")
        return 1
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)
    subscription = os.environ.get("AZURE_SUBSCRIPTION_ID") or current_subscription()
    args = Namespace(
        environment=environment,
        subscription=subscription,
        resource_group=get_setting("AZURE_RESOURCE_GROUP", environment),
        search_service_name=get_setting("WORKSHOP_SEARCH_SERVICE", environment),
        account=get_setting("WORKSHOP_ACCOUNT", environment)
        or quick_account_name(
            subscription or "",
            environment,
            principal_id,
            get_setting("WORKSHOP_NAME_ID", environment),
        ),
        project=get_setting("WORKSHOP_PROJECT", environment)
        or quick_project_name(
            environment, get_setting("WORKSHOP_NAME_ID", environment)
        ),
        embedding_model=get_setting("WORKSHOP_EMBEDDING_MODEL", environment),
        embedding_model_version=get_setting(
            "WORKSHOP_EMBEDDING_MODEL_VERSION", environment
        ),
        model_deployment=outputs["FOUNDRY_MODEL"],
        model=get_setting("WORKSHOP_MODEL_NAME", environment),
        model_version=get_setting("WORKSHOP_MODEL_VERSION", environment),
    )
    if not all(
        (
            args.subscription,
            args.resource_group,
            args.account,
            args.project,
            args.embedding_model,
            args.embedding_model_version,
            args.model,
            args.model_version,
        )
    ):
        print("Provisioned setup inputs: not ready")
        return 1
    state_file = ROOT / ".azure" / environment / "foundation.json"
    state = {}
    owner_token = get_setting("WORKSHOP_OWNER_TOKEN", environment) or quick_owner_token(
        args.subscription,
        environment,
        principal_id,
    )
    run_id = get_setting("WORKSHOP_DEPLOYMENT_ID", environment) or ""
    name_id = get_setting("WORKSHOP_NAME_ID", environment)
    args.search_service_name = args.search_service_name or quick_search_name(
        args.account, environment, name_id
    )
    workspace_name, app_insights_name = quick_monitoring_names(
        args.account, environment, name_id
    )
    workspace_name = get_setting("WORKSHOP_LOG_ANALYTICS_WORKSPACE", environment) or (
        workspace_name
    )
    app_insights_name = get_setting("WORKSHOP_APPLICATION_INSIGHTS", environment) or (
        app_insights_name
    )
    checks = (
        (
            "Monitoring readiness",
            setup.verify_monitoring(
                args,
                owner_token,
                workspace_name,
                app_insights_name,
                state,
                state_file,
                run_id,
                create_missing_roles=False,
            ),
        ),
        (
            "Knowledge readiness",
            setup.verify_knowledge(
                args,
                owner_token,
                state,
                state_file,
                run_id,
                create_missing_roles=False,
            ),
        ),
        (
            "Evaluation readiness",
            setup.verify_evaluation(
                args,
                state,
                state_file,
                run_id,
                create_missing_roles=False,
            ),
        ),
        (
            "Agent deployment readiness",
            setup.verify_agent_deployment_access(
                args,
                state,
                state_file,
                run_id,
                create_missing_roles=False,
            ),
        ),
    )
    for label, ready in checks:
        print(f"{label}: {'ready' if ready else 'not ready'}")
    knowledge_base = checks[1][1] and setup.ensure_policy_knowledge_base(
        args, outputs["AZURE_AI_SEARCH_ENDPOINT"]
    )
    checks += (("Policy knowledge base", knowledge_base),)
    memory_store = setup.ensure_memory_store(
        args,
        outputs["FOUNDRY_PROJECT_ENDPOINT"],
        outputs["AZURE_AI_EMBEDDING_DEPLOYMENT"],
    )
    checks += (("Memory store", memory_store),)

    handoff = {
        "AZURE_AI_MODEL_DEPLOYMENT_NAME": outputs["FOUNDRY_MODEL"],
        "LAB03_SEARCH_SERVICE_ID": outputs["AZURE_AI_SEARCH_SERVICE_ID"],
        "LAB03_EMBEDDING_DEPLOYMENT": outputs["AZURE_AI_EMBEDDING_DEPLOYMENT"],
        "MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME": outputs[
            "AZURE_AI_EMBEDDING_DEPLOYMENT"
        ],
    }
    if knowledge_base:
        handoff["AZURE_AI_SEARCH_KNOWLEDGE_BASE"] = setup.KNOWLEDGE_BASE
    if memory_store:
        handoff["MEMORY_STORE_NAME"] = setup.MEMORY_STORE
    previous_model = get_setting("WORKSHOP_LAST_SYNCED_MODEL", environment)
    if not set_settings(handoff, environment):
        return 1
    print("Lesson setting aliases are set in the setup-foundry azd environment.")
    try:
        sync_chat_model(previous_model, outputs["FOUNDRY_MODEL"])
    except (OSError, RuntimeError):
        print("Could not update lab or root model settings; rerun azd up to retry.")
        return 1
    if not set_settings(
        {"WORKSHOP_LAST_SYNCED_MODEL": outputs["FOUNDRY_MODEL"]}, environment
    ):
        return 1
    print(
        "The setup-foundry azd environment is separate from the repository root "
        "and lab .env files; each later lab explains which settings it needs."
    )
    ready = all(ready for _, ready in checks)
    if not ready and (
        get_setting("WORKSHOP_GRANT_ROLES", environment) or "true"
    ).lower() == "false":
        print(
            "Provisioning completed with readiness checks not ready because "
            "automatic role grants were disabled."
        )
        return 0
    return 0 if ready else 1


def inventory_pages(url: str) -> list | None:
    items = []
    seen = set()
    while url:
        if not url.startswith("https://management.azure.com/") or url in seen:
            return None
        seen.add(url)
        page = az_json("rest", "--method", "get", "--url", url)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list):
            return None
        items.extend(page["value"])
        url = page.get("nextLink") or ""
    return items


def draininventory(mcp: bool = False) -> int:
    label = "Inventory MCP" if mcp else "Inventory API"
    subscription = os.environ.get("AZURE_SUBSCRIPTION_ID") or setting(
        "AZURE_SUBSCRIPTION_ID"
    )
    group = setting("AZURE_RESOURCE_GROUP")
    app = setting(
        "SERVICE_INVENTORYMCP_RESOURCE_NAME" if mcp
        else "SERVICE_INVENTORYAPI_RESOURCE_NAME"
    )
    if not subscription or not group or not app:
        print(f"{label} deployment settings: missing; deployment stopped.")
        return 1
    app_url = (
        f"https://management.azure.com/subscriptions/{quote(subscription, safe='')}"
        f"/resourceGroups/{quote(group, safe='')}/providers/Microsoft.App/"
        f"containerApps/{quote(app, safe='')}"
    )
    api_version = "?api-version=2024-03-01"

    def revisions():
        result = inventory_pages(f"{app_url}/revisions{api_version}")
        if result is None or any(
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str)
            or not isinstance((item.get("properties") or {}).get("active"), bool)
            for item in result
        ):
            return None
        return result

    def drain(expected: str | None = None) -> bool:
        deadline = time.monotonic() + 600
        while True:
            current = revisions()
            if current is None:
                print(f"Could not inspect {label} revisions; deployment stopped.")
                return False
            if expected is None or any(item["name"] == expected for item in current):
                break
            if time.monotonic() >= deadline:
                print("The inventory migration revision did not appear; deployment stopped.")
                return False
            time.sleep(5)
        active = {item["name"] for item in current if item["properties"]["active"]}
        if expected is not None and active - {expected}:
            print("Another inventory revision became active; deployment stopped.")
            return False
        for name in sorted(active):
            try:
                result = subprocess.run(
                    [
                        AZ, "rest", "--method", "post", "--url",
                        f"{app_url}/revisions/{quote(name, safe='')}/deactivate{api_version}",
                        "--output", "none",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            except OSError:
                result = None
            if result is None or result.returncode:
                print(f"Could not deactivate an {label} revision; deployment stopped.")
                return False

        inactive: set[str] = set()
        while True:
            current = revisions()
            if current is None:
                print(f"Could not verify {label} revisions; deployment stopped.")
                return False
            current_active = {
                item["name"] for item in current if item["properties"]["active"]
            }
            if current_active - active or current_active & inactive:
                print("Another inventory revision became active; deployment stopped.")
                return False
            inactive.update(active - current_active)
            replicas_remaining = False
            for item in current:
                name = quote(item["name"], safe="")
                replicas = inventory_pages(
                    f"{app_url}/revisions/{name}/replicas{api_version}"
                )
                if replicas is None:
                    print(f"Could not verify {label} replicas; deployment stopped.")
                    return False
                replicas_remaining = replicas_remaining or bool(replicas)
            if not current_active and not replicas_remaining:
                return True
            if time.monotonic() >= deadline:
                print("Timed out stopping inventory instances; deployment stopped.")
                return False
            time.sleep(5)

    def app_template():
        return az_json(
            "rest", "--method", "get", "--url", f"{app_url}{api_version}",
            "--query",
            "properties.{state:provisioningState,latest:latestRevisionName,template:template}",
        )

    print(f"Pausing the {label} while existing instances stop.")
    if not drain():
        return 1
    if mcp:
        return 0
    app_state = app_template()
    template = app_state.get("template") if isinstance(app_state, dict) else None
    if not isinstance(template, dict):
        print("Could not inspect the inventory API template; deployment stopped.")
        return 1
    containers = template.get("containers")
    volumes = template.get("volumes") or []
    if (
        not isinstance(containers, list)
        or not all(isinstance(item, dict) for item in containers)
        or sum(item.get("name") == "api" for item in containers) != 1
        or not isinstance(volumes, list)
        or not all(isinstance(item, dict) for item in volumes)
    ):
        print("The inventory API template is unexpected; deployment stopped.")
        return 1
    legacy_volumes = {
        item["name"] for item in volumes
        if item.get("name") == "snapshots"
        and item.get("storageType") == "AzureFile"
        and item.get("storageName") == "snapshots"
    }
    updated_containers = []
    changed = bool(legacy_volumes)
    for container in containers:
        updated = dict(container)
        mounts = container.get("volumeMounts") or []
        variables = container.get("env") or []
        if not isinstance(mounts, list) or not isinstance(variables, list) or not all(
            isinstance(item, dict) for item in mounts + variables
        ):
            print("The inventory API template is unexpected; deployment stopped.")
            return 1
        if container.get("name") == "api":
            updated["env"] = [item for item in variables if item.get("name") != "STATE_FILE"]
            changed = changed or len(updated["env"]) != len(variables)
        if legacy_volumes:
            updated["volumeMounts"] = [
                item for item in mounts if item.get("volumeName") not in legacy_volumes
            ]
        updated_containers.append(updated)
    if not changed:
        return 0

    suffix = "m" + uuid4().hex[:20]
    migration = {
        "containers": updated_containers,
        "volumes": [item for item in volumes if item.get("name") not in legacy_volumes],
        "revisionSuffix": suffix,
    }
    print("Removing the API's obsolete snapshot mount; existing storage is retained.")
    try:
        # ARM can return an empty 202 response; completion is checked below.
        result = az_rest(
            "patch", f"{app_url}{api_version}",
            body={"properties": {"template": migration}}, allow_empty=True,
        )
    except OSError:
        result = None
    if not isinstance(result, dict):
        print("Could not update the inventory API template; deployment stopped.")
        return 1

    expected = f"{app}--{suffix}"
    deadline = time.monotonic() + 600
    while True:
        app_state = app_template()
        if not isinstance(app_state, dict) or app_state.get("state") in {"Failed", "Canceled"}:
            print("Could not complete the inventory API migration; deployment stopped.")
            return 1
        if app_state.get("state") == "Succeeded" and app_state.get("latest") == expected:
            break
        if time.monotonic() >= deadline:
            print("Timed out updating the inventory API; deployment stopped.")
            return 1
        time.sleep(5)
    return 0 if drain(expected) else 1


def inventory_deployment_failure(result: subprocess.CompletedProcess[str] | None) -> str:
    if result is None:
        return "Could not start the remote deployment; check local azd and temporary directory access."
    # Only emit known error codes and fixed guidance, never captured CLI output.
    output = f"{result.stderr}\n{result.stdout}"
    guidance = {
        "TasksOperationsNotAllowed": (
            "Container Registry Tasks refused the remote build; ask an administrator "
            "or Azure support to check its availability. No local image was built."
        ),
        "AuthorizationFailed": "Check the deployer's Azure permissions for the registry and Container App.",
        "RequestDisallowedByPolicy": "Ask the subscription administrator which Azure Policy denied the deployment.",
        "ContainerAppOperationError": "Inspect the Container App revision and system logs in Azure.",
        "TooManyRequests": "Azure throttled the deployment; wait before retrying.",
    }
    for code, advice in guidance.items():
        if re.search(rf"\b{code}\b", output):
            return f"azd exited with code {result.returncode} ({code}). {advice}"
    return (
        f"azd exited with code {result.returncode}. The remote build or deployment failed; "
        "check the Container Registry task runs and Container App activity log before retrying."
    )


def deployinventory() -> int:
    if (setting("WORKSHOP_DEPLOY_INVENTORY_APPS", "true") or "true").lower() == "false":
        print("Inventory API readiness: skipped.")
        print("Inventory MCP readiness: skipped.")
        print("Inventory MCP access: skipped.")
        print("Inventory MCP client authorization: skipped.")
        print("Inventory MCP authenticated call: skipped.")
        print("Shopping Toolbox inventory call: skipped.")
        return 0
    if setting("WORKSHOP_SETUP_MODE") == "advanced":
        print("Advanced setup does not deploy inventory apps.")
        return 0
    environment = os.environ.get("AZURE_ENV_NAME", "").strip()
    if not environment:
        print("Inventory API deployment environment: missing.")
        return 1
    subscription = os.environ.get("AZURE_SUBSCRIPTION_ID") or setting(
        "AZURE_SUBSCRIPTION_ID"
    )
    registry = setting("WORKSHOP_INVENTORY_REGISTRY_ID")
    principal = setting("WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID")
    api_url = setting("INVENTORY_API_URL")
    mcp_url = setting("INVENTORY_MCP_URL")
    print(f"Inventory API URL: {'set' if api_url else 'missing'}")
    print(f"Inventory MCP URL: {'set' if mcp_url else 'missing'}")
    if not subscription or not registry or not principal or not api_url or not mcp_url:
        print("Inventory API readiness: not ready; setup settings are missing.")
        print("Inventory MCP readiness: not ready; setup settings are missing.")
        return 1
    role = has_role_assignment(
        subscription, principal, "7f951dda-4ed3-4680-a7ca-43fe172d538d", registry
    )
    if role is not True:
        detail = (
            "AcrPull is not assigned"
            if role is False
            else "AcrPull could not be verified"
        )
        print(
            f"Inventory API readiness: not ready. {detail}; ask an administrator "
            "to check the setup registry's managed identity, then rerun azd up."
        )
        print("Inventory MCP readiness: not ready; registry access is required.")
        grant_roles = setting("WORKSHOP_GRANT_ROLES", "true") or "true"
        return 0 if grant_roles.lower() == "false" else 1

    # Grant before the build so the role propagates before the first token is cached.
    roles_ready = grant_inventory_mcp_access()
    print("Building both inventory services remotely and deploying them.")
    failed_service = None
    result = None
    try:
        # azd can otherwise fall back to a local container engine when ACR refuses a build.
        with tempfile.TemporaryDirectory(prefix="workshop-remote-build-") as directory:
            extension = ".cmd" if os.name == "nt" else ""
            contents = "@exit /b 127\n" if os.name == "nt" else "#!/bin/sh\nexit 127\n"
            for engine in ("docker", "podman"):
                executable = Path(directory) / f"{engine}{extension}"
                executable.write_text(contents, encoding="utf-8")
                if os.name != "nt":
                    executable.chmod(0o700)
            deployment_env = os.environ.copy()
            deployment_env["PATH"] = directory + os.pathsep + deployment_env.get("PATH", "")
            if os.name == "nt":
                deployment_env["PATHEXT"] = ".CMD" + os.pathsep + deployment_env.get("PATHEXT", "")
            for name, service in (("API", "inventoryapi"), ("MCP", "inventorymcp")):
                failed_service = name
                result = subprocess.run(
                    [AZD, "deploy", service, "--environment", environment, "--no-prompt"],
                    cwd=ROOT,
                    env=deployment_env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if result.returncode:
                    break
                print(f"Inventory {name} deployment: complete.")
                failed_service = None
    except OSError:
        result = None
    if result is None or result.returncode:
        label = f"Inventory {failed_service}" if failed_service else "Inventory"
        print(f"{label} deployment: failed. {inventory_deployment_failure(result)}")
        for name in ("API", "MCP"):
            print(f"Inventory {name} readiness: not checked; deployment did not complete.")
        print("Inventory MCP authenticated call: not checked; deployment did not complete.")
        return 1
    deadline = time.monotonic() + 180
    ready = {"API": False, "MCP": False}
    checks = {
        "API": (f"{api_url.rstrip('/')}/openapi.json", "openapi"),
        "MCP": (f"{mcp_url.rstrip('/')}/health", "status"),
    }
    while True:
        for name, (url, field) in checks.items():
            if ready[name]:
                continue
            try:
                with urlopen(url, timeout=10) as response:
                    document = json.load(response)
                    value = document.get(field)
                    ready[name] = response.status == 200 and (
                        isinstance(value, str) if name == "API" else value == "ok"
                    )
            except (OSError, ValueError, AttributeError, HTTPException):
                pass
        if all(ready.values()):
            break
        if time.monotonic() >= deadline:
            break
        time.sleep(5)
    for name in ("API", "MCP"):
        if ready[name]:
            print(f"Inventory {name} readiness: ready")
        else:
            print(f"Inventory {name} readiness: not ready; rerun azd up after checking the app.")
    auth_ready = allow_inventory_project_client() if roles_ready else False
    if not roles_ready:
        print("Inventory MCP client authorization: not checked; app roles are not ready.")
    if auth_ready and ready["MCP"]:
        call_ready = verify_inventory_mcp_call(environment)
    else:
        call_ready = False
        print("Inventory MCP authenticated call: not checked; its prerequisites are not ready.")
    toolbox_ready = False
    if all(ready.values()) and auth_ready:
        toolbox_ready = ensure_shopping_toolbox()
    if not all(ready.values()):
        return 1
    if not roles_ready:
        return 0 if (setting("WORKSHOP_GRANT_ROLES", "true") or "true").lower() == "false" else 1
    # A stale cached learner token (None) is not a deployment failure when the Toolbox works.
    return 0 if auth_ready and (call_ready or (call_ready is None and toolbox_ready)) else 1


def main(argv: list[str] | None = None) -> int:
    phase = (argv or sys.argv[1:])
    if phase == ["preprovision"]:
        return preprovision()
    if phase == ["postprovision"]:
        return postprovision()
    if phase == ["deployinventory"]:
        return deployinventory()
    if phase == ["draininventory"]:
        return draininventory()
    if phase == ["drainmcp"]:
        return draininventory(mcp=True)
    if len(phase) == 2 and phase[0] == "verify-inventory-mcp" and phase[1].strip():
        return 0 if verify_inventory_mcp_call(phase[1]) else 1
    if len(phase) == 2 and phase[0] == "allow-mcp-client":
        # This manual lab command uses the selected setup environment, not the agent's.
        environment = os.environ.pop("AZURE_ENV_NAME", None)
        try:
            return 0 if allow_inventory_mcp_clients([phase[1]]) else 1
        finally:
            if environment is not None:
                os.environ["AZURE_ENV_NAME"] = environment
    print(
        "Usage: hooks.py {preprovision|postprovision|deployinventory|draininventory|drainmcp"
        "|allow-mcp-client CLIENT_ID|verify-inventory-mcp ENVIRONMENT}"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
