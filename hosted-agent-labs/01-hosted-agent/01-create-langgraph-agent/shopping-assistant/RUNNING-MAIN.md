# Run and troubleshoot `main.py`

Use this guide to diagnose a local run of the supplied LangGraph shopping
assistant. For the learning sequence, sample prompts, and a detailed explanation
of the code, follow the [lab README](../README.md).

The assistant runs locally, calls a chat model in Microsoft Foundry, and uses
synthetic sample orders. It does not save a return request or issue a refund.

## Before you run

Complete the [prerequisite checks](../../../../getting-started/01-prerequisites/README.md).
For this lab you need:

- Python 3.14, `uv`, and Azure CLI.
- An Azure CLI sign-in with access to the Foundry project.
- A Foundry project, a chat model deployment, and **Foundry User** access.
- The repository root as your current terminal directory.

Run the prerequisite checker first:

=== "macOS / Linux (bash)"

    ```bash
    python3 scripts/check_prereqs.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    python scripts/check_prereqs.py
    ```

**Check:** The checker ends with `RESULT: ready`. If a tool is missing or too
old, use the link in the prerequisite guide, then run the checker again.

## Set up the local app

From the repository root, choose your shell:

=== "macOS / Linux (bash)"

    ```bash
    app=hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/shopping-assistant
    az login
    uv venv --python 3.14
    uv pip install -r "$app/requirements.txt"
    cp -n "$app/.env.example" "$app/.env"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $app = 'hosted-agent-labs\01-hosted-agent\01-create-langgraph-agent\shopping-assistant'
    az login
    uv venv --python 3.14
    uv pip install -r "$app\requirements.txt"
    if (-not (Test-Path "$app\.env")) { Copy-Item "$app\.env.example" "$app\.env" }
    ```

If a command reports that `.venv` already exists, keep using that environment
and continue to the next command. Never print `.env` into chat or commit it.

Run [Step 1 of the lab](../README.md#step-1-set-up-the-app) to populate
`FOUNDRY_PROJECT_ENDPOINT` and `MODEL_DEPLOYMENT_NAME` without printing their
values. If the `setup-foundry` environment is unavailable, edit `.env` locally:
use the project endpoint from the Foundry project's home page and the deployment
name from **Build > Models**.

## Start the chat

Set `app` again if this is a new terminal, then choose your shell:

=== "macOS / Linux (bash)"

    ```bash
    app=hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/shopping-assistant
    uv run python "$app/main.py"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $app = 'hosted-agent-labs\01-hosted-agent\01-create-langgraph-agent\shopping-assistant'
    uv run python "$app\main.py"
    ```

Try the sample conversations in [Step 5](../README.md#step-5-chat-with-a-customer).
Type `exit` or press **Ctrl+C** to stop.

## Troubleshoot errors

| Symptom | Check and fix |
| --- | --- |
| A prerequisite command is missing or too old | Follow the [tool installation and update instructions](../../../../getting-started/01-prerequisites/README.md#install-the-shared-tools), reopen the terminal, and rerun the prerequisite checker. |
| `uv pip install` fails with a timeout, connection, `401`/`403`, certificate, or hash error | Do not disable hashes or TLS checks. Follow [Package installation troubleshooting](../../../../getting-started/01-prerequisites/README.md#package-installation-troubleshooting), then retry the exact install command above. |
| `uv` cannot find a `cryptography` wheel on Intel macOS | Follow [macOS on Intel](../../../../getting-started/01-prerequisites/README.md#macos-on-intel) and use a Linux or Windows environment for this lab. |
| `uv` cannot find a `cryptography` or `tiktoken` wheel on Windows on Arm | Follow [Windows on Arm](../../../../getting-started/01-prerequisites/README.md#windows-on-arm). Recreate the existing repository-root `.venv` as x64 Python 3.14, verify `win-amd64`, and install the requirements again. |
| `KeyError` for `FOUNDRY_PROJECT_ENDPOINT` or `MODEL_DEPLOYMENT_NAME` | Confirm `.env` exists beside `main.py`, then rerun the lab's Step 1 configuration commands. If needed, set the two values locally without printing the file. |
| Azure CLI sign-in fails, or a request returns `401` | Run `az login` again with the account that has access to the project. If you are on a VM and another identity may be selected, use [the Azure CLI-only local run](../README.md#use-your-azure-cli-sign-in-for-a-local-run). |
| Token acquisition works but Foundry returns `403` | Check that the identity actually used for this local run has **Foundry User** access. Do not assign the role to a VM as a workaround, and do not share raw identity logs or tokens. |
| The project or model deployment is not found | Confirm that the endpoint and deployment name in `.env` refer to the same Foundry project. The deployment name must exactly match an entry under **Build > Models**. |
| `ModuleNotFoundError` | Run the setup commands from the repository root, then rerun the app. On Windows on Arm, first correct the Python architecture as described above. |
| The assistant returns unsupported order details or a refund claim | Stop and compare its response with the visible tool result. The synthetic tools only look up sample orders and prepare an in-memory preview; never treat the output as a submitted return or issued refund. |

If the error remains, capture only the error text needed to identify it. Before
sharing it, remove tokens, account identifiers, endpoints, and any `.env`
contents.
