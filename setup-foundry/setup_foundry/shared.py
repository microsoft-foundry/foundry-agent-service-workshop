import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, NamedTuple
from uuid import NAMESPACE_URL, uuid5


HOSTED_AGENT_REGIONS = {
    "australiaeast", "brazilsouth", "canadacentral", "canadaeast", "centralus",
    "eastus", "eastus2", "francecentral", "germanywestcentral", "italynorth",
    "japaneast", "japanwest", "koreacentral", "northcentralus", "norwayeast",
    "polandcentral", "southafricanorth", "southcentralus", "southindia",
    "southeastasia", "spaincentral", "swedencentral", "switzerlandnorth",
    "switzerlandwest", "uaenorth", "uksouth", "ukwest", "westcentralus",
    "westeurope", "westus", "westus3",
}
CHAT_MODELS = {
    "gpt-4o": {"2024-05-13", "2024-08-06", "2024-11-20"},
    "gpt-6-luna": {"2026-09-22"},
}
EMBEDDING_MODELS = {
    "text-embedding-3-small": {"1"},
    "text-embedding-3-large": {"1"},
}
SEARCH_REGIONS = {
    "australiaeast", "australiasoutheast", "brazilsouth", "canadacentral",
    "canadaeast", "centralindia", "centralus", "eastasia", "eastus", "eastus2",
    "francecentral", "germanywestcentral", "italynorth", "japaneast", "japanwest",
    "jioindiawest", "koreacentral", "koreasouth", "malaysiawest", "northcentralus",
    "northeurope", "polandcentral", "qatarcentral", "southafricanorth",
    "southcentralus", "southeastasia", "swedencentral", "switzerlandnorth",
    "switzerlandwest", "uaenorth", "uksouth", "ukwest", "westcentralus",
    "westeurope", "westus", "westus2", "westus3",
}
SEARCH_OFFERINGS_URL = (
    "https://management.azure.com/providers/Microsoft.Search/fetchOfferings"
    "?api-version=2026-09-01-preview"
)
SEARCH_API_VERSION = "2025-05-01"
DEPLOYMENT_API_VERSION = "2025-06-01"
FOUNDRY_USER_ROLE_ID = "53ca6127-db72-4b80-b1b0-d745d6d5456d"
FOUNDRY_PROJECT_MANAGER_ROLE_ID = "eadc314b-1a2d-4efa-be10-5d325db5065e"
AZ = shutil.which("az.cmd" if os.name == "nt" else "az") or (
    "az.cmd" if os.name == "nt" else "az"
)
AZD = shutil.which("azd") or "azd"

DEFAULTS = {
    "WORKSHOP_MODEL_NAME": "gpt-6-luna",
    "WORKSHOP_MODEL": "gpt-6-luna",
    "WORKSHOP_MODEL_VERSION": "2026-09-22",
    "WORKSHOP_MODEL_SKU": "GlobalStandard",
    "WORKSHOP_MODEL_CAPACITY": "50",
    "WORKSHOP_EMBEDDING_MODEL": "text-embedding-3-small",
    "WORKSHOP_EMBEDDING_MODEL_VERSION": "1",
    "WORKSHOP_EMBEDDING_SKU": "GlobalStandard",
    "WORKSHOP_EMBEDDING_CAPACITY": "50",
    "WORKSHOP_GRANT_ROLES": "true",
}

# SKUs offered in the quick-setup model picker, in order of preference.
PICKER_SKUS = ("GlobalStandard", "DataZoneStandard", "Standard")
# Chat-capable models that aren't general text models.
NON_TEXT_CHAT_MARKERS = ("audio", "realtime", "transcribe", "tts", "image", "search")

NAME_ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def monitoring_names(account_name: str) -> tuple[str, str]:
    safe_name = account_name.lower().replace(".", "-").replace("_", "-")
    return f"{safe_name[:59]}-law", f"{safe_name}-appi"


