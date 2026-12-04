"""Delete the Azure CLI user's memories without deleting the shared store."""
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import AzureError
from azure.identity import AzureCliCredential

ROOT = Path(__file__).resolve().parents[2]


def setting(name: str) -> str | None:
    result = subprocess.run(
        [shutil.which("azd") or "azd", "env", "get-value", name],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main() -> int:
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    store = setting("MEMORY_STORE_NAME")
    if not endpoint or not store:
        print("FOUNDRY_PROJECT_ENDPOINT or MEMORY_STORE_NAME is missing.")
        return 1
    account = subprocess.run(
        [shutil.which("az") or "az", "ad", "signed-in-user", "show",
         "--query", "id", "--output", "tsv"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    scope = account.stdout.strip()
    if account.returncode or not scope:
        print("Cannot identify the Azure CLI user. Run az login with your workshop account.")
        return 1
    try:
        scope = str(UUID(scope))
    except ValueError:
        print("Azure CLI did not return a valid user object ID. No memories deleted.")
        return 1
    print("This deletes profile and chat summary memories for your signed-in account only.")
    print("The shared store, other shoppers, conversations, and checkpoints are not deleted.")
    print("Stop sending messages and wait for pending memory extraction before continuing.")
    try:
        confirmation = input("Type DELETE MY MEMORIES to continue: ")
    except EOFError:
        print("Cancelled: confirmation was not supplied.")
        return 1
    if confirmation != "DELETE MY MEMORIES":
        print("Cancelled: no memories deleted.")
        return 0
    try:
        with (
            AzureCliCredential() as credential,
            AIProjectClient(endpoint=endpoint, credential=credential) as project,
        ):
            result = project.beta.memory_stores.delete_scope(name=store, scope=scope)
    except AzureError as error:
        print(f"Memory deletion failed ({type(error).__name__}); check sign-in and project access.")
        return 1
    if result.deleted:
        print("Your memories were deleted. Start a new conversation next time.")
    else:
        print("No memories were found for your account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
