#!/usr/bin/env python3
"""Prepare the workshop's Foundry foundation without deploying an agent."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from setup_foundry.shared import (
    AZ,
    AZD,
    CHAT_MODELS,
    DEPLOYMENT_API_VERSION,
    EMBEDDING_MODELS,
    FOUNDRY_PROJECT_MANAGER_ROLE_ID,
    FOUNDRY_USER_ROLE_ID,
    HOSTED_AGENT_REGIONS,
    SEARCH_API_VERSION,
    SEARCH_OFFERINGS_URL,
    SEARCH_REGIONS,
    az_json,
    az_rest,
    ensure_role_assignment,
    get_setting,
    has_role_assignment as shared_has_role_assignment,
    monitoring_names,
    search_name,
    validate_model_and_search,
)
try:
    ACCESS_ATTEMPTS = max(1, int(os.environ.get("WORKSHOP_SETUP_ACCESS_ATTEMPTS", "10")))
except ValueError:
    ACCESS_ATTEMPTS = 10
ACCESS_WAIT_SECONDS = 30
UPLOAD_ATTEMPTS = 6
UPLOAD_RETRY_SECONDS = 15
RATE_LIMIT_RETRY_SECONDS = 60
KNOWLEDGE_API_VERSION = "2026-11-01-preview"
KNOWLEDGE_SOURCE = "refund-policies-source"
KNOWLEDGE_BASE = "refund-policies"
POLICY_DOCUMENTS = (
    Path(__file__).resolve().parent.parent
    / "data" / "synthetic" / "knowledge" / "refunds" / "customer"
)
ANSWER_INSTRUCTIONS = (
    "Answer only from the retrieved Street Archive customer documents. Cite the "
    "document ID and section for each rule you use. If the documents don't cover "
    "the question, say so instead of guessing."
)
MEMORY_API_VERSION = "2025-11-15-preview"
MEMORY_STORE = "shopping-assistant-memory"
MEMORY_PROFILE_DETAILS = (
    "Remember stable shopping preferences, such as preferred answer style, sizes, "
    "brands, and product traits. Also remember open requests the customer is "
    "working on: the order number, the item, the problem, and the next step they "
    "still need to take, such as sending a photo of the damage. Avoid sensitive "
    "data, such as age, financials, precise location, health, and credentials."
)


def existing_resource_ids(args: argparse.Namespace) -> set[str] | None:
    """Return lower-case IDs of setup-managed resources that exist before this run."""
    account_resource_group = foundry_resource_group(args)
    ids = set()
    for resource_group in {args.resource_group, account_resource_group}:
        group_id = (
            f"/subscriptions/{args.subscription}/resourceGroups/{resource_group}"
        )
        resources = az_json(
            "resource",
            "list",
            "--resource-group",
            resource_group,
            "--subscription",
            args.subscription,
            "--query",
            "[].{name:name,type:type}",
        )
        if not isinstance(resources, list):
            return None
        ids.update(
            f"{group_id}/providers/{item.get('type', '')}/{item.get('name', '')}".lower()
            for item in resources
            if isinstance(item, dict)
        )
    account_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/"
        f"{account_resource_group}/providers/Microsoft.CognitiveServices/accounts/"
        f"{args.account}"
    )
    if account_id.lower() not in ids:
        return ids
    for kind, parent, child in (
        ("deployment", account_id, "deployments"),
        ("project", account_id, "projects"),
    ):
        items = az_json(
            "cognitiveservices",
            "account",
            kind,
            "list",
            "--name",
            args.account,
            "--resource-group",
            account_resource_group,
            "--subscription",
            args.subscription,
            "--query",
            "[].{name:name}",
        )
        if not isinstance(items, list):
            return None
        names = [item.get("name", "").split("/")[-1] for item in items]
        ids.update(f"{parent}/{child}/{name}".lower() for name in names)
        if kind == "project" and args.project.lower() in (n.lower() for n in names):
            connections = az_json(
                "cognitiveservices",
                "account",
                "project",
                "connection",
                "list",
                "--name",
                args.account,
                "--project-name",
                args.project,
                "--resource-group",
                account_resource_group,
                "--subscription",
                args.subscription,
            )
            if not isinstance(connections, list):
                return None
            ids.update(
                f"{account_id}/projects/{args.project}/connections/"
                f"{item.get('name', '')}".lower()
                for item in connections
                if isinstance(item, dict)
            )
    return ids


def selectable_resource_groups(subscription: str) -> list[dict] | None:
    groups = az_json(
        "group",
        "list",
        "--subscription",
        subscription,
        "--query",
        "[].{name:name,location:location}",
    )
    if not isinstance(groups, list) or any(
        not isinstance(group, dict)
        or not isinstance(group.get("name"), str)
        or not isinstance(group.get("location"), str)
        for group in groups
    ):
        return None
    return groups


def foundry_resource_group(args: argparse.Namespace) -> str:
    return getattr(args, "account_resource_group", None) or args.resource_group


def foundry_account_id(args: argparse.Namespace) -> str:
    return (
        f"/subscriptions/{args.subscription}/resourceGroups/"
        f"{foundry_resource_group(args)}/providers/Microsoft.CognitiveServices/"
        f"accounts/{args.account}"
    )


def selectable_foundry_projects(subscription: str) -> list[dict[str, str]] | None:
    accounts = az_json(
        "cognitiveservices",
        "account",
        "list",
        "--subscription",
        subscription,
        "--query",
        "[].{name:name,location:location,kind:kind,resourceGroup:resourceGroup}",
    )
    if not isinstance(accounts, list):
        return None
    projects = []
    for account in accounts:
        if not isinstance(account, dict) or account.get("kind") != "AIServices":
            continue
        account_name = account.get("name")
        location = account.get("location")
        resource_group = account.get("resourceGroup")
        if not all(isinstance(value, str) for value in (account_name, location, resource_group)):
            return None
        items = az_json(
            "cognitiveservices",
            "account",
            "project",
            "list",
            "--name",
            account_name,
            "--resource-group",
            resource_group,
            "--subscription",
            subscription,
            "--query",
            "[].{name:name,provisioningState:properties.provisioningState}",
        )
        if not isinstance(items, list):
            return None
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                return None
            if item.get("provisioningState") not in (None, "Succeeded"):
                continue
            projects.append(
                {
                    "account": account_name,
                    "project": item["name"].split("/")[-1],
                    "location": location,
                    "resource_group": resource_group,
                }
            )
    return projects


def selectable_chat_deployments(
    args: argparse.Namespace,
) -> list[dict[str, str | int]] | None:
    deployments = az_json(
        "cognitiveservices",
        "account",
        "deployment",
        "list",
        "--name",
        args.account,
        "--resource-group",
        foundry_resource_group(args),
        "--subscription",
        args.subscription,
        "--query",
        "[].{name:name,model:properties.model.name,version:properties.model.version,"
        "state:properties.provisioningState,sku:sku.name,capacity:sku.capacity}",
    )
    if not isinstance(deployments, list):
        return None
    ready = []
    for deployment in deployments:
        if not isinstance(deployment, dict):
            return None
        name, model, version, sku = (
            deployment.get("name"),
            deployment.get("model"),
            deployment.get("version"),
            deployment.get("sku"),
        )
        try:
            capacity = int(deployment.get("capacity"))
        except (ValueError, TypeError):
            continue
        if (
            not all(isinstance(value, str) for value in (name, model, version, sku))
            or deployment.get("state") != "Succeeded"
            or version not in CHAT_MODELS.get(model, set())
            or capacity < 1
        ):
            continue
        ready.append(
            {
                "name": name,
                "model": model,
                "version": version,
                "sku": sku,
                "capacity": capacity,
            }
        )
    return ready


def selectable_embedding_deployments(
    args: argparse.Namespace,
) -> list[dict[str, str | int]] | None:
    deployments = az_json(
        "cognitiveservices",
        "account",
        "deployment",
        "list",
        "--name",
        args.account,
        "--resource-group",
        foundry_resource_group(args),
        "--subscription",
        args.subscription,
        "--query",
        "[].{name:name,model:properties.model.name,version:properties.model.version,"
        "format:properties.model.format,state:properties.provisioningState,"
        "sku:sku.name,capacity:sku.capacity}",
    )
    if not isinstance(deployments, list):
        return None
    ready = []
    for deployment in deployments:
        if not isinstance(deployment, dict):
            return None
        name, model, version, sku = (
            deployment.get("name"),
            deployment.get("model"),
            deployment.get("version"),
            deployment.get("sku"),
        )
        try:
            capacity = int(deployment.get("capacity"))
        except (ValueError, TypeError):
            continue
        if (
            all(isinstance(value, str) for value in (name, model, version, sku))
            and deployment.get("format") == "OpenAI"
            and deployment.get("state") == "Succeeded"
            and version in EMBEDDING_MODELS.get(model, set())
            and capacity > 0
        ):
            ready.append(
                {
                    "name": name,
                    "model": model,
                    "version": version,
                    "sku": sku,
                    "capacity": capacity,
                }
            )
    return ready


def selectable_resources(
    args: argparse.Namespace, resource_type: str
) -> list[dict[str, str]] | None:
    resources = az_json(
        "resource",
        "list",
        "--resource-group",
        args.resource_group,
        "--subscription",
        args.subscription,
        "--query",
        "[].{name:name,type:type,location:location}",
    )
    if not isinstance(resources, list):
        return None
    selected = []
    for resource in resources:
        if not isinstance(resource, dict):
            return None
        name, kind, location = (
            resource.get("name"),
            resource.get("type"),
            resource.get("location"),
        )
        if kind and kind.lower() == resource_type.lower():
            if not isinstance(name, str) or not isinstance(location, str):
                return None
            selected.append({"name": name, "location": location})
    return selected


def reused_embedding_deployment_is_compatible(
    args: argparse.Namespace, deployment_name: str
) -> bool:
    resource = az_json(
        "resource",
        "show",
        "--ids",
        f"{foundry_account_id(args)}/deployments/{deployment_name}",
        "--api-version",
        DEPLOYMENT_API_VERSION,
    )
    try:
        properties = resource.get("properties") or {}
        model = properties.get("model") or {}
        sku = resource.get("sku") or {}
        compatible = (
            properties.get("provisioningState") == "Succeeded"
            and model.get("format") == "OpenAI"
            and model.get("name") == args.embedding_model
            and model.get("version") == args.embedding_model_version
            and int(sku.get("capacity", 0)) > 0
        )
    except (AttributeError, TypeError, ValueError):
        compatible = False
    print(f"Embedding deployment compatibility: {'ready' if compatible else 'not ready'}")
    return compatible


def search_endpoint_is_reachable(endpoint: str) -> bool:
    result = subprocess.run(
        [
            AZ,
            "rest",
            "--method",
            "get",
            "--url",
            f"{endpoint}/indexes?api-version=2025-09-01",
            "--resource",
            "https://search.azure.com",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if not result.returncode:
        try:
            response = json.loads(result.stdout)
        except ValueError:
            return False
        return isinstance(response, dict) and isinstance(response.get("value"), list)
    error = (result.stdout + result.stderr).lower()
    return any(
        marker in error
        for marker in (
            "http response code: '403'",
            "http response code: '401'",
            "authorizationfailed",
            "forbidden",
            "unauthorized",
        )
    ) and not any(
        marker in error
        for marker in ("name or service not known", "could not resolve", "timed out")
    )


def reused_search_service_is_compatible(
    args: argparse.Namespace, service_name: str
) -> dict[str, str] | None:
    resource_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.Search/searchServices/{service_name}"
    )
    resource = az_json(
        "resource", "show", "--ids", resource_id, "--api-version", SEARCH_API_VERSION
    )
    try:
        properties = resource.get("properties") or {}
        identity = resource.get("identity") or {}
        principal_id = identity.get("principalId")
        location = resource.get("location", "").lower()
        endpoint = f"https://{service_name}.search.windows.net"
        compatible = (
            resource.get("id", "").lower() == resource_id.lower()
            and properties.get("provisioningState") == "Succeeded"
            and (resource.get("sku") or {}).get("name", "").lower() == "basic"
            and value_case_insensitive(properties, "disableLocalAuth") is True
            and properties.get("semanticSearch", "").lower() != "disabled"
            and location in SEARCH_REGIONS
            and isinstance(principal_id, str)
            and UUID(principal_id)
        )
    except (AttributeError, TypeError, ValueError):
        compatible = False
        location = ""
        endpoint = ""
        principal_id = ""
    if compatible:
        compatible = search_endpoint_is_reachable(endpoint)
    if not compatible:
        return None
    return {
        "id": resource_id,
        "endpoint": endpoint,
        "principal_id": principal_id,
        "location": location,
    }


def resource_api_is_reachable(url: str, resource: str) -> bool:
    result = subprocess.run(
        [
            AZ,
            "rest",
            "--method",
            "get",
            "--url",
            url,
            "--resource",
            resource,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if not result.returncode:
        return True
    error = (result.stdout + result.stderr).lower()
    if any(
        marker in error
        for marker in ("could not resolve", "name or service not known", "timed out")
    ):
        return False
    return any(f" {status}" in error for status in ("400", "401", "403", "404", "429"))


def reused_log_analytics_workspace_is_compatible(
    args: argparse.Namespace, workspace_name: str
) -> dict[str, str] | None:
    workspace_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.OperationalInsights/workspaces/{workspace_name}"
    )
    resource = az_json(
        "resource", "show", "--ids", workspace_id, "--api-version", "2023-09-01"
    )
    try:
        properties = resource.get("properties") or {}
        customer_id = properties.get("customerId")
        compatible = (
            resource.get("id", "").lower() == workspace_id.lower()
            and properties.get("provisioningState") == "Succeeded"
            and (properties.get("sku") or {}).get("name") == "PerGB2018"
            and int(properties.get("retentionInDays", 0)) == 30
            and resource.get("location", "").lower() == args.location.lower()
            and isinstance(customer_id, str)
        )
    except (AttributeError, TypeError, ValueError):
        compatible = False
        customer_id = ""
    if compatible:
        compatible = resource_api_is_reachable(
            f"https://api.loganalytics.io/v1/workspaces/{customer_id}/query"
            "?query=print%201",
            "https://api.loganalytics.io",
        )
    if not compatible:
        return None
    return {"id": workspace_id, "customer_id": customer_id}


def reused_application_insights_is_compatible(
    args: argparse.Namespace, app_insights_name: str, workspace_id: str
) -> dict[str, str] | None:
    app_insights_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.Insights/components/{app_insights_name}"
    )
    resource = az_json(
        "resource", "show", "--ids", app_insights_id, "--api-version", "2020-02-02"
    )
    try:
        properties = resource.get("properties") or {}
        app_id = value_case_insensitive(properties, "appId")
        compatible = (
            resource.get("id", "").lower() == app_insights_id.lower()
            and resource.get("provisioningState") == "Succeeded"
            and resource.get("kind", "").lower() == "web"
            and value_case_insensitive(properties, "workspaceResourceId").lower()
            == workspace_id.lower()
            and value_case_insensitive(properties, "disableLocalAuth") is True
            and resource.get("location", "").lower() == args.location.lower()
            and isinstance(app_id, str)
        )
    except (AttributeError, TypeError):
        compatible = False
        app_id = ""
    if compatible:
        compatible = resource_api_is_reachable(
            f"https://api.applicationinsights.io/v1/apps/{app_id}/query"
            "?query=print%201",
            "https://api.applicationinsights.io",
        )
    if not compatible:
        return None
    return {"id": app_insights_id, "app_id": app_id}


def prompt_resource_selection(
    label: str, resources: list[dict[str, str]]
) -> tuple[bool, dict[str, str] | None]:
    if not resources:
        return True, None
    print(f"Compatible existing {label} resources:")
    for index, resource in enumerate(resources, start=1):
        print(
            f"  {index}. {resource['name']} "
            f"({resource.get('location', 'selected resource group')})"
        )
    try:
        selection = input(
            f"Enter a listed number to reuse it, or N to create {label}: "
        ).strip()
    except EOFError:
        return False, None
    if selection.lower() in ("n", "new", ""):
        return True, None
    try:
        selected = int(selection)
        if selected < 1 or selected > len(resources):
            raise ValueError
    except ValueError:
        print(f"Choose a listed {label} or N to create one.")
        return False, None
    return True, resources[selected - 1]


def select_search_service(args: argparse.Namespace) -> bool:
    if args.reuse_search_service:
        service_name = args.search_service_name
        compatible = reused_search_service_is_compatible(args, service_name)
        if not compatible:
            print("The selected Azure AI Search service is not compatible or reachable.")
            return False
        args.search_service_id = compatible["id"]
        args.search_endpoint = compatible["endpoint"]
        args.search_principal_id = compatible["principal_id"]
        args.search_location = compatible["location"]
        return True

    resources = selectable_resources(args, "Microsoft.Search/searchServices")
    if resources is None:
        print(
            "Existing Azure AI Search services could not be listed; setup will not "
            "reuse one implicitly."
        )
        return True
    compatible_resources = []
    for resource in resources:
        details = reused_search_service_is_compatible(args, resource["name"])
        if details:
            compatible_resources.append({**resource, **details})
    valid, selected = prompt_resource_selection("Azure AI Search", compatible_resources)
    if not valid:
        return False
    if selected:
        args.search_service_name = selected["name"]
        args.reuse_search_service = True
        args.search_service_id = selected["id"]
        args.search_endpoint = selected["endpoint"]
        args.search_principal_id = selected["principal_id"]
        args.search_location = selected["location"]
    return True


def select_monitoring_resources(args: argparse.Namespace) -> bool:
    workspace_name, app_insights_name = monitoring_names(args.account)
    args.log_analytics_workspace_name = (
        args.log_analytics_workspace_name or workspace_name
    )
    args.application_insights_name = args.application_insights_name or app_insights_name
    workspace_details = None

    if args.reuse_log_analytics_workspace:
        workspace_details = reused_log_analytics_workspace_is_compatible(
            args, args.log_analytics_workspace_name
        )
        if not workspace_details:
            print("The selected Log Analytics workspace is not compatible or reachable.")
            return False
    elif not args.reuse_application_insights:
        resources = selectable_resources(
            args, "Microsoft.OperationalInsights/workspaces"
        )
        if resources is None:
            print(
                "Existing Log Analytics workspaces could not be listed; setup will "
                "not reuse one implicitly."
            )
            resources = []
        if resources:
            compatible_resources = []
            for resource in resources:
                details = reused_log_analytics_workspace_is_compatible(
                    args, resource["name"]
                )
                if details:
                    compatible_resources.append({**resource, **details})
            valid, selected = prompt_resource_selection(
                "Log Analytics workspace", compatible_resources
            )
            if not valid:
                return False
            if selected:
                args.log_analytics_workspace_name = selected["name"]
                args.reuse_log_analytics_workspace = True
                workspace_details = selected

    if args.reuse_application_insights and not workspace_details:
        print("Reusing Application Insights requires selecting its Log Analytics workspace.")
        return False
    if workspace_details:
        if args.reuse_application_insights:
            app_details = reused_application_insights_is_compatible(
                args,
                args.application_insights_name,
                workspace_details["id"],
            )
            if not app_details:
                print("The selected Application Insights resource is not compatible or reachable.")
                return False
        else:
            resources = selectable_resources(args, "Microsoft.Insights/components")
            if resources is None:
                print(
                    "Existing Application Insights resources could not be listed; "
                    "setup will not reuse one implicitly."
                )
                resources = []
            compatible_resources = []
            for resource in resources:
                details = reused_application_insights_is_compatible(
                    args, resource["name"], workspace_details["id"]
                )
                if details:
                    compatible_resources.append({**resource, **details})
            valid, selected = prompt_resource_selection(
                "Application Insights", compatible_resources
            )
            if not valid:
                return False
            if selected:
                args.application_insights_name = selected["name"]
                args.reuse_application_insights = True
                app_details = selected
        if args.reuse_application_insights:
            args.application_insights_id = app_details["id"]
            args.application_insights_app_id = app_details["app_id"]
    if args.reuse_log_analytics_workspace:
        args.log_analytics_workspace_id = workspace_details["id"]
    return True


def reused_project_is_compatible(
    args: argparse.Namespace, account_id: str, preexisting: set[str]
) -> bool:
    project_id = f"{account_id}/projects/{args.project}".lower()
    if account_id.lower() not in preexisting or project_id not in preexisting:
        print(
            "The selected Foundry account and project must exist in the selected "
            "resource group; no resources were changed."
        )
        return False
    account = az_json(
        "resource",
        "show",
        "--ids",
        account_id,
        "--api-version",
        "2025-06-01",
    )
    project = az_json(
        "resource",
        "show",
        "--ids",
        project_id,
        "--api-version",
        "2025-06-01",
    )
    try:
        account_properties = account.get("properties") or {}
        account_identity = account.get("identity") or {}
        account_ready = (
            account.get("kind", "").lower() == "aiservices"
            and account_properties.get("provisioningState") == "Succeeded"
            and value_case_insensitive(account_properties, "allowProjectManagement")
            is True
            and bool(account_identity.get("principalId"))
            and account.get("location", "").lower() == args.location.lower()
        )
        project_properties = project.get("properties") or {}
        project_identity = project.get("identity") or {}
        project_ready = (
            project_properties.get("provisioningState") == "Succeeded"
            and bool(project_identity.get("principalId"))
            and project.get("location", "").lower()
            == account.get("location", "").lower()
        )
        UUID(account_identity.get("principalId", ""))
        UUID(project_identity.get("principalId", ""))
    except AttributeError:
        account_ready = project_ready = False
    except ValueError:
        account_ready = project_ready = False
    print(f"Foundry account compatibility: {'ready' if account_ready else 'not ready'}")
    print(f"Foundry project compatibility: {'ready' if project_ready else 'not ready'}")
    if not (account_ready and project_ready):
        print(
            "The selected Foundry project is not compatible with this setup. "
            "No resources were changed."
        )
    return account_ready and project_ready


def reused_chat_deployment_is_compatible(
    args: argparse.Namespace, account_id: str, preexisting: set[str]
) -> bool:
    deployment_id = (
        f"{account_id}/deployments/{args.model_deployment}".lower()
    )
    if deployment_id not in preexisting:
        print(
            "The selected chat deployment was not found in the selected Foundry "
            "account; no resources were changed."
        )
        return False
    deployment = az_json(
        "resource",
        "show",
        "--ids",
        deployment_id,
        "--api-version",
        DEPLOYMENT_API_VERSION,
    )
    try:
        properties = deployment.get("properties") or {}
        model = properties.get("model") or {}
        sku = deployment.get("sku") or {}
        compatible = (
            properties.get("provisioningState") == "Succeeded"
            and model.get("name") == args.model
            and model.get("version") == args.model_version
            and sku.get("name") == args.sku
            and int(sku.get("capacity", 0)) == args.capacity
        )
    except (AttributeError, TypeError, ValueError):
        compatible = False
    print(f"Chat deployment compatibility: {'ready' if compatible else 'not ready'}")
    if not compatible:
        print(
            "The selected chat deployment does not match the reviewed model, version, "
            "SKU, and capacity. No resources were changed."
        )
    return compatible


def value_case_insensitive(values: dict, key: str):
    return next(
        (value for name, value in values.items() if name.lower() == key.lower()), None
    )


def report_partial_resources(args: argparse.Namespace) -> None:
    print("Resources that may remain are not deleted.")
    print(
        "They may incur ongoing costs. Check the selected subscription and resource group."
    )
    group = subprocess.run(
        [
            AZ,
            "group",
            "exists",
            "--name",
            args.resource_group,
            "--subscription",
            args.subscription,
            "--output",
            "tsv",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if group.returncode or group.stdout.strip().lower() not in ("true", "false"):
        print("Resource group status could not be verified.")
        return
    if group.stdout.strip().lower() == "false":
        print("The selected resource group was not found.")
        return
    print(f"Resource group present: {args.resource_group}")
    resources = subprocess.run(
        [
            AZ,
            "resource",
            "list",
            "--resource-group",
            args.resource_group,
            "--subscription",
            args.subscription,
            "--query",
            "[].{name:name,type:type}",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        found = json.loads(resources.stdout) if not resources.returncode else None
        if not isinstance(found, list):
            raise ValueError
        default_workspace_name, default_app_insights_name = monitoring_names(args.account)
        for resource_type, name, label in (
            (
                "microsoft.insights/components",
                args.application_insights_name or default_app_insights_name,
                "Application Insights",
            ),
            (
                "microsoft.operationalinsights/workspaces",
                args.log_analytics_workspace_name or default_workspace_name,
                "Log Analytics workspace",
            ),
            (
                "microsoft.search/searchservices",
                args.search_service_name or search_name(args.account),
                "Azure AI Search service",
            ),
        ):
            if any(
                item.get("name", "").lower() == name.lower()
                and item.get("type", "").lower() == resource_type
                for item in found
            ):
                print(f"{label} present: {name}")
            else:
                print(f"{label} not found: {name}")
        if any(
            item.get("name", "").lower() == args.account.lower()
            and item.get("type", "").lower() == "microsoft.cognitiveservices/accounts"
            for item in found
        ):
            print(f"Foundry account present: {args.account}")
            for kind, name, label in (
                ("project", args.project, "Foundry project"),
                ("deployment", args.model_deployment, "Model deployment"),
                ("deployment", args.embedding_deployment, "Embedding deployment"),
            ):
                children = subprocess.run(
                    [
                        AZ,
                        "cognitiveservices",
                        "account",
                        kind,
                        "list",
                        "--name",
                        args.account,
                        "--resource-group",
                        args.resource_group,
                        "--subscription",
                        args.subscription,
                        "--query",
                        "[].{name:name}",
                        "--output",
                        "json",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                try:
                    items = (
                        json.loads(children.stdout) if not children.returncode else None
                    )
                    if not isinstance(items, list):
                        raise ValueError
                    if any(
                        item.get("name", "").split("/")[-1].lower() == name.lower()
                        for item in items
                    ):
                        print(f"{label} present: {name}")
                    else:
                        print(f"{label} status is unverified.")
                except (ValueError, AttributeError, TypeError):
                    print(f"{label} status is unverified.")
        else:
            print(
                "Foundry account, project, and model deployment status is unverified."
            )
    except (ValueError, AttributeError, TypeError):
        print("The resources in the group could not be verified.")
    print(
        "Monitoring connections and role assignments may also remain; verify them "
        "in Azure. Azure AI Search bills hourly while it exists."
    )


def report_run_created(
    args: argparse.Namespace,
    state: dict,
    run_id: str,
    preexisting: set[str],
    group_preexisting: bool,
) -> None:
    count = sum(
        1 for assignment in state.get("role_assignments", [])
        if assignment.get("run_id") == run_id
    )
    if count:
        print(f"Role assignments recorded for this run: {count}")
    if not group_preexisting:
        tags = az_json(
            "group", "show", "--name", args.resource_group,
            "--subscription", args.subscription, "--query", "tags",
        )
        if (
            isinstance(tags, dict)
            and tags.get("workshop-setup-owner") == state["owner_token"]
            and tags.get("workshop-setup-run") == run_id
        ):
            print(f"Resource group created by this run: {args.resource_group}")
    current = existing_resource_ids(args)
    if current is None:
        print("Run-created resources could not be fully verified.")
        return
    group = f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    account = f"{group}/providers/Microsoft.CognitiveServices/accounts/{args.account}"
    default_workspace, default_app_insights = monitoring_names(args.account)
    workspace = args.log_analytics_workspace_name or default_workspace
    app_insights = args.application_insights_name or default_app_insights
    candidates = (
        (account, "2025-06-01", "Foundry account", False),
        (f"{account}/projects/{args.project}", "2025-06-01", "Foundry project", False),
        (
            f"{account}/deployments/{args.model_deployment}",
            DEPLOYMENT_API_VERSION, "Chat deployment", False,
        ),
        (
            f"{account}/deployments/{args.embedding_deployment}",
            DEPLOYMENT_API_VERSION, "Embedding deployment", False,
        ),
        (
            f"{group}/providers/Microsoft.Search/searchServices/{args.search_service_name}",
            SEARCH_API_VERSION, "Azure AI Search service", False,
        ),
        (
            f"{group}/providers/Microsoft.Insights/components/{app_insights}",
            "2020-02-02", "Application Insights", False,
        ),
        (
            f"{group}/providers/Microsoft.OperationalInsights/workspaces/{workspace}",
            "2023-09-01", "Log Analytics workspace", False,
        ),
        (
            f"{account}/projects/{args.project}/connections/workshop-monitoring",
            "2025-09-01", "Monitoring connection", True,
        ),
    )
    for resource_id, api_version, label, connection in candidates:
        if resource_id.lower() in preexisting or resource_id.lower() not in current:
            continue
        query = (
            "{owner:properties.metadata.WorkshopSetupOwner,run:properties.metadata.WorkshopSetupRun}"
            if connection else
            '{owner:tags."workshop-setup-owner",run:tags."workshop-setup-run"}'
        )
        found = az_json(
            "resource", "show", "--ids", resource_id,
            "--api-version", api_version, "--query", query,
        )
        if not isinstance(found, dict):
            print(f"{label} creation could not be verified.")
            continue
        if "owner" in found or "run" in found:
            owner, created_run = found.get("owner"), found.get("run")
        elif connection:
            metadata = (found.get("properties") or {}).get("metadata") or {}
            owner = value_case_insensitive(metadata, "WorkshopSetupOwner")
            created_run = value_case_insensitive(metadata, "WorkshopSetupRun")
        else:
            tags = found.get("tags") or {}
            owner = tags.get("workshop-setup-owner")
            created_run = tags.get("workshop-setup-run")
        if owner == state["owner_token"] and created_run == run_id:
            print(f"{label} created by this run: {resource_id}")
        else:
            print(f"{label} creation could not be verified.")


def owned_resources_are_safe(
    args: argparse.Namespace, owner_token: str, *, require_all: bool = False
) -> bool:
    if not args.reuse_resource_group:
        group = subprocess.run(
            [
                AZ,
                "group",
                "show",
                "--name",
                args.resource_group,
                "--subscription",
                args.subscription,
                "--query",
                'tags."workshop-setup-owner"',
                "--output",
                "tsv",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if group.returncode or group.stdout.strip() != owner_token:
            return False
    account_list = subprocess.run(
        [
            AZ,
            "resource",
            "list",
            "--resource-group",
            args.resource_group,
            "--subscription",
            args.subscription,
            "--query",
            "[].{name:name,type:type,tags:tags}",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        if account_list.returncode:
            return False
        accounts = json.loads(account_list.stdout)
        if not isinstance(accounts, list):
            return False
        matching = [
            item
            for item in accounts
            if item.get("name", "").lower() == args.account.lower()
            and item.get("type", "").lower() == "microsoft.cognitiveservices/accounts"
        ]
        if not matching:
            if require_all:
                return False
        else:
            if (
                len(matching) != 1
                or (
                    (matching[0].get("tags") or {}).get("workshop-setup-owner")
                    != owner_token
                    and not args.reuse_foundry_project
                )
            ):
                return False
            for kind, name in (
                ("project", args.project),
                ("deployment", args.model_deployment),
                ("deployment", args.embedding_deployment),
            ):
                children = subprocess.run(
                    [
                        AZ,
                        "cognitiveservices",
                        "account",
                        kind,
                        "list",
                        "--name",
                        args.account,
                        "--resource-group",
                        foundry_resource_group(args),
                        "--subscription",
                        args.subscription,
                        "--query",
                        "[].{name:name,tags:tags}",
                        "--output",
                        "json",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if children.returncode:
                    return False
                items = json.loads(children.stdout)
                if not isinstance(items, list):
                    return False
                matching_children = [
                    item
                    for item in items
                    if item.get("name", "").split("/")[-1].lower() == name.lower()
                ]
                if require_all and len(matching_children) != 1:
                    return False
                if any(
                    (item.get("tags") or {}).get("workshop-setup-owner") != owner_token
                    and not (
                        args.reuse_foundry_project
                        and kind == "project"
                        and name.lower() == args.project.lower()
                    )
                    and not (
                        args.reuse_chat_deployment
                        and kind == "deployment"
                        and name.lower() == args.model_deployment.lower()
                    )
                    and not (
                        args.reuse_embedding_deployment
                        and kind == "deployment"
                        and name.lower() == args.embedding_deployment.lower()
                    )
                    for item in matching_children
                ):
                    return False
        default_workspace_name, default_app_insights_name = monitoring_names(args.account)
        tagged_resources = (
            (
                "microsoft.insights/components",
                args.application_insights_name or default_app_insights_name,
                args.reuse_application_insights,
            ),
            (
                "microsoft.operationalinsights/workspaces",
                args.log_analytics_workspace_name or default_workspace_name,
                args.reuse_log_analytics_workspace,
            ),
            (
                "microsoft.search/searchservices",
                args.search_service_name or search_name(args.account),
                args.reuse_search_service,
            ),
        )
        for resource_type, name, reused in tagged_resources:
            matches = [
                item
                for item in accounts
                if item.get("type", "").lower() == resource_type
                and item.get("name", "").lower() == name.lower()
            ]
            if require_all and len(matches) != 1:
                return False
            if any(
                (item.get("tags") or {}).get("workshop-setup-owner") != owner_token
                and not reused
                for item in matches
            ):
                return False
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def monitoring_connection_is_safe(
    args: argparse.Namespace, owner_token: str, app_insights_id: str
) -> bool:
    project_list = subprocess.run(
        [
            AZ,
            "cognitiveservices",
            "account",
            "project",
            "list",
            "--name",
            args.account,
            "--resource-group",
            foundry_resource_group(args),
            "--subscription",
            args.subscription,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if project_list.returncode:
        print("The Foundry project could not be checked for an existing monitoring connection.")
        return False
    try:
        projects = json.loads(project_list.stdout)
    except ValueError:
        print("The Foundry project list could not be interpreted.")
        return False
    if not isinstance(projects, list):
        print("The Foundry project list could not be interpreted.")
        return False
    if not any(
        item.get("name", "").split("/")[-1].lower() == args.project.lower()
        for item in projects
    ):
        return True
    connections = subprocess.run(
        [
            AZ,
            "cognitiveservices",
            "account",
            "project",
            "connection",
            "list",
            "--name",
            args.account,
            "--project-name",
            args.project,
            "--resource-group",
            args.resource_group,
            "--category",
            "AppInsights",
            "--subscription",
            args.subscription,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if connections.returncode:
        print("Existing project connections could not be checked; no changes were made.")
        return False
    try:
        items = json.loads(connections.stdout)
    except ValueError:
        print("Existing project connections could not be interpreted.")
        return False
    if not isinstance(items, list):
        print("Existing project connections could not be interpreted.")
        return False
    app_insights = [
        item
        for item in items
        if (
            (item.get("properties") or {}).get("category", item.get("category"))
            == "AppInsights"
        )
    ]
    if not app_insights:
        return True
    if len(app_insights) == 1:
        item = app_insights[0]
        properties = item.get("properties") or {}
        if not isinstance(properties, dict):
            properties = {}
        metadata = properties.get("metadata") or {}
        if not isinstance(metadata, dict):
            metadata = {}
        if (
            item.get("name") == "workshop-monitoring"
            and properties.get("target", "").lower() == app_insights_id.lower()
            and properties.get("authType") == "ProjectManagedIdentity"
            and (
                next(
                    (
                        value
                        for key, value in metadata.items()
                        if key.lower() == "workshopsetupowner"
                    ),
                    None,
                )
                == owner_token
                or getattr(args, "reuse_application_insights", False)
            )
        ):
            return True
    print(
        "The project already has a conflicting Application Insights connection. "
        "This shared setting was not changed; resolve the conflict before retrying."
    )
    return False


def has_role_assignment(
    args: argparse.Namespace, principal_id: str, role_id: str, scope: str
) -> bool | None:
    return shared_has_role_assignment(
        args.subscription, principal_id, role_id, scope
    )


def verify_monitoring(
    args: argparse.Namespace,
    owner_token: str,
    expected_workspace: str,
    expected_app_insights: str,
    state: dict,
    state_file: Path,
    run_id: str,
    create_missing_roles: bool = True,
) -> bool:
    settings = {
        name: get_setting(name, args.environment)
        for name in (
            "FOUNDRY_PROJECT_ENDPOINT",
            "FOUNDRY_MODEL",
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID",
            "AZURE_APPLICATION_INSIGHTS_RESOURCE_ID",
            "AZURE_APPLICATION_INSIGHTS_APP_ID",
            "AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID",
            "AZURE_MONITORING_CONNECTION_ID",
        )
    }
    ready = all(settings.values())
    for name, value in settings.items():
        print(f"{name}: {'set' if value else 'missing'}")
    if not ready:
        return False
    expected_app_insights_id = getattr(args, "application_insights_id", None) or (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.Insights/components/"
        f"{getattr(args, 'application_insights_name', None) or expected_app_insights}"
    )
    expected_workspace_id = getattr(args, "log_analytics_workspace_id", None) or (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.OperationalInsights/workspaces/"
        f"{getattr(args, 'log_analytics_workspace_name', None) or expected_workspace}"
    )
    expected_connection_id = (
        f"{foundry_account_id(args)}/projects/{args.project}/"
        "connections/workshop-monitoring"
    )
    expected_resources = (
        (
            settings["AZURE_APPLICATION_INSIGHTS_RESOURCE_ID"],
            expected_app_insights_id,
        ),
        (
            settings["AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID"],
            expected_workspace_id,
        ),
        (settings["AZURE_MONITORING_CONNECTION_ID"], expected_connection_id),
    )
    if any(
        not actual or actual.rstrip("/").lower() != expected_id.rstrip("/").lower()
        for actual, expected_id in expected_resources
    ):
        print("Provisioned resource identifiers do not match the reviewed setup.")
        return False

    project_identity = settings["AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID"]
    app_insights_id = settings["AZURE_APPLICATION_INSIGHTS_RESOURCE_ID"]
    workspace_id = settings["AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID"]
    connection_id = settings["AZURE_MONITORING_CONNECTION_ID"]
    workspace = subprocess.run(
        [
            AZ,
            "resource",
            "show",
            "--ids",
            workspace_id,
            "--api-version",
            "2023-09-01",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    # In resource-context mode, Log Analytics Reader on Application Insights
    # reads traces, so the learner needs no role on the whole workspace. If the
    # workspace can't be read, its mode is unknown, so no workspace grant is made.
    workspace_mode_known = False
    resource_context = False
    if not workspace.returncode:
        try:
            workspace_features = (
                (json.loads(workspace.stdout).get("properties") or {}).get("features")
                or {}
            )
            resource_context = (
                value_case_insensitive(
                    workspace_features, "enableLogAccessUsingOnlyResourcePermissions"
                )
                is True
            )
            workspace_mode_known = True
        except (ValueError, AttributeError):
            pass
    if not workspace_mode_known:
        print("The Log Analytics workspace access mode could not be verified.")
        ready = False
    user = subprocess.run(
        [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    if user.returncode or not user.stdout.strip():
        print("Could not resolve the signed-in learner identity for Log Analytics Reader.")
        ready = False
    else:
        try:
            UUID(project_identity)
            UUID(user.stdout.strip())
        except ValueError:
            print("A project or learner identity could not be verified.")
            return False
        assignments = [
            (
                project_identity,
                "ServicePrincipal",
                "Monitoring Metrics Publisher",
                "3913510d-42f4-4e42-8a64-420c390055eb",
                app_insights_id,
            ),
            (
                user.stdout.strip(),
                "User",
                "Log Analytics Reader",
                "73c42c96-874c-492b-b04d-ab87d138a893",
                app_insights_id,
            ),
            (
                user.stdout.strip(),
                "User",
                "Monitoring Metrics Publisher",
                "3913510d-42f4-4e42-8a64-420c390055eb",
                app_insights_id,
            ),
        ]
        if workspace_mode_known and not resource_context:
            assignments.append(
                (
                    user.stdout.strip(),
                    "User",
                    "Log Analytics Reader",
                    "73c42c96-874c-492b-b04d-ab87d138a893",
                    workspace_id,
                )
            )
        for principal, kind, role, role_id, scope in assignments:
            if not ensure_role_assignment(
                args,
                principal,
                kind,
                role,
                role_id,
                scope,
                state,
                state_file,
                run_id,
                create_missing=create_missing_roles,
            ):
                ready = False

    connection = subprocess.run(
        [
            AZ,
            "resource",
            "show",
            "--ids",
            connection_id,
            "--api-version",
            "2025-09-01",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if connection.returncode:
        print("Application Insights project connection could not be verified.")
        return False
    try:
        properties = json.loads(connection.stdout).get("properties", {})
    except (ValueError, AttributeError):
        properties = {}
    metadata = properties.get("metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}
    metadata_owner = next(
        (value for key, value in metadata.items() if key.lower() == "workshopsetupowner"),
        None,
    )
    connected = (
        properties.get("category") == "AppInsights"
        and properties.get("target", "").lower() == app_insights_id.lower()
        and properties.get("authType") == "ProjectManagedIdentity"
        and (
            metadata_owner == owner_token
            or getattr(args, "reuse_application_insights", False)
        )
    )
    print(f"Application Insights connection: {'ready' if connected else 'not ready'}")

    app_insights = subprocess.run(
        [
            AZ,
            "resource",
            "show",
            "--ids",
            app_insights_id,
            "--api-version",
            "2020-02-02",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        app_resource = json.loads(app_insights.stdout)
        workspace_resource = json.loads(workspace.stdout)
        app_properties = app_resource.get("properties") or {}
        workspace_properties = workspace_resource.get("properties") or {}
        workspace_sku = workspace_properties.get("sku") or {}
        app_ready = (
            not app_insights.returncode
            and app_resource.get("id", "").lower() == app_insights_id.lower()
            and (
                (app_resource.get("tags") or {}).get("workshop-setup-owner")
                == owner_token
                or getattr(args, "reuse_application_insights", False)
            )
            and value_case_insensitive(app_properties, "WorkspaceResourceId").lower()
            == workspace_id.lower()
            and value_case_insensitive(app_properties, "DisableLocalAuth") is True
            and value_case_insensitive(app_properties, "AppId").lower()
            == settings["AZURE_APPLICATION_INSIGHTS_APP_ID"].lower()
        )
        workspace_ready = (
            not workspace.returncode
            and workspace_resource.get("id", "").lower() == workspace_id.lower()
            and (
                (workspace_resource.get("tags") or {}).get("workshop-setup-owner")
                == owner_token
                or getattr(args, "reuse_log_analytics_workspace", False)
            )
            and value_case_insensitive(workspace_sku, "name") == "PerGB2018"
            and value_case_insensitive(workspace_properties, "retentionInDays") == 30
        )
    except (ValueError, AttributeError):
        app_ready = False
        workspace_ready = False
    print(f"Application Insights resource: {'ready' if app_ready else 'not ready'}")
    print(f"Log Analytics workspace: {'ready' if workspace_ready else 'not ready'}")
    return ready and connected and app_ready and workspace_ready


def verify_knowledge(
    args: argparse.Namespace,
    owner_token: str,
    state: dict,
    state_file: Path,
    run_id: str,
    create_missing_roles: bool = True,
) -> bool:
    settings = {
        name: get_setting(name, args.environment)
        for name in (
            "FOUNDRY_PROJECT_ENDPOINT",
            "AZURE_AI_PROJECT_ID",
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID",
            "AZURE_AI_SEARCH_SERVICE_ID",
            "AZURE_AI_SEARCH_ENDPOINT",
            "AZURE_AI_SEARCH_PRINCIPAL_ID",
            "AZURE_AI_EMBEDDING_DEPLOYMENT",
        )
    }
    for name in (
        "AZURE_AI_PROJECT_ID",
        "AZURE_AI_SEARCH_SERVICE_ID",
        "AZURE_AI_SEARCH_ENDPOINT",
        "AZURE_AI_SEARCH_PRINCIPAL_ID",
        "AZURE_AI_EMBEDDING_DEPLOYMENT",
    ):
        print(f"{name}: {'set' if settings[name] else 'missing'}")
    if not all(settings.values()):
        return False
    group_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    )
    account_id = foundry_account_id(args)
    project_id = f"{account_id}/projects/{args.project}"
    service = getattr(args, "search_service_name", None) or search_name(args.account)
    search_id = getattr(args, "search_service_id", None) or (
        f"{group_id}/providers/Microsoft.Search/searchServices/{service}"
    )
    endpoint = getattr(args, "search_endpoint", None) or (
        f"https://{service}.search.windows.net"
    )
    if any(
        actual.rstrip("/").lower() != expected.lower()
        for actual, expected in (
            (settings["AZURE_AI_PROJECT_ID"], project_id),
            (settings["AZURE_AI_SEARCH_SERVICE_ID"], search_id),
            (settings["AZURE_AI_SEARCH_ENDPOINT"], endpoint),
            (
                settings["AZURE_AI_EMBEDDING_DEPLOYMENT"],
                getattr(args, "embedding_deployment", args.embedding_model),
            ),
        )
    ):
        print("Provisioned knowledge identifiers do not match the reviewed setup.")
        return False
    search_identity = settings["AZURE_AI_SEARCH_PRINCIPAL_ID"]
    project_identity = settings["AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID"]

    search = az_json(
        "resource", "show", "--ids", search_id, "--api-version", SEARCH_API_VERSION
    )
    try:
        search_properties = search.get("properties") or {}
        search_ready = (
            search.get("id", "").lower() == search_id.lower()
            and (
                (search.get("tags") or {}).get("workshop-setup-owner") == owner_token
                or getattr(args, "reuse_search_service", False)
            )
            and (search.get("sku") or {}).get("name", "").lower() == "basic"
            and value_case_insensitive(search_properties, "disableLocalAuth") is True
            and (search.get("identity") or {}).get("principalId", "").lower()
            == search_identity.lower()
        )
    except AttributeError:
        search_ready = False
    print(f"Azure AI Search service: {'ready' if search_ready else 'not ready'}")

    deployment = az_json(
        "resource",
        "show",
        "--ids",
        f"{account_id}/deployments/"
        f"{getattr(args, 'embedding_deployment', args.embedding_model)}",
        "--api-version",
        DEPLOYMENT_API_VERSION,
    )
    try:
        deployment_properties = deployment.get("properties") or {}
        model = deployment_properties.get("model") or {}
        deployment_ready = (
            (
                (deployment.get("tags") or {}).get("workshop-setup-owner")
                == owner_token
                or getattr(args, "reuse_embedding_deployment", False)
            )
            and deployment_properties.get("provisioningState") == "Succeeded"
            and model.get("name") == args.embedding_model
            and model.get("version") == args.embedding_model_version
        )
    except AttributeError:
        deployment_ready = False
    print(f"Embedding deployment: {'ready' if deployment_ready else 'not ready'}")
    if not (search_ready and deployment_ready):
        return False

    user = subprocess.run(
        [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    learner = user.stdout.strip()
    try:
        UUID(learner)
        UUID(search_identity)
        UUID(project_identity)
    except ValueError:
        print("A learner, project, or Search identity could not be verified.")
        return False
    grants = (
        (learner, "User", "Search Service Contributor",
         "7ca78c08-252a-4471-8644-bb5ff32d4ba0", search_id),
        (learner, "User", "Search Index Data Contributor",
         "8ebe5a00-799e-43f5-93ac-243d3dce84a7", search_id),
        (learner, "User", "Search Index Data Reader",
         "1407120a-92aa-4202-b7e9-c0e197c71c8f", search_id),
        (project_identity, "ServicePrincipal", "Search Index Data Reader",
         "1407120a-92aa-4202-b7e9-c0e197c71c8f", search_id),
        (search_identity, "ServicePrincipal", "Cognitive Services OpenAI User",
         "5e0bd9bd-7b93-4f28-af87-19fc36ad61bd", account_id),
        (learner, "User", "Cognitive Services OpenAI User",
         "5e0bd9bd-7b93-4f28-af87-19fc36ad61bd", project_id),
    )
    grants_ready = True
    for principal, kind, role, role_id, scope in grants:
        if not ensure_role_assignment(
            args, principal, kind, role, role_id, scope, state, state_file, run_id,
            create_missing=create_missing_roles,
        ):
            grants_ready = False
    if not grants_ready:
        print("Search data access: not verified")
        print("Embedding access: not verified")
        return False

    project_url = urlsplit(settings["FOUNDRY_PROJECT_ENDPOINT"])
    project_host = f"{project_url.scheme}://{project_url.netloc}"
    checks = {
        "Search data access": lambda: isinstance(
            (
                az_rest(
                    "get",
                    f"{endpoint}/indexes?api-version=2025-09-01",
                    resource="https://search.azure.com",
                )
                or {}
            ).get("value"),
            list,
        ),
        "Embedding access": lambda: bool(
            (
                az_rest(
                    "post",
                    # The OpenAI v1 route is on the account host, not the project path.
                    f"{project_host}/openai/v1/embeddings",
                    resource="https://ai.azure.com",
                    body={
                        "model": args.embedding_model,
                        "input": "workshop setup access check",
                    },
                )
                or {}
            ).get("data")
        ),
    }
    return run_access_checks(checks)


def run_access_checks(checks: dict) -> bool:
    passed = set()
    for attempt in range(ACCESS_ATTEMPTS):
        for label, check in checks.items():
            if label not in passed and check():
                passed.add(label)
        if len(passed) == len(checks) or attempt == ACCESS_ATTEMPTS - 1:
            break
        if attempt == 0:
            print(
                "Waiting for new role assignments to take effect (up to "
                f"{ACCESS_ATTEMPTS * ACCESS_WAIT_SECONDS // 60} minutes)..."
            )
        time.sleep(ACCESS_WAIT_SECONDS)
    for label in checks:
        print(f"{label}: {'ready' if label in passed else 'not ready'}")
    return len(passed) == len(checks)


def upload_policy_document(endpoint: str, path: Path) -> bool:
    token = subprocess.run(
        [AZ, "account", "get-access-token", "--resource", "https://search.azure.com",
         "--query", "accessToken", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    if token.returncode or not token.stdout.strip():
        return False
    boundary = uuid4().hex
    body = b"".join(
        (
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="metadata"\r\n',
            b"Content-Type: application/json\r\n\r\n",
            json.dumps({"fileName": path.name}).encode(),
            f"\r\n--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="content"; filename="{path.name}"\r\n'.encode(),
            b"Content-Type: application/pdf\r\n\r\n",
            path.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode(),
        )
    )
    request = urllib.request.Request(
        f"{endpoint}/knowledgesources('{KNOWLEDGE_SOURCE}')/files"
        f"?api-version={KNOWLEDGE_API_VERSION}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token.stdout.strip()}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    # A new knowledge source can reject uploads for a short time, and a small
    # embedding deployment can hit its per-minute limit, so retry.
    for attempt in range(UPLOAD_ATTEMPTS):
        wait = UPLOAD_RETRY_SECONDS
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return 200 <= response.status < 300
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}: {error.read().decode(errors='replace')[:300]}"
            if error.code == 429:
                wait = RATE_LIMIT_RETRY_SECONDS
                print(f"Policy document {path.name}: embedding rate limit, retrying in {wait}s")
        except (urllib.error.URLError, OSError) as error:
            reason = str(error)
        if attempt < UPLOAD_ATTEMPTS - 1:
            time.sleep(wait)
    print(f"Policy document {path.name}: {reason}")
    return False


def ensure_policy_knowledge_base(args: argparse.Namespace, endpoint: str) -> bool:
    """Create the Lab 03 policy knowledge base; safe to run again."""
    endpoint = endpoint.rstrip("/")
    resource_uri = f"https://{args.account}.openai.azure.com"
    # Slash-form paths avoid az.cmd misparsing parenthesized OData URLs on Windows.
    source_url = (
        f"{endpoint}/knowledgesources/{KNOWLEDGE_SOURCE}"
        f"?api-version={KNOWLEDGE_API_VERSION}"
    )
    source = az_rest(
        "put",
        source_url,
        resource="https://search.azure.com",
        headers=["Prefer=return=representation"],
        report_error=True,
        body={
            "name": KNOWLEDGE_SOURCE,
            "kind": "file",
            "description": "Street Archive customer return and refund documents.",
            "fileParameters": {
                "ingestionParameters": {
                    "embeddingModel": {
                        "kind": "azureOpenAI",
                        "azureOpenAIParameters": {
                            "resourceUri": resource_uri,
                            "deploymentId": getattr(
                                args, "embedding_deployment", args.embedding_model
                            ),
                            "modelName": args.embedding_model,
                        },
                    },
                    "contentExtractionMode": "minimal",
                }
            },
        },
    )
    print(f"Policy knowledge source: {'ready' if source else 'not ready'}")
    if not source:
        return False

    listing = az_rest(
        "get",
        f"{endpoint}/knowledgesources/{KNOWLEDGE_SOURCE}/files"
        f"?api-version={KNOWLEDGE_API_VERSION}",
        resource="https://search.azure.com",
        report_error=True,
    )
    if not isinstance(listing, dict) or not isinstance(listing.get("value"), list):
        print("Policy documents: not verified")
        return False
    uploaded = {item.get("fileName") for item in listing["value"]}
    documents = sorted(POLICY_DOCUMENTS.glob("*.pdf"))
    missing = [path for path in documents if path.name not in uploaded]
    for path in missing:
        if not upload_policy_document(endpoint, path):
            print(f"Policy document {path.name}: upload failed")
            return False
    print(
        f"Policy documents: {len(documents)} ready"
        + (f" ({len(missing)} uploaded)" if missing else "")
    )

    base = az_rest(
        "put",
        f"{endpoint}/knowledgebases/{KNOWLEDGE_BASE}"
        f"?api-version={KNOWLEDGE_API_VERSION}",
        resource="https://search.azure.com",
        headers=["Prefer=return=representation"],
        report_error=True,
        body={
            "name": KNOWLEDGE_BASE,
            "description": "Answers customer questions about returns and refunds.",
            "knowledgeSources": [{"name": KNOWLEDGE_SOURCE}],
            "models": [
                {
                    "kind": "azureOpenAI",
                    "azureOpenAIParameters": {
                        "resourceUri": resource_uri,
                        "deploymentId": args.model_deployment,
                        "modelName": args.model,
                    },
                }
            ],
            "outputMode": "answerSynthesis",
            "retrievalReasoningEffort": {"kind": "low"},
            "answerInstructions": ANSWER_INSTRUCTIONS,
        },
    )
    print(f"Policy knowledge base: {'ready' if base else 'not ready'}")
    return bool(base)


def ensure_memory_store(
    args: argparse.Namespace, project_endpoint: str, embedding_deployment: str
) -> bool:
    """Create the Lab 04 memory store; safe to run again."""
    stores = f"{project_endpoint.rstrip('/')}/memory_stores"
    try:
        token = subprocess.run(
            [AZ, "account", "get-access-token", "--resource", "https://ai.azure.com",
             "--query", "accessToken", "--output", "tsv"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        print("Memory store: Azure CLI could not be started. Check that az is installed.")
        return False
    if token.returncode or not token.stdout.strip():
        print("Memory store: Azure authentication failed. Run az login and try again.")
        return False

    def request(method: str, url: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            method=method,
            headers={
                "Authorization": f"Bearer {token.stdout.strip()}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.load(response)
        if not isinstance(result, dict) or result.get("name") != MEMORY_STORE:
            raise ValueError("Unexpected memory store response.")
        return result

    def report_http_error(action: str, error: urllib.error.HTTPError, details: dict) -> None:
        code = details.get("code")
        message = details.get("message")
        suffix = (
            f" ({code})"
            if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", code)
            else ""
        )
        print(f"Memory store {action} failed: HTTP {error.code}{suffix}.")
        # Service errors can echo request data; only show plain text without
        # credentials, URLs, or token-shaped strings.
        if isinstance(message, str):
            message = message.replace(args.model_deployment, "[chat deployment]")
            message = message.replace(embedding_deployment, "[embedding deployment]")
        if (
            isinstance(message, str)
            and re.fullmatch(r"[\w\s,.'():\[\]\-]{1,500}", message)
            and not re.search(
                r"secret|token|password|credential|connection.?string|authorization|api.?key|"
                r"[A-Za-z0-9_-]{40,}",
                message,
                re.IGNORECASE,
            )
        ):
            print(f"Service message: {message}")
        elif message:
            print("Service message withheld because it may contain sensitive information.")
        if error.code == 401:
            print("Check Azure sign-in and run az login if needed.")
        elif error.code == 403:
            print("Check the Foundry project permissions for the signed-in identity.")

    def error_details(error: urllib.error.HTTPError) -> dict:
        try:
            body = json.loads(error.read(4096))
        except (ValueError, UnicodeDecodeError):
            return {}
        finally:
            error.close()
        details = body.get("error") if isinstance(body, dict) else None
        return details if isinstance(details, dict) else {}

    try:
        try:
            store = request("GET", f"{stores}/{MEMORY_STORE}?api-version={MEMORY_API_VERSION}")
            print("Memory store already exists; its settings were not changed.")
            definition = store.get("definition")
            options = definition.get("options") if isinstance(definition, dict) else None
            expected_options = {
                "user_profile_enabled": True,
                "chat_summary_enabled": True,
                "procedural_memory_enabled": False,
                "default_ttl_seconds": 2592000,
                "user_profile_details": MEMORY_PROFILE_DETAILS,
            }
            if (
                not isinstance(definition, dict)
                or not isinstance(options, dict)
                or any(options.get(key) != value for key, value in expected_options.items())
            ):
                print("Memory store options differ from this lab. Review the existing store before proceeding.")
                return False
            print("Memory store keeps its original chat and embedding deployments.")
        except urllib.error.HTTPError as error:
            details = error_details(error)
            code = details.get("code")
            if error.code != 404 or not isinstance(code, str) or code.lower() not in (
                "not_found", "resourcenotfound", "memorystorenotfound",
            ):
                report_http_error("lookup", error, details)
                return False
            body = {
                "name": MEMORY_STORE,
                "description": "Remembers each shopper's preferences and past conversations.",
                "definition": {
                    "kind": "default",
                    "chat_model": args.model_deployment,
                    "embedding_model": embedding_deployment,
                    "options": {
                        "user_profile_enabled": True,
                        "chat_summary_enabled": True,
                        "procedural_memory_enabled": False,
                        "default_ttl_seconds": 2592000,
                        "user_profile_details": MEMORY_PROFILE_DETAILS,
                    },
                },
            }
            try:
                request("POST", f"{stores}?api-version={MEMORY_API_VERSION}", body)
            except urllib.error.HTTPError as create_error:
                report_http_error("creation", create_error, error_details(create_error))
                return False
            print("Memory store created.")
    except (urllib.error.URLError, OSError) as error:
        print(f"Memory store request failed: {type(error).__name__}. Check network access and try again.")
        return False
    except (ValueError, UnicodeDecodeError):
        print("Memory store request failed: the service returned an unexpected response.")
        return False
    print("Memory store: ready")
    return True


def verify_evaluation(
    args: argparse.Namespace,
    state: dict,
    state_file: Path,
    run_id: str,
    create_missing_roles: bool = True,
) -> bool:
    settings = {
        name: get_setting(name, args.environment)
        for name in (
            "FOUNDRY_PROJECT_ENDPOINT",
            "FOUNDRY_MODEL",
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID",
        )
    }
    if not all(settings.values()) or settings["FOUNDRY_MODEL"] != args.model_deployment:
        print("Evaluation settings are missing or do not match the reviewed setup.")
        return False
    account_id = foundry_account_id(args)
    deployment = az_json(
        "resource",
        "show",
        "--ids",
        f"{account_id}/deployments/{args.model_deployment}",
        "--api-version",
        DEPLOYMENT_API_VERSION,
    )
    try:
        properties = deployment.get("properties") or {}
        judge_ready = (
            properties.get("provisioningState") == "Succeeded"
            and (properties.get("model") or {}).get("name") == args.model
            and (properties.get("model") or {}).get("version") == args.model_version
            and (properties.get("model") or {}).get("version") == args.model_version
        )
    except AttributeError:
        judge_ready = False
    print(f"Judge model deployment: {'ready' if judge_ready else 'not ready'}")
    if not judge_ready:
        return False

    user = subprocess.run(
        [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    learner = user.stdout.strip()
    project_identity = settings["AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID"]
    try:
        UUID(learner)
        UUID(project_identity)
    except ValueError:
        print("A learner or project identity could not be verified.")
        return False
    # Evaluations call model deployments, which needs Foundry User on the account.
    grants_ready = True
    for principal, kind in ((learner, "User"), (project_identity, "ServicePrincipal")):
        if not ensure_role_assignment(
            args, principal, kind, "Foundry User", FOUNDRY_USER_ROLE_ID,
            account_id, state, state_file, run_id,
            create_missing=create_missing_roles,
        ):
            grants_ready = False
    if not grants_ready:
        print("Judge model access: not verified")
        print("Evaluation list access: not verified")
        print("Evaluation creation and runs: unverified")
        return False

    project_endpoint = settings["FOUNDRY_PROJECT_ENDPOINT"].rstrip("/")
    project_url = urlsplit(project_endpoint)
    project_host = f"{project_url.scheme}://{project_url.netloc}"
    checks = {
        "Judge model access": lambda: bool(
            (
                az_rest(
                    "post",
                    f"{project_host}/openai/v1/chat/completions",
                    resource="https://ai.azure.com",
                    body={
                        "model": args.model_deployment,
                        "messages": [{"role": "user", "content": "Reply OK"}],
                        "max_completion_tokens": 16,
                    },
                )
                or {}
            ).get("choices")
        ),
        "Evaluation list access": lambda: isinstance(
            (
                az_rest(
                    "get",
                    f"{project_endpoint}/openai/v1/evals?limit=1",
                    resource="https://ai.azure.com",
                )
                or {}
            ).get("data"),
            list,
        ),
    }
    ready = run_access_checks(checks)
    # Setup never creates an evaluation, so creation and runs stay unverified.
    print("Evaluation creation and runs: unverified")
    return ready


def verify_agent_deployment_access(
    args: argparse.Namespace,
    state: dict,
    state_file: Path,
    run_id: str,
    create_missing_roles: bool = True,
) -> bool:
    """Check the role that deploying the hosted agent from source needs."""
    user = subprocess.run(
        [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"],
        capture_output=True,
        text=True,
        check=False,
    )
    learner = user.stdout.strip()
    try:
        UUID(learner)
    except ValueError:
        print("The learner identity could not be verified.")
        return False
    ready = ensure_role_assignment(
        args,
        learner,
        "User",
        "Foundry Project Manager",
        FOUNDRY_PROJECT_MANAGER_ROLE_ID,
        f"{foundry_account_id(args)}/projects/{args.project}",
        state,
        state_file,
        run_id,
        create_missing=create_missing_roles,
    )
    print(f"Agent deployment access: {'ready' if ready else 'not ready'}")
    return ready


def search_has_no_assets(args: argparse.Namespace) -> bool:
    group_id = f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    service = getattr(args, "search_service_name", None) or search_name(args.account)
    resource_id = getattr(args, "search_service_id", None) or (
        f"{group_id}/providers/Microsoft.Search/searchServices/{service}"
    )
    result = subprocess.run(
        [
            AZ,
            "resource",
            "show",
            "--ids",
            resource_id,
            "--api-version",
            SEARCH_API_VERSION,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        return "notfound" in result.stderr.lower()
    endpoint = getattr(args, "search_endpoint", None) or (
        f"https://{service}.search.windows.net"
    )
    for collection in (
        "indexes",
        "indexers",
        "datasources",
        "skillsets",
        "synonymmaps",
        "aliases",
        "knowledgebases",
        "knowledgesources",
    ):
        response = az_rest(
            "get",
            f"{endpoint}/{collection}?api-version=2026-10-01",
            resource="https://search.azure.com",
        )
        if (
            not isinstance(response, dict)
            or response.get("value") != []
            or response.get("@odata.nextLink")
        ):
            return False
    return True


def project_has_no_assets(
    args: argparse.Namespace, owner_token: str, run_id: str
) -> bool:
    connections = az_json(
        "cognitiveservices",
        "account",
        "project",
        "connection",
        "list",
        "--name",
        args.account,
        "--project-name",
        args.project,
        "--resource-group",
        foundry_resource_group(args),
        "--subscription",
        args.subscription,
        "--query",
        "[].{name:name,properties:{category:properties.category,target:properties.target,"
        "metadata:{WorkshopSetupOwner:properties.metadata.WorkshopSetupOwner,"
        "WorkshopSetupRun:properties.metadata.WorkshopSetupRun}}}",
    )
    if not isinstance(connections, list) or len(connections) > 1:
        return False
    app_insights = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.Insights/components/"
        f"{args.application_insights_name or monitoring_names(args.account)[1]}"
    ).lower()
    for connection in connections:
        if not isinstance(connection, dict):
            return False
        properties = connection.get("properties") or {}
        if not isinstance(properties, dict):
            return False
        metadata = properties.get("metadata") or {}
        if not isinstance(metadata, dict):
            return False
        name = connection.get("name")
        target = properties.get("target")
        if (
            not isinstance(name, str)
            or name.split("/")[-1].lower() != "workshop-monitoring"
            or properties.get("category") != "AppInsights"
            or not isinstance(target, str)
            or target.lower() != app_insights
            or value_case_insensitive(metadata, "WorkshopSetupOwner") != owner_token
            or value_case_insensitive(metadata, "WorkshopSetupRun") != run_id
        ):
            return False

    endpoint = get_setting("FOUNDRY_PROJECT_ENDPOINT", args.environment)
    if not endpoint:
        return False
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != f"{args.account.lower()}.services.ai.azure.com"
        or parsed.path.rstrip("/").lower() != f"/api/projects/{args.project.lower()}"
        or parsed.query
        or parsed.fragment
    ):
        return False
    for path in (
        "agents?api-version=v1",
        "datasets?api-version=v1",
        "evaluationrules?api-version=v1",
        "evaluators?api-version=v1&type=custom",
        "indexes?api-version=v1",
        "memory_stores?api-version=v1",
        "openai/v1/conversations",
        "openai/v1/evals",
        "openai/v1/responses",
        "redTeams/runs?api-version=v1",
        "schedules?api-version=v1",
    ):
        feature = (
            "MemoryStores=V1Preview" if path.startswith("memory_stores") else
            "Evaluations=V1Preview" if path.startswith("evaluators") else
            "RedTeams=V1Preview" if path.startswith("redTeams") else
            "Schedules=V1Preview" if path.startswith("schedules") else None
        )
        response = az_rest(
            "get",
            f"{endpoint.rstrip('/')}/{path}",
            resource="https://ai.azure.com",
            headers=[f"Foundry-Features={feature}"] if feature else None,
        )
        if not isinstance(response, dict):
            return False
        items = response.get("data", response.get("value"))
        if (
            items != []
            or response.get("has_more")
            or response.get("nextLink")
            or response.get("@odata.nextLink")
        ):
            return False
    return True


def rollback_run(
    args: argparse.Namespace,
    state: dict,
    state_file: Path,
    run_id: str,
    preexisting: set[str],
) -> None:
    print(
        "Pause changes to resources and assets during rollback; "
        "verification and deletion are not atomic."
    )
    try:
        approval = input(
            "Roll back the monitoring and knowledge resources and role assignments "
            "created by this run? The foundation is kept. [y/N] "
        ).strip().lower()
    except EOFError:
        approval = ""
    if approval not in ("y", "yes"):
        print("Run-created resources are retained; they may incur ongoing costs.")
        return

    project_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.CognitiveServices/accounts/{args.account}/projects/{args.project}"
    ).lower()
    if args.reuse_foundry_project or project_id in preexisting:
        print(
            "The Foundry project existed before this run or was reused; its "
            "dependencies cannot be fully verified, so rollback stopped."
        )
        return
    if not search_has_no_assets(args):
        print(
            "Search assets exist or could not be verified; rollback stopped and "
            "resources and grants were retained."
        )
        return
    if not project_has_no_assets(args, state["owner_token"], run_id):
        print(
            "Foundry project assets exist or could not be verified; rollback stopped "
            "and resources and grants were retained."
        )
        return

    failed = False
    retained_assignments = []
    for assignment in state.get("role_assignments", []):
        if assignment.get("run_id") != run_id:
            continue
        result = subprocess.run(
            [
                AZ,
                "role",
                "assignment",
                "list",
                "--scope",
                assignment["scope"],
                "--subscription",
                args.subscription,
                "--output",
                "json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            assignments = json.loads(result.stdout)
        except ValueError:
            assignments = []
        matching = (
            next(
                (
                    item
                    for item in assignments
                    if item.get("id", "").lower() == assignment["id"].lower()
                ),
                None,
            )
            if isinstance(assignments, list)
            else None
        )
        if matching is None:
            print("A run-created role assignment could not be verified and was retained.")
            failed = True
            retained_assignments.append(assignment)
            continue
        role_id = matching.get("roleDefinitionId", "").rstrip("/").split("/")[-1]
        if (
            result.returncode
            or matching.get("principalId", "").lower()
            != assignment.get("principal_id", "").lower()
            or role_id.lower() != assignment.get("role_id", "").lower()
            or matching.get("scope", "").lower() != assignment.get("scope", "").lower()
        ):
            print("A run-created role assignment could not be verified and was retained.")
            failed = True
            retained_assignments.append(assignment)
            continue
        result = subprocess.run(
            [
                AZ,
                "role",
                "assignment",
                "delete",
                "--ids",
                assignment["id"],
                "--subscription",
                args.subscription,
                "--output",
                "none",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            print("A run-created role assignment could not be removed.")
            failed = True
            retained_assignments.append(assignment)

    group_id = f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    account_id = foundry_account_id(args)
    workspace_name, app_insights_name = monitoring_names(args.account)
    workspace_name = args.log_analytics_workspace_name or workspace_name
    app_insights_name = args.application_insights_name or app_insights_name
    resources = (
        (
            f"{account_id}/projects/{args.project}/connections/workshop-monitoring",
            "2025-09-01",
            "monitoring connection",
        ),
        (
            f"{account_id}/deployments/{args.embedding_deployment}",
            DEPLOYMENT_API_VERSION,
            "embedding deployment",
        ),
        (
            f"{group_id}/providers/Microsoft.Search/searchServices/"
            f"{args.search_service_name}",
            SEARCH_API_VERSION,
            "Azure AI Search service",
        ),
        (
            f"{group_id}/providers/Microsoft.Insights/components/{app_insights_name}",
            "2020-02-02",
            "Application Insights resource",
        ),
        (
            f"{group_id}/providers/Microsoft.OperationalInsights/workspaces/"
            f"{workspace_name}",
            "2023-09-01",
            "Log Analytics workspace",
        ),
    )
    for resource_id, api_version, label in resources:
        # Templates rewrite run tags on existing resources, so existence before the
        # run, not the tag alone, decides what this run created.
        if resource_id.lower() in preexisting:
            continue
        shown = subprocess.run(
            [
                AZ,
                "resource",
                "show",
                "--ids",
                resource_id,
                "--api-version",
                api_version,
                "--output",
                "json",
            ],
            capture_output=True,
            text=True,
        )
        if shown.returncode != 0 and "NotFound" in shown.stderr:
            continue
        try:
            resource = json.loads(shown.stdout) if shown.returncode == 0 else None
        except json.JSONDecodeError:
            resource = None
        if not isinstance(resource, dict):
            print(f"A {label} could not be verified and was retained.")
            failed = True
            continue
        if label == "monitoring connection":
            metadata = (resource.get("properties") or {}).get("metadata") or {}
            owner = value_case_insensitive(metadata, "WorkshopSetupOwner")
            created_run = value_case_insensitive(metadata, "WorkshopSetupRun")
        else:
            tags = resource.get("tags") or {}
            owner = tags.get("workshop-setup-owner")
            created_run = tags.get("workshop-setup-run")
        if owner != state["owner_token"] or created_run != run_id:
            print(f"A {label} could not be verified and was retained.")
            failed = True
            continue
        result = subprocess.run(
            [
                AZ,
                "resource",
                "delete",
                "--ids",
                resource_id,
                "--subscription",
                args.subscription,
                "--output",
                "none",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            print(f"A run-created {label} could not be removed.")
            failed = True

    state["role_assignments"] = [
        item
        for item in state.get("role_assignments", [])
        if item.get("run_id") != run_id
    ] + retained_assignments
    try:
        state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        print("Rollback state could not be updated.")
        failed = True
    if failed:
        print("Some run-created resources may remain and incur ongoing costs.")
    else:
        print("Run-created monitoring and knowledge resources and grants were rolled back.")


def cleanup(environment: str | None) -> int:
    if not environment or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", environment):
        print("Provide the original setup environment with --environment.")
        return 1
    state_file = Path(__file__).resolve().parent / ".azure" / environment / "foundation.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        plan = state["plan"]
        if plan["environment"] != environment or not state["owner_token"] or not state["runs"]:
            raise ValueError
        args = argparse.Namespace(**plan)
        UUID(args.subscription)
        workspace, app_insights = monitoring_names(args.account)
        search_service = getattr(args, "search_service_name", None) or search_name(
            args.account
        )
        workspace = getattr(args, "log_analytics_workspace_name", None) or workspace
        app_insights = getattr(args, "application_insights_name", None) or app_insights
        allowed = {
            ("microsoft.cognitiveservices/accounts", args.account.lower()),
            ("microsoft.search/searchservices", search_service.lower()),
            ("microsoft.insights/components", app_insights.lower()),
            ("microsoft.operationalinsights/workspaces", workspace.lower()),
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("Setup ownership and run provenance could not be verified; cleanup stopped.")
        return 1
    print(
        "Pause changes to resources and assets during cleanup; "
        "verification and deletion are not atomic."
    )
    resources = az_json(
        "resource",
        "list",
        "--resource-group",
        args.resource_group,
        "--subscription",
        args.subscription,
        "--query",
        "[].{name:name,type:type}",
    )
    if not isinstance(resources, list) or any(
        not isinstance(item, dict)
        or (str(item.get("type", "")).lower(), str(item.get("name", "")).lower())
        not in allowed
        for item in resources
    ):
        print("Unauthorized resources may be present or the group could not be verified; cleanup stopped.")
        return 1
    if (
        resources
        and args.reuse_resource_group
        and not getattr(args, "reuse_search_service", False)
        and not state.get("role_assignments")
    ):
        service = search_service
        if len(resources) != 1 or (
            resources[0].get("type", "").lower() != "microsoft.search/searchservices"
            or resources[0].get("name", "").lower() != service
        ):
            print(
                "Foundry project or other resource dependencies cannot be fully "
                "verified; cleanup stopped."
            )
            return 1
        resource_id = (
            f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
            f"/providers/Microsoft.Search/searchServices/{service}"
        )

        def search_is_run_owned_and_empty() -> bool:
            current = az_json(
                "resource", "list", "--resource-group", args.resource_group,
                "--subscription", args.subscription, "--query", "[].{name:name,type:type}",
            )
            if (
                not isinstance(current, list)
                or len(current) != 1
                or not isinstance(current[0], dict)
                or current[0].get("type", "").lower() != "microsoft.search/searchservices"
                or current[0].get("name", "").lower() != service
            ):
                return False
            resource = az_json(
                "resource", "show", "--ids", resource_id,
                "--api-version", SEARCH_API_VERSION,
            )
            if not isinstance(resource, dict):
                return False
            tags = resource.get("tags") or {}
            matching_runs = [
                run for run in state["runs"]
                if isinstance(run, dict)
                and run.get("id") == tags.get("workshop-setup-run")
                and isinstance(run.get("preexisting"), list)
                and resource_id.lower() not in run["preexisting"]
            ]
            return (
                tags.get("workshop-setup-owner") == state["owner_token"]
                and len(matching_runs) == 1
                and search_has_no_assets(args)
            )

        if not search_is_run_owned_and_empty():
            print("Search ownership or dependencies could not be verified; cleanup stopped.")
            return 1
        try:
            approval = input(f"Delete the setup-owned Search service {service}? [y/N] ").strip().lower()
        except EOFError:
            approval = ""
        if approval not in ("y", "yes"):
            print("Cleanup declined; Search and the reused resource group were retained.")
            return 1
        if not search_is_run_owned_and_empty():
            print("Search ownership or dependencies changed; cleanup stopped.")
            return 1
        deleted = subprocess.run(
            [AZ, "resource", "delete", "--ids", resource_id, "--subscription", args.subscription, "--output", "none"],
            capture_output=True,
            text=True,
            check=False,
        )
        if deleted.returncode:
            print("The Search service could not be deleted.")
            return 1
        print("The setup-owned Search service was deleted; the reused resource group was retained.")
        return 0
    if resources or state.get("role_assignments"):
        print(
            "Foundry project or other resource dependencies cannot be fully "
            "verified; cleanup stopped."
        )
        return 1
    if args.reuse_resource_group:
        print("The resource group was reused or its ownership cannot be proven; it is retained.")
        return 1

    def group_is_owned_and_empty() -> bool:
        tags = az_json(
            "group", "show", "--name", args.resource_group,
            "--subscription", args.subscription, "--query", "tags",
        )
        current = az_json(
            "resource", "list", "--resource-group", args.resource_group,
            "--subscription", args.subscription, "--query", "[].{name:name,type:type}",
        )
        return (
            isinstance(tags, dict)
            and tags.get("workshop-setup-owner") == state["owner_token"]
            and any(
                isinstance(run, dict)
                and run.get("id") == tags.get("workshop-setup-run")
                and run.get("resource_group_preexisting") is False
                for run in state["runs"]
            )
            and current == []
        )

    if not group_is_owned_and_empty():
        print("The resource group is not proven to be setup-owned and empty; cleanup stopped.")
        return 1
    try:
        approval = input(f"Delete the empty setup-owned resource group {args.resource_group}? [y/N] ").strip().lower()
    except EOFError:
        approval = ""
    if approval not in ("y", "yes"):
        print("Cleanup declined; the resource group was retained.")
        return 1
    if not group_is_owned_and_empty():
        print("The resource group changed or could not be verified; cleanup stopped.")
        return 1
    result = subprocess.run(
        [
            AZ, "group", "delete", "--name", args.resource_group,
            "--subscription", args.subscription, "--yes", "--output", "none",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        print("The resource group could not be deleted.")
        return 1
    print("The empty setup-owned resource group was deleted.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "environment",
        "subscription",
        "location",
        "resource-group",
        "account",
        "project",
        "model",
        "model-deployment",
        "model-version",
        "sku",
        "search-location",
        "embedding-model",
        "embedding-model-version",
        "embedding-sku",
    ):
        parser.add_argument(f"--{name}")
    parser.add_argument(
        "--reuse-resource-group",
        action="store_true",
        help="use the selected existing resource group without taking ownership",
    )
    parser.add_argument(
        "--reuse-foundry-project",
        action="store_true",
        help="use the selected existing Foundry project without taking ownership",
    )
    parser.add_argument(
        "--reuse-chat-deployment",
        action="store_true",
        help="use the selected existing chat deployment without taking ownership",
    )
    parser.add_argument("--embedding-deployment")
    parser.add_argument("--reuse-embedding-deployment", action="store_true")
    parser.add_argument("--search-service-name")
    parser.add_argument("--reuse-search-service", action="store_true")
    parser.add_argument("--log-analytics-workspace-name")
    parser.add_argument("--reuse-log-analytics-workspace", action="store_true")
    parser.add_argument("--application-insights-name")
    parser.add_argument("--reuse-application-insights", action="store_true")
    parser.add_argument("--capacity", type=int)
    parser.add_argument("--embedding-capacity", type=int)
    parser.add_argument("--cleanup", action="store_true", help="clean up setup-owned resources")
    args = parser.parse_args()
    if args.cleanup:
        return cleanup(args.environment)
    del args.cleanup

    prompts = (
        ("environment", "New azd environment name"),
        ("subscription", "Azure subscription ID"),
        ("location", "Supported hosted-agent region"),
        ("resource_group", "Resource group"),
        ("account", "New Foundry account name"),
        ("project", "New Foundry project name"),
        ("model", "Chat model name"),
        ("model_version", "Chat model version"),
        ("sku", "Model deployment SKU"),
        ("capacity", "Model capacity"),
        ("search_location", "Azure AI Search region (may match the Foundry region)"),
        ("embedding_model", "Embedding model name"),
        ("embedding_model_version", "Embedding model version"),
        ("embedding_sku", "Embedding deployment SKU"),
        ("embedding_capacity", "Embedding capacity"),
    )
    try:
        for field, label in prompts:
            if getattr(args, field) is None:
                if field == "account":
                    projects = selectable_foundry_projects(args.subscription)
                    if projects is None:
                        print(
                            "Foundry projects in the selected subscription could "
                            "not be listed."
                        )
                        return 1
                    if projects:
                        print("Foundry projects available in the selected subscription:")
                        for index, project in enumerate(projects, start=1):
                            print(
                                f"  {index}. {project['account']}/{project['project']} "
                                f"({project['resource_group']}, {project['location']})"
                            )
                        selection = input(
                            "Enter a listed number to reuse it, or N to create a project: "
                        ).strip()
                        if selection.lower() not in ("n", "new", ""):
                            try:
                                selected = int(selection)
                                if selected < 1 or selected > len(projects):
                                    raise ValueError
                            except ValueError:
                                print("Choose a listed project or N to create one.")
                                return 1
                            selected_project = projects[selected - 1]
                            if selected_project["location"].lower() != args.location.lower():
                                print(
                                    "The selected Foundry project is in "
                                    f"{selected_project['location']}, not the chosen "
                                    f"region {args.location}. No resources were changed."
                                )
                                return 1
                            selected_group = selected_project["resource_group"]
                            if selected_group.lower() != args.resource_group.lower():
                                print(
                                    "The selected Foundry project is in resource group "
                                    f"{selected_group}; companion resources must be "
                                    "created in that group for this setup."
                                )
                                try:
                                    reuse_group = input(
                                        "Use that resource group for companion resources? [y/N] "
                                    ).strip().lower()
                                except EOFError:
                                    reuse_group = ""
                                if reuse_group not in ("y", "yes"):
                                    print("Setup cancelled. No resources were changed.")
                                    return 1
                                args.resource_group = selected_group
                            args.reuse_resource_group = True
                            args.account = selected_project["account"]
                            args.project = selected_project["project"]
                            args.account_resource_group = selected_group
                            args.reuse_foundry_project = True
                            continue
                    args.account_resource_group = args.resource_group
                    value = input("New Foundry account name: ").strip()
                    setattr(args, field, value)
                    continue
                if field == "model" and args.reuse_foundry_project:
                    deployments = selectable_chat_deployments(args)
                    if deployments is None:
                        print(
                            "Chat model deployments in the selected Foundry account "
                            "could not be listed."
                        )
                        return 1
                    if deployments:
                        print("Compatible chat deployments available:")
                        for index, deployment in enumerate(deployments, start=1):
                            print(
                                f"  {index}. {deployment['name']}: {deployment['model']} "
                                f"version {deployment['version']}, {deployment['sku']}, "
                                f"capacity {deployment['capacity']}"
                            )
                        selection = input(
                            "Enter a listed number to reuse it, or N to create a deployment: "
                        ).strip()
                        if selection.lower() not in ("n", "new", ""):
                            try:
                                selected = int(selection)
                                if selected < 1 or selected > len(deployments):
                                    raise ValueError
                            except ValueError:
                                print("Choose a listed deployment or N to create one.")
                                return 1
                            deployment = deployments[selected - 1]
                            args.model = str(deployment["model"])
                            args.model_deployment = str(deployment["name"])
                            args.model_version = str(deployment["version"])
                            args.sku = str(deployment["sku"])
                            args.capacity = int(deployment["capacity"])
                            args.reuse_chat_deployment = True
                            continue
                if field == "embedding_model" and args.reuse_foundry_project and not args.reuse_embedding_deployment:
                    deployments = selectable_embedding_deployments(args)
                    if deployments is None:
                        print(
                            "Embedding deployments in the selected Foundry account "
                            "could not be listed."
                        )
                        return 1
                    valid, selected = prompt_resource_selection(
                        "embedding deployment",
                        [
                            {
                                **deployment,
                                "location": "selected Foundry account",
                            }
                            for deployment in deployments
                        ],
                    )
                    if not valid:
                        return 1
                    if selected:
                        args.embedding_model = str(selected["model"])
                        args.embedding_deployment = str(selected["name"])
                        args.embedding_model_version = str(selected["version"])
                        args.embedding_sku = str(selected["sku"])
                        args.embedding_capacity = int(selected["capacity"])
                        args.reuse_embedding_deployment = True
                        continue
                if field == "resource_group":
                    groups = selectable_resource_groups(args.subscription)
                    if groups:
                        print("Resource groups available in this subscription:")
                        for index, group in enumerate(groups, start=1):
                            print(f"  {index}. {group['name']} ({group['location']})")
                    else:
                        print("Existing resource groups could not be listed.")
                    selection = input(
                        "Enter a listed number to reuse it, or N to create a new group: "
                    ).strip()
                    if selection.lower() in ("n", "new", ""):
                        args.resource_group = input(
                            "New dedicated resource group name: "
                        ).strip()
                        continue
                    try:
                        selected = int(selection)
                        if selected < 1 or selected > len(groups or []):
                            raise ValueError
                    except ValueError:
                        print("Choose a listed resource group or N for a new group.")
                        return 1
                    args.resource_group = groups[selected - 1]["name"]
                    args.reuse_resource_group = True
                    continue
                if field == "search_location" and not args.search_service_name:
                    if not select_search_service(args):
                        return 1
                    if args.reuse_search_service:
                        continue
                value = input(f"{label}: ").strip()
                setattr(
                    args,
                    field,
                    int(value) if field in ("capacity", "embedding_capacity") else value,
                )
    except (EOFError, ValueError):
        print("Setup cancelled or invalid input. No resources were changed.")
        return 1
    args.account_resource_group = foundry_resource_group(args)
    if args.model_deployment is None:
        args.model_deployment = args.model
    if args.embedding_deployment is None:
        args.embedding_deployment = args.embedding_model
    if args.search_service_name is None:
        args.search_service_name = search_name(args.account)
    if not select_monitoring_resources(args):
        return 1

    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", args.environment):
        print("Choose a valid azd environment name.")
        return 1
    try:
        UUID(args.subscription)
    except ValueError:
        print("Enter an Azure subscription ID.")
        return 1
    if any(
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", value)
        for value in (
            args.resource_group,
            args.account,
            args.project,
            args.sku,
            args.embedding_sku,
            args.embedding_deployment,
            args.search_service_name,
            args.log_analytics_workspace_name,
            args.application_insights_name,
        )
    ):
        print("Choose valid resource and SKU names.")
        return 1
    if args.capacity < 1 or args.embedding_capacity < 1:
        print("Model capacity must be positive.")
        return 1
    if args.reuse_chat_deployment and not args.reuse_foundry_project:
        print("A reused chat deployment requires an explicitly reused Foundry project.")
        return 1
    if args.model_version not in CHAT_MODELS.get(args.model, set()):
        print("Choose a supported chat model and version documented for this setup.")
        return 1
    if args.location.lower() not in HOSTED_AGENT_REGIONS:
        print(
            "That location is not a supported hosted-agent region. Check "
            "https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents"
            "#region-availability"
        )
        return 1
    if args.embedding_model_version not in EMBEDDING_MODELS.get(
        args.embedding_model, set()
    ):
        print(
            "Choose a supported embedding model and version documented for this "
            "setup: text-embedding-3-small or text-embedding-3-large, version 1."
        )
        return 1
    if args.reuse_embedding_deployment and not reused_embedding_deployment_is_compatible(
        args, args.embedding_deployment
    ):
        print("The selected embedding deployment is incompatible.")
        return 1
    if args.reuse_search_service:
        details = reused_search_service_is_compatible(args, args.search_service_name)
        if not details:
            print("The selected Azure AI Search service is not compatible or reachable.")
            return 1
        args.search_service_id = details["id"]
        args.search_endpoint = details["endpoint"]
        args.search_principal_id = details["principal_id"]
        args.search_location = details["location"]
    args.search_location = args.search_location.lower()
    if args.search_location not in SEARCH_REGIONS:
        print(
            "That location is not a supported Search region for agentic retrieval and "
            "semantic ranker. Check "
            "https://learn.microsoft.com/azure/search/search-region-support"
        )
        return 1
    service = args.search_service_name
    if not re.fullmatch(r"[a-z0-9](?!.*--)[a-z0-9-]{0,58}[a-z0-9]", service):
        print(
            f"The Azure AI Search service name ({service}) is invalid."
        )
        return 1

    print(f"Subscription: {args.subscription}; region: {args.location}")
    group_action = (
        "Reuse existing resource group"
        if args.reuse_resource_group
        else "Create or reconcile resource group"
    )
    print(
        f"{group_action} {args.resource_group}, "
        f"{'reuse' if args.reuse_foundry_project else 'create'} Foundry "
        f"project {args.account}/{args.project}, and chat deployment "
        f"{args.model_deployment}."
    )
    if args.reuse_resource_group:
        print(
            "The selected resource group will not be tagged or deleted. Existing "
            "resources in it will not be adopted unless you explicitly select them "
            "for reuse."
        )
    if args.reuse_foundry_project:
        print(
            "The selected Foundry account and project will be left unchanged; setup "
            "will create only missing resources after confirming compatibility."
        )
    print(
        f"Model: {args.model} version {args.model_version}, "
        f"SKU {args.sku}, capacity {args.capacity}."
    )
    print("New resources use public endpoints and Microsoft Entra authentication.")
    print("Do not delete or recreate the selected resources while setup is running.")
    print(
        "Proposed evaluation grants: Foundry User for you and for the project identity "
        "on the Foundry account, unless already assigned at that scope or above."
    )
    print(
        "Proposed deployment grant: Foundry Project Manager for you on the Foundry "
        "project, which deploying the hosted agent from source needs."
    )
    workspace_name, app_insights_name = monitoring_names(args.account)
    monitoring_action = (
        "reuse" if args.reuse_application_insights else "create"
    )
    workspace_action = "reuse" if args.reuse_log_analytics_workspace else "create"
    print(
        f"Monitoring will {monitoring_action} workspace-based Application Insights "
        f"{args.application_insights_name} and {workspace_action} Log Analytics "
        f"workspace {args.log_analytics_workspace_name}, connected to the project "
        "with its managed identity."
    )
    print(
        "Proposed grants: Monitoring Metrics Publisher for the project identity on "
        "Application Insights, Log Analytics Reader for you on Application Insights, "
        "plus on its workspace only if the workspace requires workspace permissions, "
        "and Monitoring Metrics Publisher for you on Application Insights to save "
        "trace reviews. Protected trace content may additionally require Privileged "
        "Monitoring Data Reader."
    )
    print(
        "Audit logs: a Foundry account and Search service that setup creates send "
        "resource logs to the Log Analytics workspace. Search logs include query "
        "text. Reused resources keep their own log settings."
    )
    print(
        "Application Insights ingestion and Log Analytics retention can incur ongoing "
        "costs: https://azure.microsoft.com/pricing/details/monitor/"
    )
    search_action = "reuse" if args.reuse_search_service else "create"
    embedding_action = (
        "reuse" if args.reuse_embedding_deployment else "create"
    )
    print(
        f"Knowledge will {search_action} Azure AI Search {service} in "
        f"{args.search_location} and {embedding_action} embedding deployment "
        f"{args.embedding_deployment} ({args.embedding_model} version "
        f"{args.embedding_model_version}, {args.embedding_sku}, capacity "
        f"{args.embedding_capacity}) in {args.account}. No knowledge base, index, "
        "Toolbox, or memory store is created."
    )
    print(
        "Proposed knowledge grants: Search Service Contributor, Search Index Data "
        "Contributor, and Search Index Data Reader for you on the Search service; "
        "Search Index Data Reader for the project identity on the Search service; "
        "Cognitive Services OpenAI User for the Search identity on the Foundry account; "
        "and Cognitive Services OpenAI User for you on the project."
    )
    print(
        "Azure AI Search Basic bills hourly while the service exists, even when idle. "
        "Reusing a service does not stop its ongoing charges. Agentic retrieval and "
        "semantic ranking beyond free limits add charges: "
        "https://azure.microsoft.com/pricing/details/search/"
    )
    print(
        "Existing resources are left unchanged. Setup reuses only explicitly selected "
        "resources after compatibility and reachability checks. A conflicting "
        "Application Insights connection is refused; this shared project setting is "
        "never silently changed."
    )
    print(
        "Model usage and deployed resources may incur ongoing costs: "
        "https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/"
    )
    print(
        "Setup sends one short embedding request and one short judge-model request, "
        "and lists evaluations to check access. It does not create datasets, "
        "evaluators, or evaluations."
    )
    try:
        approval = input("Approve these changes? [y/N] ").strip().lower()
    except EOFError:
        approval = ""
    if approval not in ("y", "yes"):
        print("No resources were changed.")
        return 1
    try:
        result = subprocess.run(
            [
                AZ,
                "account",
                "show",
                "--subscription",
                args.subscription,
                "--query",
                "id",
                "--output",
                "tsv",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        print("Azure CLI is unavailable. Install it and sign in with az login.")
        return 1
    if result.returncode:
        print(
            "Cannot access the subscription. Sign in with az login or check your access."
        )
        return 1
    result = subprocess.run(
        [
            AZ,
            "cognitiveservices",
            "model",
            "list",
            "--location",
            args.location,
            "--subscription",
            args.subscription,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        print(
            "Cannot check model availability for the selected subscription and region."
        )
        return 1
    try:
        models = json.loads(result.stdout)
        matches = [
            entry
            for entry in models
            if entry.get("model", {}).get("name") == args.model
            and entry.get("model", {}).get("version") == args.model_version
            and entry.get("model", {}).get("format") == "OpenAI"
            and any(
                sku.get("name") == args.sku
                for sku in entry.get("model", {}).get("skus", [])
            )
        ]
    except (ValueError, AttributeError, TypeError):
        print(
            "Cannot interpret the model availability response; no resources were changed."
        )
        return 1
    if not matches and not args.reuse_chat_deployment:
        print("The selected model, version, or SKU is not available in this region.")
        return 1
    if not args.reuse_embedding_deployment and not any(
        isinstance(entry, dict)
        and (entry.get("model") or {}).get("name") == args.embedding_model
        and (entry.get("model") or {}).get("version") == args.embedding_model_version
        and (entry.get("model") or {}).get("format") == "OpenAI"
        and any(
            sku.get("name") == args.embedding_sku
            for sku in (entry.get("model") or {}).get("skus", [])
        )
        for entry in models
    ):
        print(
            "The selected embedding model, version, or SKU is not available in this "
            "region."
        )
        return 1
    if not args.reuse_search_service:
        offerings = az_rest("post", SEARCH_OFFERINGS_URL)
        try:
            region = next(
                item
                for item in offerings["regions"]
                if item.get("regionName", "").replace(" ", "").lower()
                == args.search_location
            )
            basic = any(
                (item.get("sku") or {}).get("name", "").lower() == "basic"
                for item in region.get("skus", [])
            )
            semantic = any(
                item.get("name") == "SemanticSearch"
                for item in region.get("features", [])
            )
        except StopIteration:
            basic = semantic = False
        except (TypeError, KeyError, AttributeError):
            print("Cannot check Azure AI Search availability; no resources were changed.")
            return 1
        if not basic:
            print(
                f"Azure AI Search Basic tier is not available in {args.search_location} "
                "right now. Choose a different Search region; setup does not substitute one."
            )
            return 1
        if not semantic:
            print(
                f"Semantic ranker is not available in {args.search_location}. Choose a "
                "different Search region."
            )
            return 1
    state_dir = Path(__file__).resolve().parent / ".azure" / args.environment
    state_file = state_dir / "foundation.json"
    state = None
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            if state["plan"] != vars(args) or not state["owner_token"]:
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            print(
                "This environment belongs to a different setup or its ownership is unclear."
            )
            return 1
    elif state_dir.exists():
        print(
            "This azd environment already exists without setup ownership information."
        )
        return 1
    result = subprocess.run(
        [
            AZ,
            "group",
            "exists",
            "--name",
            args.resource_group,
            "--subscription",
            args.subscription,
            "--output",
            "tsv",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode or result.stdout.strip().lower() not in ("true", "false"):
        print("The resource group could not be checked. No resources were changed.")
        return 1
    group_exists = result.stdout.strip().lower() == "true"
    if args.reuse_resource_group and not group_exists:
        print("The selected existing resource group was not found. No resources were changed.")
        return 1
    if group_exists and not args.reuse_resource_group and (
        not state or not owned_resources_are_safe(args, state["owner_token"])
    ):
        print(
            "The resource group or a target resource is not proven to belong to this setup; "
            "this create-only foundation will not adopt it."
        )
        return 1
    if group_exists and args.reuse_resource_group and state and not owned_resources_are_safe(
        args, state["owner_token"]
    ):
        print(
            "The setup-owned resources in the selected group could not be verified. "
            "No resources were changed."
        )
        return 1
    preexisting = existing_resource_ids(args) if group_exists else set()
    if preexisting is None:
        print("Existing resources could not be listed. No resources were changed.")
        return 1
    group_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    ).lower()
    account_id = foundry_account_id(args).lower()
    if args.reuse_foundry_project and not reused_project_is_compatible(
        args, account_id, preexisting
    ):
        return 1
    if args.reuse_chat_deployment and not reused_chat_deployment_is_compatible(
        args, account_id, preexisting
    ):
        return 1
    if args.reuse_resource_group and not state:
        selected_targets = set()
        if not args.reuse_embedding_deployment:
            selected_targets.add(
                f"{account_id}/deployments/{args.embedding_deployment.lower()}"
            )
        if not args.reuse_application_insights:
            selected_targets.add(
                f"{group_id}/providers/microsoft.insights/components/"
                f"{args.application_insights_name.lower()}"
            )
        if not args.reuse_log_analytics_workspace:
            selected_targets.add(
                f"{group_id}/providers/microsoft.operationalinsights/workspaces/"
                f"{args.log_analytics_workspace_name.lower()}"
            )
        if not args.reuse_search_service:
            selected_targets.add(
                f"{group_id}/providers/microsoft.search/searchservices/"
                f"{args.search_service_name.lower()}"
            )
        if not args.reuse_application_insights:
            selected_targets.add(
                f"{account_id}/projects/{args.project.lower()}/connections/"
                "workshop-monitoring"
            )
        if not args.reuse_chat_deployment:
            selected_targets.add(
                f"{account_id}/deployments/{args.model_deployment.lower()}"
            )
        if not args.reuse_foundry_project:
            selected_targets.update(
                {account_id, f"{account_id}/projects/{args.project.lower()}"}
            )
        if selected_targets & preexisting:
            print(
                "A resource with a setup name already exists in the selected group. "
                "Setup will not adopt it; select it explicitly for reuse."
            )
            return 1
    if not args.reuse_embedding_deployment:
        usage = az_json(
            "cognitiveservices",
            "usage",
            "list",
            "--location",
            args.location,
            "--subscription",
            args.subscription,
        )
        quota_name = f"OpenAI.{args.embedding_sku}.{args.embedding_model}"
        try:
            entry = next(
                (
                    item
                    for item in usage
                    if (item.get("name") or {}).get("value") == quota_name
                ),
                None,
            )
            available = (
                int(entry["limit"] - entry["currentValue"]) if entry else None
            )
        except (TypeError, KeyError, AttributeError):
            print("Cannot check embedding quota; no resources were changed.")
            return 1
        if available is None or available < args.embedding_capacity:
            print(
                f"Not enough embedding quota for {quota_name} in {args.location}: "
                f"{available or 0} available, {args.embedding_capacity} requested. "
                "Lower the capacity or request quota; no resources were changed."
            )
            return 1
    if not args.reuse_search_service:
        availability = az_rest(
            "post",
            f"https://management.azure.com/subscriptions/{args.subscription}"
            f"/providers/Microsoft.Search/checkNameAvailability"
            f"?api-version={SEARCH_API_VERSION}",
            body={"name": service, "type": "searchServices"},
        )
        if not isinstance(availability, dict):
            print("Cannot check the Search service name; no resources were changed.")
            return 1
        if availability.get("nameAvailable") is not True:
            print(
                f"The Azure AI Search service name {service} is already in use. "
                "Choose a different account name; no resources were changed."
            )
            return 1
    selected_app_insights_id = getattr(args, "application_insights_id", None) or (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
        f"/providers/Microsoft.Insights/components/{args.application_insights_name}"
    )
    project_resource_id = f"{account_id}/projects/{args.project.lower()}"
    if (
        group_exists
        and (args.reuse_foundry_project or project_resource_id in preexisting)
        and not monitoring_connection_is_safe(
            args,
            state["owner_token"] if state else "",
            selected_app_insights_id,
        )
    ):
        return 1
    if state:
        owner_token = state["owner_token"]
    else:
        try:
            result = subprocess.run(
                [
                    AZD,
                    "env",
                    "new",
                    args.environment,
                    "--subscription",
                    args.subscription,
                    "--location",
                    args.location,
                    "--no-prompt",
                ],
                cwd=Path(__file__).resolve().parent,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            print(
                "Unable to initialize the azd environment. Check the azd installation and sign-in."
            )
            return 1
        if result.returncode:
            print(
                "Unable to initialize the azd environment. Check the azd installation and sign-in."
            )
            return 1
        owner_token = str(uuid4())
        state = {"owner_token": owner_token, "plan": vars(args)}
        state_dir.mkdir(parents=True, exist_ok=True)
        state_file.write_text(
            json.dumps(state, indent=2),
            encoding="utf-8",
        )
    deployment_id = uuid4().hex
    state.setdefault("runs", []).append(
        {
            "id": deployment_id,
            "resource_group_preexisting": group_exists,
            "preexisting": sorted(preexisting),
        }
    )
    try:
        state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        print("Unable to record run provenance; provisioning did not start.")
        return 1
    settings = {
        "WORKSHOP_RESOURCE_GROUP": args.resource_group,
        "WORKSHOP_REUSE_RESOURCE_GROUP": str(args.reuse_resource_group).lower(),
        "WORKSHOP_REUSE_FOUNDRY_PROJECT": str(args.reuse_foundry_project).lower(),
        "WORKSHOP_ACCOUNT": args.account,
        "WORKSHOP_PROJECT": args.project,
        "WORKSHOP_MODEL": args.model_deployment,
        "WORKSHOP_MODEL_NAME": args.model,
        "WORKSHOP_MODEL_VERSION": args.model_version,
        "WORKSHOP_MODEL_SKU": args.sku,
        "WORKSHOP_MODEL_CAPACITY": str(args.capacity),
        "WORKSHOP_SEARCH_LOCATION": args.search_location,
        "WORKSHOP_EMBEDDING_MODEL": args.embedding_model,
        "WORKSHOP_EMBEDDING_MODEL_VERSION": args.embedding_model_version,
        "WORKSHOP_EMBEDDING_SKU": args.embedding_sku,
        "WORKSHOP_EMBEDDING_CAPACITY": str(args.embedding_capacity),
        "WORKSHOP_EMBEDDING_DEPLOYMENT": args.embedding_deployment,
        "WORKSHOP_REUSE_EMBEDDING_DEPLOYMENT": str(
            args.reuse_embedding_deployment
        ).lower(),
        "WORKSHOP_SEARCH_SERVICE": args.search_service_name,
        "WORKSHOP_REUSE_SEARCH_SERVICE": str(args.reuse_search_service).lower(),
        "WORKSHOP_LOG_ANALYTICS_WORKSPACE": args.log_analytics_workspace_name,
        "WORKSHOP_REUSE_LOG_ANALYTICS_WORKSPACE": str(
            args.reuse_log_analytics_workspace
        ).lower(),
        "WORKSHOP_APPLICATION_INSIGHTS": args.application_insights_name,
        "WORKSHOP_REUSE_APPLICATION_INSIGHTS": str(
            args.reuse_application_insights
        ).lower(),
        "WORKSHOP_OWNER_TOKEN": owner_token,
        "WORKSHOP_DEPLOYMENT_ID": deployment_id,
        "WORKSHOP_GRANT_ROLES": "false",
        "WORKSHOP_SETUP_MODE": "advanced",
    }
    for name, value in settings.items():
        result = subprocess.run(
            [AZD, "env", "set", name, value, "--environment", args.environment],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            print("Unable to prepare the azd environment; provisioning did not start.")
            if group_exists:
                report_partial_resources(args)
            return 1
    result = subprocess.run(
        [AZD, "provision", "--environment", args.environment, "--no-prompt"],
        cwd=Path(__file__).resolve().parent,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = (result.stdout + result.stderr).lower()
        if "quota" in detail or "capacity" in detail:
            print(
                "Provisioning reported a quota or capacity problem for the selected model."
            )
        elif "authorizationfailed" in detail or "forbidden" in detail:
            print(
                "Provisioning reported an authorization problem; check your Azure roles."
            )
        else:
            print("Check the selected regions, models, quota, and Azure permissions.")
        report_partial_resources(args)
        report_run_created(args, state, deployment_id, preexisting, group_exists)
        rollback_run(args, state, state_file, deployment_id, preexisting)
        return 1
    if not owned_resources_are_safe(args, owner_token, require_all=True):
        print("Resource ownership could not be verified after provisioning.")
        report_partial_resources(args)
        report_run_created(args, state, deployment_id, preexisting, group_exists)
        rollback_run(args, state, state_file, deployment_id, preexisting)
        return 1
    monitoring_ready = verify_monitoring(
        args,
        owner_token,
        *monitoring_names(args.account),
        state,
        state_file,
        deployment_id,
    )
    knowledge_ready = verify_knowledge(
        args, owner_token, state, state_file, deployment_id
    )
    if not (monitoring_ready and knowledge_ready):
        report_partial_resources(args)
        report_run_created(args, state, deployment_id, preexisting, group_exists)
        rollback_run(args, state, state_file, deployment_id, preexisting)
        return 1
    if not verify_evaluation(args, state, state_file, deployment_id):
        report_partial_resources(args)
        report_run_created(args, state, deployment_id, preexisting, group_exists)
        rollback_run(args, state, state_file, deployment_id, preexisting)
        return 1
    if not verify_agent_deployment_access(args, state, state_file, deployment_id):
        report_partial_resources(args)
        report_run_created(args, state, deployment_id, preexisting, group_exists)
        rollback_run(args, state, state_file, deployment_id, preexisting)
        return 1
    print(
        "Foundation, monitoring, knowledge, and evaluation access provisioned. "
        "The full workshop is not "
        "ready: remaining dependencies and permissions have not been verified."
    )
    return 0


if __name__ == "__main__":
    code = main()
    if "--cleanup" in sys.argv:
        print("RESULT: CLEANUP COMPLETE" if code == 0 else "RESULT: CLEANUP NOT COMPLETE")
    else:
        print(
            "RESULT: FOUNDATION, MONITORING, KNOWLEDGE, AND EVALUATION ACCESS "
            "PROVISIONED; WORKSHOP NOT READY"
            if code == 0
            else "RESULT: NOT READY"
        )
    raise SystemExit(code)