def search_name(account_name: str) -> str:
    safe_name = account_name.lower().replace(".", "-").replace("_", "-")
    return f"{safe_name[:53]}-search"


def quick_name_id(
    subscription_id: str, environment_name: str, principal_id: str
) -> str:
    source = (
        f"{subscription_id.lower()}|{environment_name.lower()}|{principal_id.lower()}"
    )
    value = (
        int.from_bytes(hashlib.sha256(source.encode("utf-8")).digest()[:4], "big") >> 7
    )
    return "".join(
        NAME_ID_ALPHABET[(value >> shift) & 31] for shift in range(20, -1, -5)
    )


def valid_name_id(name_id: str) -> bool:
    return len(name_id) == 5 and all(
        character in NAME_ID_ALPHABET for character in name_id
    )


def quick_name_label(environment_name: str) -> str:
    label = re.sub(r"[^a-z0-9]+", "-", environment_name.lower()).strip("-")
    return label[:49].rstrip("-") or "workshop"


def _quick_resource_name(prefix: str, environment_name: str, name_id: str) -> str:
    return f"{prefix}-{quick_name_label(environment_name)}-{name_id}"


def quick_monitoring_names(
    account_name: str, environment_name: str, name_id: str | None
) -> tuple[str, str]:
    if name_id is None:
        return monitoring_names(account_name)
    return (
        _quick_resource_name("log", environment_name, name_id),
        _quick_resource_name("appin", environment_name, name_id),
    )


def quick_search_name(
    account_name: str, environment_name: str, name_id: str | None
) -> str:
    if name_id is None:
        return search_name(account_name)
    return _quick_resource_name("srch", environment_name, name_id)


def quick_resource_group(
    environment_name: str, principal_id: str, name_id: str | None = None
) -> str:
    if name_id is not None:
        return _quick_resource_name("rg", environment_name, name_id)
    learner_token = principal_id.replace("-", "").lower()[:8]
    return f"rg-{environment_name.lower()}-{learner_token}"[:90]


def quick_account_name(
    subscription_id: str,
    environment_name: str,
    principal_id: str,
    name_id: str | None = None,
) -> str:
    if name_id is not None:
        return _quick_resource_name("aif", environment_name, name_id)
    subscription_token = subscription_id.replace("-", "").lower()[:24]
    environment_token = environment_name.replace("-", "").lower()[:20]
    learner_token = principal_id.replace("-", "").lower()[:8]
    return f"fa{subscription_token}{environment_token}{learner_token}"[:64]


def quick_project_name(environment_name: str, name_id: str | None = None) -> str:
    if name_id is not None:
        return _quick_resource_name("proj", environment_name, name_id)
    return f"project-{environment_name.lower()}"[:64]


