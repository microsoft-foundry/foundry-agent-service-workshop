import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5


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
ARM_RESOURCE = "https://management.azure.com"
ARM_SCOPE = "https://management.azure.com/.default"
AZ = shutil.which("az.cmd" if os.name == "nt" else "az") or (
    "az.cmd" if os.name == "nt" else "az"
)
AZD = shutil.which("azd") or "azd"

IDENTITY_NOT_SIGNED_IN = "not_signed_in"
IDENTITY_SUBSCRIPTION_NOT_RESOLVED = "subscription_not_resolved"
IDENTITY_DIRECTORY_LOOKUP_BLOCKED = "directory_lookup_blocked"
IDENTITY_SERVICE_PRINCIPAL = "service_principal"
IDENTITY_INVALID_PRINCIPAL_ID = "invalid_principal_id"
IDENTITY_ACCOUNT_MISMATCH = "account_mismatch"

IDENTITY_FAILURE_MESSAGES = {
    IDENTITY_NOT_SIGNED_IN: (
        "Azure sign-in is required. Run az login and azd auth login with the same "
        "account, then try again."
    ),
    IDENTITY_SUBSCRIPTION_NOT_RESOLVED: (
        "Could not resolve your Azure subscription. Select or set the intended "
        "subscription (for example with az account set or "
        "azd -C setup-foundry env set AZURE_SUBSCRIPTION_ID <subscription-id>), "
        "then try again."
    ),
    IDENTITY_DIRECTORY_LOOKUP_BLOCKED: (
        "Azure sign-in succeeded, but the Microsoft Graph directory lookup was "
        "blocked. Setup can use the Azure Resource Manager token oid claim or "
        "AZURE_PRINCIPAL_ID as a fallback, or ask a tenant administrator for "
        "directory access."
    ),
    IDENTITY_SERVICE_PRINCIPAL: (
        "Signed in as a service principal instead of a user account. "
        "Sign in as a user account with az login and azd auth login, then try again."
    ),
    IDENTITY_INVALID_PRINCIPAL_ID: (
        "AZURE_PRINCIPAL_ID is not a valid GUID. Correct or remove "
        "AZURE_PRINCIPAL_ID, then try again."
    ),
    IDENTITY_ACCOUNT_MISMATCH: (
        "Azure CLI (az) and Azure Developer CLI (azd) are signed in as different "
        "accounts. Run az login and azd auth login with the same user account, "
        "then try again."
    ),
}


@dataclass(frozen=True)
class LearnerIdentity:
    principal_id: str | None = None
    source: str | None = None
    failure_category: str | None = None

    @property
    def ok(self) -> bool:
        return self.principal_id is not None and self.failure_category is None


def identity_failure_message(category: str | None) -> str:
    if category and category in IDENTITY_FAILURE_MESSAGES:
        return IDENTITY_FAILURE_MESSAGES[category]
    return IDENTITY_FAILURE_MESSAGES[IDENTITY_NOT_SIGNED_IN]


def _is_valid_guid(value: str | None) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        UUID(value.strip())
    except ValueError:
        return False
    return True