def quick_owner_token(
    subscription_id: str, environment_name: str, principal_id: str
) -> str:
    learner_token = principal_id.replace("-", "").lower()[:8]
    return (
        f"workshop-{subscription_id.replace('-', '').lower()[:24]}-"
        f"{environment_name.lower()}-{learner_token}"
    )


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def az_json(
    *args: str,
    allow_empty: bool = False,
    report_error: bool = False,
    on_error: Callable[[str], None] | None = None,
):
    try:
        result = subprocess.run(
            [AZ, *args, "--output", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        if on_error:
            on_error(str(error))
        if report_error:
            print(f"Azure CLI could not start: {error}", file=sys.stderr)
        return None
    if result.returncode:
        if on_error:
            on_error(result.stderr)
        if report_error:
            detail = result.stderr.strip() or "No error details were returned."
            print(
                f"Azure CLI failed (exit {result.returncode}): {detail}",
                file=sys.stderr,
            )
        return None
    if allow_empty and not result.stdout.strip():
        return {}
    try:
        value = json.loads(result.stdout)
        return {} if allow_empty and value is None else value
    except ValueError:
        if report_error:
            print("Azure CLI did not return valid JSON.", file=sys.stderr)
        return None


def az_rest(
    method: str,
    url: str,
    *,
    resource: str | None = None,
    body=None,
    headers=None,
    allow_empty: bool = False,
    report_error: bool = False,
    on_error: Callable[[str], None] | None = None,
):
    args = ["rest", "--method", method, "--url", url]
    if resource:
        args += ["--resource", resource]
    if headers:
        args += ["--headers", *headers]
    if body is None:
        return az_json(
            *args,
            allow_empty=allow_empty,
            report_error=report_error,
            on_error=on_error,
        )
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    ) as handle:
        json.dump(body, handle)
    try:
        return az_json(
            *args,
            "--body",
            f"@{handle.name}",
            allow_empty=allow_empty,
            report_error=report_error,
            on_error=on_error,
        )
    finally:
        os.unlink(handle.name)


GUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
ARM_RESOURCE = "https://management.azure.com"
SUBSCRIPTION_NOT_RESOLVED = (
    "Could not determine which Azure subscription to use. Select it with "
    "az account set --subscription <subscription-id>, or set it with "
    "azd -C setup-foundry env set AZURE_SUBSCRIPTION_ID <subscription-id>, then try again."
)
LEARNER_IDENTITY_MESSAGES = {
    "not_signed_in": (
        "Azure CLI isn't signed in, or its sign-in has expired. Run az login and "
        "azd auth login with the same account, then try again."
    ),
    "service_principal": (
        "Azure CLI is signed in as a service principal or managed identity. Setup "
        "assigns workshop roles to your user account, so run az login and "
        "azd auth login as that user, then try again."
    ),
    "directory_lookup_blocked": (
        "Azure sign-in worked, but setup couldn't find your user object ID: the "
        "sign-in token didn't include it, and your directory blocked the Microsoft "
        "Graph lookup. Ask your administrator for your object ID, set it with "
        "azd -C setup-foundry env set AZURE_PRINCIPAL_ID <object-id>, then try again."
    ),
    "subscription_not_in_cli": (
        "Azure CLI can't use the subscription selected for setup. Run az login, "
        "adding --tenant <tenant-id> if that subscription is in another directory, "
        "and check that az account list shows it, then try again."
    ),
    "other_tenant": (
        "The subscription selected for setup is in a different directory from "
        "Azure CLI's current subscription, so setup can't look up your user there. "
        "Run az account set --subscription <subscription-id> with the subscription "
        "you chose, then try again."
    ),
    "invalid_principal_id": (
        "AZURE_PRINCIPAL_ID isn't a valid object ID. Correct it, or remove it with "
        "azd -C setup-foundry env set AZURE_PRINCIPAL_ID \"\" so setup can find "
        "your identity, "
        "then try again."
    ),
}
ACCOUNT_MISMATCH = (
    "Azure CLI and Azure Developer CLI are signed in as different accounts. "
    "Run az login and azd auth login with the same account, then try again."
)


class LearnerIdentity(NamedTuple):
    principal_id: str | None
    source: str | None
    failure: str | None

    @property
    def message(self) -> str:
        return LEARNER_IDENTITY_MESSAGES.get(self.failure or "", "")


def azure_cli_token_claims(token: object) -> dict | None:
    """Read unverified claims in memory; never print or store the token."""
    value = token.get("accessToken") if isinstance(token, dict) else None
    parts = value.split(".") if isinstance(value, str) else []
    if len(parts) != 3:
        return None
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError:
        return None
    return claims if isinstance(claims, dict) else None


def _signed_in_as_service_principal() -> bool:
    account = az_json("account", "show")
    user = account.get("user") if isinstance(account, dict) else None
    return isinstance(user, dict) and user.get("type") == "servicePrincipal"


def _tenant(*scope: str) -> str | None:
    tenant = az_json("account", "show", *scope, "--query", "tenantId")
    return tenant if isinstance(tenant, str) and GUID.fullmatch(tenant) else None


def resolve_learner_identity(
    configured: str | None = None, subscription: str | None = None
) -> LearnerIdentity:
    """Find the learner's object ID: configured value, token claim, then Graph.

    Object IDs differ between directories, so the token is requested for the
    selected subscription, and Graph is only asked when it's in az's current tenant.
    """
    configured = (configured or "").strip()
    if configured:
        if GUID.fullmatch(configured):
            return LearnerIdentity(configured, "AZURE_PRINCIPAL_ID", None)
        return LearnerIdentity(None, None, "invalid_principal_id")

    scope = ("--subscription", subscription) if subscription else ()
    token = az_json("account", "get-access-token", "--resource", ARM_RESOURCE, *scope)
    claims = azure_cli_token_claims(token)
    if claims:
        # User tokens carry delegated scopes (scp); app-only tokens don't.
        if claims.get("idtyp") == "app" or "scp" not in claims:
            return LearnerIdentity(None, None, "service_principal")
        oid = claims.get("oid")
        if isinstance(oid, str) and GUID.fullmatch(oid):
            return LearnerIdentity(oid, "token", None)

    if subscription:
        # Only blame the subscription when az has a signed-in account at all.
        if (
            token is None
            and az_json("account", "show", *scope) is None
            and az_json("account", "show") is not None
        ):
            return LearnerIdentity(None, None, "subscription_not_in_cli")
        target, current = _tenant(*scope), _tenant()
        if target and current and target != current:
            return LearnerIdentity(None, None, "other_tenant")

    try:
        result = subprocess.run(
            [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return LearnerIdentity(None, None, "not_signed_in")
    learner = result.stdout.strip() if result.returncode == 0 else ""
    if GUID.fullmatch(learner):
        return LearnerIdentity(learner, "graph", None)
    if _signed_in_as_service_principal():
        return LearnerIdentity(None, None, "service_principal")
    if token is None:
        return LearnerIdentity(None, None, "not_signed_in")
    return LearnerIdentity(None, None, "directory_lookup_blocked")


def signed_in_accounts_differ() -> bool:
    """True only when az and azd both report a signed-in account and they differ."""
    account = az_json("account", "show")
    user = account.get("user") if isinstance(account, dict) else None
    az_name = user.get("name") if isinstance(user, dict) else None
    try:
        result = subprocess.run(
            [AZD, "auth", "status", "--output", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
        status = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError):
        return False
    azd_name = (
        status.get("email")
        if isinstance(status, dict) and status.get("status") == "authenticated"
        else None
    )
    if not (isinstance(az_name, str) and isinstance(azd_name, str) and az_name and azd_name):
        return False
    return az_name.casefold() != azd_name.casefold()


def get_setting(name: str, environment: str) -> str | None:
    result = subprocess.run(
        [AZD, "env", "get-value", name, "--environment", environment],
        cwd=project_root(),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode or not result.stdout.strip():
        return None
    return result.stdout.strip()


def list_role_assignments(
    subscription: str, scope: str, *, include_inherited: bool = False
) -> list[dict[str, str]] | None:
    assignments = az_json(
        "role",
        "assignment",
        "list",
        "--scope",
        scope,
        *(("--include-inherited",) if include_inherited else ()),
        "--subscription",
        subscription,
        "--fill-principal-name",
        "false",
        "--fill-role-definition-name",
        "false",
    )
    fields = ("principalId", "roleDefinitionId", "scope")
    if not isinstance(assignments, list) or any(
        not isinstance(item, dict)
        or any(
            not isinstance(item.get(field), str) or not item[field].strip()
            for field in fields
        )
        for item in assignments
    ):
        return None
    return assignments


def has_role_assignment(
    subscription: str, principal_id: str, role_id: str, scope: str
) -> bool | None:
    assignments = list_role_assignments(subscription, scope, include_inherited=True)
    if assignments is None:
        return None
    target = scope.rstrip("/").lower()
    return any(
        item["principalId"].lower() == principal_id.lower()
        and item["roleDefinitionId"].rstrip("/").split("/")[-1].lower()
        == role_id.lower()
        and (
            target == (assigned := item["scope"].rstrip("/").lower())
            or target.startswith(assigned + "/")
        )
        for item in assignments
    )


def ensure_role_assignment(
    args,
    principal_id: str,
    principal_type: str,
    role_name: str,
    role_id: str,
    scope: str,
    state: dict,
    state_file: Path,
    run_id: str,
    *,
    create_missing: bool = True,
) -> bool:
    exists = has_role_assignment(args.subscription, principal_id, role_id, scope)
    if exists is True:
        return True
    assignment_name = str(
        uuid5(NAMESPACE_URL, f"{scope.lower()}|{principal_id.lower()}|{role_id.lower()}")
    )
    admin_command = (
        "az role assignment create "
        f"--name {assignment_name} "
        f"--assignee-object-id {principal_id} "
        f"--assignee-principal-type {principal_type} "
        f'--role "{role_name}" --scope "{scope}" '
        f"--subscription {args.subscription}"
    )
    if exists is None:
        print(
            f"Could not verify {role_name} for principal {principal_id} at {scope}. "
            "If it is missing, ask an administrator to run:"
        )
        print(admin_command)
        return False
    if not create_missing:
        print(f"{role_name} is missing; ask an administrator to run:")
        print(admin_command)
        return False
    result = subprocess.run(
        [
            AZ,
            "role",
            "assignment",
            "create",
            "--name",
            assignment_name,
            "--assignee-object-id",
            principal_id,
            "--assignee-principal-type",
            principal_type,
            "--role",
            role_id,
            "--scope",
            scope,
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
        if has_role_assignment(args.subscription, principal_id, role_id, scope) is True:
            return True
        print(f"Could not assign {role_name}; ask an administrator to run:")
        print(admin_command)
        return False
    assignments = state.setdefault("role_assignments", [])
    assignments.append(
        {
            "id": f"{scope.rstrip('/')}/providers/Microsoft.Authorization/roleAssignments/{assignment_name}",
            "principal_id": principal_id,
            "role_id": role_id,
            "scope": scope,
            "run_id": run_id,
        }
    )
    try:
        state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        print(
            f"{role_name} was assigned, but its rollback record could not be saved. "
            "Do not remove it automatically."
        )
        return False
    return has_role_assignment(args.subscription, principal_id, role_id, scope) is True


def available_quota(usage, quota_name: str) -> int | None:
    try:
        entry = next(
            item
            for item in usage
            if (item.get("name") or {}).get("value") == quota_name
        )
        return int(entry["limit"] - entry["currentValue"])
    except (TypeError, KeyError, AttributeError, StopIteration):
        return None


def model_offered(models, name: str, version: str, sku: str) -> bool:
    return isinstance(models, list) and any(
        isinstance(entry, dict)
        and (entry.get("model") or {}).get("name") == name
        and (entry.get("model") or {}).get("version") == version
        and (entry.get("model") or {}).get("format") == "OpenAI"
        and any(
            item.get("name") == sku
            for item in (entry.get("model") or {}).get("skus", [])
        )
        for entry in models
    )


def chat_model_options(models, usage) -> list[tuple[str, str, str, int]]:
    """Newest text chat model per name that has quota left, as (name, version, sku, quota)."""
    best: dict[str, tuple[str, str, str, int]] = {}
    for entry in models if isinstance(models, list) else []:
        model = (entry.get("model") or {}) if isinstance(entry, dict) else {}
        name, version = model.get("name"), model.get("version")
        if (
            model.get("format") != "OpenAI"
            or not name
            or not version
            or str((model.get("capabilities") or {}).get("chatCompletion")).lower()
            != "true"
            or "deprecat" in str(model.get("lifecycleStatus", "")).lower()
            or any(marker in name.lower() for marker in NON_TEXT_CHAT_MARKERS)
        ):
            continue
        offered = {item.get("name") for item in model.get("skus") or []}
        for sku in PICKER_SKUS:
            quota = available_quota(usage, f"OpenAI.{sku}.{name}") if sku in offered else None
            if quota and quota > 0:
                if name not in best or version > best[name][1]:
                    best[name] = (name, version, sku, quota)
                break
    return sorted(best.values())


def embedding_model_options(models, usage) -> list[tuple[str, str, str, int]]:
    """Supported embedding models offered here with quota left, as (name, version, sku, quota)."""
    options = []
    for name, versions in sorted(EMBEDDING_MODELS.items()):
        option = next(
            (
                (name, version, sku, quota)
                for version in sorted(versions, reverse=True)
                for sku in PICKER_SKUS
                if model_offered(models, name, version, sku)
                and (quota := available_quota(usage, f"OpenAI.{sku}.{name}"))
                and quota > 0
            ),
            None,
        )
        if option:
            options.append(option)
    return options


def _search_region_capabilities(region: object) -> tuple[bool, bool]:
    if not isinstance(region, dict):
        return False, False
    basic = any(
        isinstance(item, dict)
        and (item.get("sku") or {}).get("name", "").lower() == "basic"
        for item in region.get("skus", [])
    )
    semantic = any(
        isinstance(item, dict) and item.get("name") == "SemanticSearch"
        for item in region.get("features", [])
    )
    return basic, semantic


def validate_search_region(search_location: str) -> bool:
    offerings = az_rest("post", SEARCH_OFFERINGS_URL)
    try:
        regions = offerings["regions"]
        if not isinstance(regions, list):
            raise TypeError
        target = search_location.replace(" ", "").lower()
        region = next(
            (
                item
                for item in regions
                if isinstance(item, dict)
                and str(item.get("regionName") or "").replace(" ", "").lower() == target
            ),
            None,
        )
        basic, semantic = _search_region_capabilities(region)
        available_regions = sorted(
            {
                name
                for item in regions
                if isinstance(item, dict)
                and all(_search_region_capabilities(item))
                and (name := str(item.get("regionName") or "").replace(" ", "").lower())
            }
        )
    except (TypeError, KeyError, AttributeError):
        print("Cannot check Azure AI Search availability; no resources were changed.")
        return False
    if not basic or not semantic:
        reason = (
            f"Azure AI Search Basic tier is not available in {search_location} "
            "right now."
            if not basic
            else f"Semantic ranker is not available in {search_location}."
        )
        print(
            f"{reason} Setup does not choose a different region for you; "
            "no Azure resources were changed.\n"
            "To place Azure AI Search in another region (for example eastus2) "
            "while keeping your Foundry region, set WORKSHOP_SEARCH_LOCATION "
            "and rerun setup:\n"
            "  azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>"
        )
        if available_regions:
            print(
                "Regions currently offering Basic tier and semantic ranker: "
                + ", ".join(available_regions)
            )
        return False
    return True


def validate_model_and_search(
    args, preexisting: set[str] | None = None, *, check_search_region: bool = True
) -> bool:
    preexisting = preexisting or set()
    group_id = (
        f"/subscriptions/{args.subscription}/resourceGroups/{args.resource_group}"
    ).lower()
    account_id = (
        f"{group_id}/providers/microsoft.cognitiveservices/accounts/{args.account.lower()}"
    )
    usage_cache: list = []

    def usage_list():
        if not usage_cache:
            usage_cache.append(
                az_json(
                    "cognitiveservices",
                    "usage",
                    "list",
                    "--location",
                    args.location,
                    "--subscription",
                    args.subscription,
                )
            )
        return usage_cache[0]

    if args.reuse_chat_deployment:
        available_models = True
    else:
        models = az_json(
            "cognitiveservices",
            "model",
            "list",
            "--location",
            args.location,
            "--subscription",
            args.subscription,
        )
        if not isinstance(models, list):
            print("Cannot check model availability for the selected subscription and region.")
            return False
        available_models = any(
            entry.get("model", {}).get("name") == args.model
            and entry.get("model", {}).get("version") == args.model_version
            and entry.get("model", {}).get("format") == "OpenAI"
            and any(
                sku.get("name") == args.sku
                for sku in entry.get("model", {}).get("skus", [])
            )
            for entry in models
        )
        if not available_models:
            print("The selected model, version, or SKU is not available in this region.")
            return False
        if f"{account_id}/deployments/{args.model_deployment.lower()}" not in preexisting:
            quota_name = f"OpenAI.{args.sku}.{args.model}"
            available = available_quota(usage_list(), quota_name)
            if available is None:
                print("Cannot check chat model quota; no resources were changed.")
                return False
            if available < args.capacity:
                print(
                    f"Not enough chat model quota for {quota_name} in {args.location}: "
                    f"{available} available, {args.capacity} requested. "
                    "Lower the capacity or request quota; no resources were changed."
                )
                return False
    if f"{account_id}/deployments/{args.embedding_model.lower()}" not in preexisting:
        models = locals().get("models")
        if not isinstance(models, list):
            models = az_json(
                "cognitiveservices",
                "model",
                "list",
                "--location",
                args.location,
                "--subscription",
                args.subscription,
            )
        if not model_offered(
            models,
            args.embedding_model,
            args.embedding_model_version,
            args.embedding_sku,
        ):
            print(
                "The selected embedding model, version, or SKU is not available in this "
                "region."
            )
            return False
        usage = usage_list()
        quota_name = f"OpenAI.{args.embedding_sku}.{args.embedding_model}"
        available = available_quota(usage, quota_name)
        if available is None:
            print("Cannot check embedding quota; no resources were changed.")
            return False
        if available < args.embedding_capacity:
            print(
                f"Not enough embedding quota for {quota_name} in {args.location}: "
                f"{available} available, {args.embedding_capacity} requested. "
                "Lower the capacity or request quota; no resources were changed."
            )
            for other in sorted(set(EMBEDDING_MODELS) - {args.embedding_model}):
                other_quota = available_quota(
                    usage, f"OpenAI.{args.embedding_sku}.{other}"
                )
                if (
                    other_quota is not None
                    and other_quota >= args.embedding_capacity
                    and any(
                        model_offered(models, other, version, args.embedding_sku)
                        for version in EMBEDDING_MODELS[other]
                    )
                ):
                    print(
                        f"{other} has {other_quota} available in {args.location}. "
                        f"To use it, set WORKSHOP_EMBEDDING_MODEL to {other} "
                        "in the setup-foundry azd environment, then rerun setup."
                    )
            return False
    if check_search_region and not validate_search_region(args.search_location):
        return False
    search_service_name = getattr(args, "search_service_name", None) or search_name(
        args.account
    )
    search_id = (
        f"{group_id}/providers/microsoft.search/searchservices/"
        f"{search_service_name.lower()}"
    )
    if search_id not in preexisting:
        availability = az_rest(
            "post",
            f"https://management.azure.com/subscriptions/{args.subscription}"
            f"/providers/Microsoft.Search/checkNameAvailability"
            f"?api-version={SEARCH_API_VERSION}",
            body={
                "name": search_service_name,
                "type": "searchServices",
            },
        )
        if not isinstance(availability, dict):
            print("Cannot check the Search service name; no resources were changed.")
            return False
        if availability.get("nameAvailable") is not True:
            print(
                f"The Azure AI Search service name {search_service_name} is already "
                "in use. Choose a different environment name before provisioning; "
                "setup does not substitute one."
            )
            return False
    return True