def _decode_jwt_payload(token: str | None) -> dict | None:
    """Decode a JWT payload in memory only; never print, log, or store the token."""
    if not isinstance(token, str):
        return None
    parts = token.split(".")
    if len(parts) != 3 or not parts[1]:
        return None
    payload = parts[1]
    padding = "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload + padding)
        claims = json.loads(decoded.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return claims if isinstance(claims, dict) else None


def _is_service_principal_claims(claims: dict) -> bool:
    return str(claims.get("idtyp") or "").strip().lower() == "app"


def _claim_username(claims: dict) -> str | None:
    for key in ("upn", "preferred_username", "unique_name"):
        value = claims.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return None


def _classify_az_error(stderr: str | None) -> str | None:
    text = (stderr or "").lower()
    if not text:
        return None
    if any(
        marker in text
        for marker in (
            "service principal",
            "serviceprincipal",
            "managed identity",
            "managedidentity",
        )
    ):
        return IDENTITY_SERVICE_PRINCIPAL
    if any(
        marker in text
        for marker in (
            "aadsts530084",
            "token protection",
            "device bound",
            "conditional access",
            "aadsts5300",
            "authorization_requestdenied",
            "insufficient privileges",
            "graph.microsoft.com",
            "microsoft graph",
            "directory lookup",
            "access denied",
            "forbidden",
            "403",
        )
    ):
        return IDENTITY_DIRECTORY_LOOKUP_BLOCKED
    if any(
        marker in text
        for marker in (
            "az login",
            "not logged in",
            "no accounts",
            "refresh token",
            "interactionrequired",
            "aadsts700082",
            "aadsts50076",
            "aadsts50079",
            "aadsts70043",
            "token has expired",
            "re-authenticate",
        )
    ):
        return IDENTITY_NOT_SIGNED_IN
    return None


def _run_quiet(command: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None


def _arm_token_claims(
    subscription: str | None = None,
) -> tuple[dict | None, str | None]:
    command = [
        AZ,
        "account",
        "get-access-token",
        "--resource",
        ARM_RESOURCE,
        "--output",
        "json",
    ]
    if subscription:
        command.extend(["--subscription", subscription])
    result = _run_quiet(command)
    if result is None:
        return None, IDENTITY_NOT_SIGNED_IN
    if result.returncode != 0:
        return None, _classify_az_error(result.stderr)
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return None, None
    token = data.get("accessToken") if isinstance(data, dict) else None
    claims = _decode_jwt_payload(token)
    return claims, None


def _az_account_info(subscription: str | None = None) -> tuple[dict | None, str | None]:
    command = [AZ, "account", "show", "--output", "json"]
    if subscription:
        command.extend(["--subscription", subscription])
    result = _run_quiet(command)
    if result is None:
        return None, IDENTITY_NOT_SIGNED_IN
    if result.returncode != 0:
        return None, _classify_az_error(result.stderr)
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return None, None
    return (data if isinstance(data, dict) else None), None


def diagnose_subscription_failure() -> str:
    result = _run_quiet([AZ, "account", "show", "--query", "id", "--output", "tsv"])
    if result is None:
        return IDENTITY_NOT_SIGNED_IN
    if result.returncode != 0:
        category = _classify_az_error(result.stderr)
        if category == IDENTITY_NOT_SIGNED_IN:
            return IDENTITY_NOT_SIGNED_IN
    return IDENTITY_SUBSCRIPTION_NOT_RESOLVED


def resolve_learner_identity(subscription: str | None = None) -> LearnerIdentity:
    """Resolve the signed-in learner's Entra object ID without printing secrets.

    Tries sources in order:
    1. AZURE_PRINCIPAL_ID (must be a valid GUID if set)
    2. oid claim from an Azure Resource Manager token (decoded in memory only)
    3. az ad signed-in-user show (final fallback)
    """
    raw_principal_id = os.environ.get("AZURE_PRINCIPAL_ID")
    if raw_principal_id is not None and raw_principal_id != "":
        candidate = raw_principal_id.strip()
        if not _is_valid_guid(candidate):
            return LearnerIdentity(failure_category=IDENTITY_INVALID_PRINCIPAL_ID)
        if (
            os.environ.get("AZURE_PRINCIPAL_TYPE", "").strip().lower()
            == "serviceprincipal"
        ):
            return LearnerIdentity(failure_category=IDENTITY_SERVICE_PRINCIPAL)
        return LearnerIdentity(principal_id=candidate, source="env")

    claims, token_error = _arm_token_claims(subscription=subscription)
    if claims:
        if _is_service_principal_claims(claims):
            return LearnerIdentity(failure_category=IDENTITY_SERVICE_PRINCIPAL)
        oid = claims.get("oid")
        if isinstance(oid, str) and _is_valid_guid(oid):
            return LearnerIdentity(principal_id=oid.strip(), source="arm-token")

    graph_result = _run_quiet(
        [AZ, "ad", "signed-in-user", "show", "--query", "id", "--output", "tsv"]
    )
    if graph_result is not None and graph_result.returncode == 0:
        candidate = graph_result.stdout.strip()
        if _is_valid_guid(candidate):
            return LearnerIdentity(principal_id=candidate, source="graph")

    graph_error = (
        _classify_az_error(graph_result.stderr)
        if graph_result is not None
        else IDENTITY_NOT_SIGNED_IN
    )
    if graph_error in (
        IDENTITY_SERVICE_PRINCIPAL,
        IDENTITY_DIRECTORY_LOOKUP_BLOCKED,
        IDENTITY_NOT_SIGNED_IN,
    ):
        return LearnerIdentity(failure_category=graph_error)
    if token_error == IDENTITY_NOT_SIGNED_IN:
        return LearnerIdentity(failure_category=IDENTITY_NOT_SIGNED_IN)

    account, account_error = _az_account_info(subscription=subscription)
    if account is None:
        return LearnerIdentity(
            failure_category=account_error or IDENTITY_NOT_SIGNED_IN
        )
    user_type = str(((account.get("user") or {}).get("type") or "")).strip().lower()
    if user_type in {"serviceprincipal", "managedidentity"}:
        return LearnerIdentity(failure_category=IDENTITY_SERVICE_PRINCIPAL)
    return LearnerIdentity(failure_category=IDENTITY_DIRECTORY_LOOKUP_BLOCKED)


def check_az_azd_account_match(subscription: str | None = None) -> str | None:
    """Return a failure category if az and azd are signed in as different accounts."""
    az_oid: str | None = None
    az_name: str | None = None
    claims, _ = _arm_token_claims(subscription=subscription)
    if claims:
        if _is_service_principal_claims(claims):
            return IDENTITY_SERVICE_PRINCIPAL
        oid = claims.get("oid")
        if isinstance(oid, str) and _is_valid_guid(oid):
            az_oid = oid.strip().lower()
        az_name = _claim_username(claims)
    if az_oid is None:
        account, _ = _az_account_info(subscription=subscription)
        if account:
            user = account.get("user") or {}
            user_type = str(user.get("type") or "").strip().lower()
            if user_type in {"serviceprincipal", "managedidentity"}:
                return IDENTITY_SERVICE_PRINCIPAL
            name = user.get("name")
            if isinstance(name, str) and name.strip():
                az_name = name.strip().lower()

    azd_oid: str | None = None
    azd_name: str | None = None
    azd_token_result = _run_quiet(
        [AZD, "auth", "token", "--scope", ARM_SCOPE, "--output", "json"]
    )
    if azd_token_result is not None:
        if azd_token_result.returncode == 0:
            try:
                data = json.loads(azd_token_result.stdout)
            except ValueError:
                data = None
            token = data.get("token") if isinstance(data, dict) else None
            azd_claims = _decode_jwt_payload(token)
            if azd_claims:
                if _is_service_principal_claims(azd_claims):
                    return IDENTITY_SERVICE_PRINCIPAL
                oid = azd_claims.get("oid")
                if isinstance(oid, str) and _is_valid_guid(oid):
                    azd_oid = oid.strip().lower()
                azd_name = _claim_username(azd_claims)
        else:
            stderr_lower = (azd_token_result.stderr or "").lower()
            if "not logged in" in stderr_lower or "azd auth login" in stderr_lower:
                return IDENTITY_NOT_SIGNED_IN

    if azd_oid is None:
        status_result = _run_quiet([AZD, "auth", "status", "--output", "json"])
        if status_result is not None and status_result.returncode == 0:
            try:
                status_data = json.loads(status_result.stdout)
            except ValueError:
                status_data = None
            if isinstance(status_data, dict):
                status_value = str(status_data.get("status") or "").strip().lower()
                if status_value in {"notloggedin", "not logged in"}:
                    return IDENTITY_NOT_SIGNED_IN
                if str(status_data.get("type") or "").strip().lower() == "serviceprincipal":
                    return IDENTITY_SERVICE_PRINCIPAL
                email = status_data.get("email")
                if isinstance(email, str) and email.strip():
                    azd_name = email.strip().lower()

    if azd_oid is None:
        env_principal = os.environ.get("AZURE_PRINCIPAL_ID", "").strip()
        if _is_valid_guid(env_principal):
            azd_oid = env_principal.lower()

    if az_oid and azd_oid:
        return IDENTITY_ACCOUNT_MISMATCH if az_oid != azd_oid else None
    if az_name and azd_name:
        return IDENTITY_ACCOUNT_MISMATCH if az_name != azd_name else None
    return None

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


def az_json(*args: str, allow_empty: bool = False, report_error: bool = False):
    try:
        result = subprocess.run(
            [AZ, *args, "--output", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        if report_error:
            print(f"Azure CLI could not start: {error}", file=sys.stderr)
        return None
    if result.returncode:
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
):
    args = ["rest", "--method", method, "--url", url]
    if resource:
        args += ["--resource", resource]
    if headers:
        args += ["--headers", *headers]
    if body is None:
        return az_json(*args, allow_empty=allow_empty, report_error=report_error)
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
        )
    finally:
        os.unlink(handle.name)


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


def has_role_assignment(
    subscription: str, principal_id: str, role_id: str, scope: str
) -> bool | None:
    result = subprocess.run(
        [
            AZ,
            "role",
            "assignment",
            "list",
            "--scope",
            scope,
            "--include-inherited",
            "--subscription",
            subscription,
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        return None
    try:
        assignments = json.loads(result.stdout)
    except ValueError:
        return None
    if not isinstance(assignments, list):
        return None
    target = scope.rstrip("/").lower()
    return any(
        item.get("principalId", "").lower() == principal_id.lower()
        and item.get("roleDefinitionId", "").rstrip("/").split("/")[-1].lower()
        == role_id.lower()
        and (
            target == (assigned := item.get("scope", "").rstrip("/").lower())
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


def validate_model_and_search(
    args, preexisting: set[str] | None = None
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
    offerings = az_rest("post", SEARCH_OFFERINGS_URL)
    try:
        region = next(
            item
            for item in offerings["regions"]
            if item.get("regionName", "").replace(" ", "").lower()
            == args.search_location.lower()
        )
        basic = any(
            (item.get("sku") or {}).get("name", "").lower() == "basic"
            for item in region.get("skus", [])
        )
        semantic = any(
            item.get("name") == "SemanticSearch" for item in region.get("features", [])
        )
    except StopIteration:
        basic = semantic = False
    except (TypeError, KeyError, AttributeError):
        print("Cannot check Azure AI Search availability; no resources were changed.")
        return False
    if not basic:
        print(
            f"Azure AI Search Basic tier is not available in {args.search_location} "
            "right now. Choose a different Search region; setup does not substitute one."
        )
        return False
    if not semantic:
        print(
            f"Semantic ranker is not available in {args.search_location}. Choose a "
            "different Search region."
        )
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
