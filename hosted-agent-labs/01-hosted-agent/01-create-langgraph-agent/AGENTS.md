# Lab 01.1 run instructions

## Goal
Review and run the supplied LangGraph shopping assistant locally, and observe its tool calls.

## Prerequisites and state
- Python 3.14, `uv`, and `az` installed; `az login` completed.
- A Foundry project, ready chat model deployment, and Foundry User access.
- The project is retained for [Lab 01.2](../02-deploy-to-foundry-agents/).

## Settings
- `FOUNDRY_PROJECT_ENDPOINT` — non-secret; from `azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry`.
- `MODEL_DEPLOYMENT_NAME` — non-secret; from `azd env get-value FOUNDRY_MODEL --cwd setup-foundry`.
- README step 1 writes both into `.env` without printing them. `.env` contains no credentials. Never print its contents.

## Steps
1. Read the README and ask before changing Azure resources.
2. Install dependencies and configure `.env` as described in README step 1. The app is already supplied in `shopping-assistant/` (`main.py` and `store_tools.py`); walk the learner through the model connection, tools, and prompt in README steps 2-4 before running it.
3. Run `main.py`; try shopping advice, an order question, and a return as described in README step 5. Edit `SYSTEM_PROMPT` as described in step 4 and compare the shopping answer before and after the change.
4. Test the late-order rule by calling `create_return` directly from the Python REPL, as shown in README step 6.
5. Keep the project for [Lab 01.2](../02-deploy-to-foundry-agents/).

PowerShell commands (from the repository root):
```powershell
$app = 'hosted-agent-labs\01-hosted-agent\01-create-langgraph-agent\shopping-assistant'
uv venv --python 3.14
uv pip install -r "$app\requirements.txt"
if (-not (Test-Path "$app\.env")) { Copy-Item "$app\.env.example" "$app\.env" }
```

Bash commands (from the repository root):
```bash
app=hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/shopping-assistant
uv venv --python 3.14
uv pip install -r "$app/requirements.txt"
cp -n "$app/.env.example" "$app/.env"
```

Then run the README step 1 commands that copy the settings into `.env`. Report only `Settings written to .env`.

## Human steps
Ask the learner to verify the model deployment and Foundry User permission in the portals.

## Verify
The learner can explain when advice needs no tool, what the prompt asks before using an order number, and how the tool enforces return eligibility. Check that the direct late-order call in step 6 returns `not_eligible`; do not claim live model behavior was tested unless the learner runs it.

## Teach-back
Ask how the model's tool call reaches Python, why the tool result returns to the model, and how the agent remembers the order in a follow-up question.

## Cost
Local inference uses the Foundry model deployment and may incur usage charges.

## Cleanup
Do not delete the project; [Lab 01.2](../02-deploy-to-foundry-agents/) uses it. Follow the workshop cleanup instructions only after the learner finishes the relevant labs and confirms deletion.

## Known issues
- Local authentication or access failure: first follow [local credential selection](README.md#use-your-azure-cli-sign-in-for-a-local-run); a VM identity can take precedence over Azure CLI. Check sign-in if token acquisition fails, and check Foundry User access for the selected identity if Foundry returns `403`. Remove the override before hosted deployment; don't grant permissions automatically.
- On Intel macOS, the locked `cryptography` has no compatible wheel. Follow [macOS on Intel](../../../getting-started/01-prerequisites/README.md#macos-on-intel).
- On Windows on Arm, `uv` may report no compatible `cryptography` or `tiktoken` wheel. Follow the [Windows on Arm setup](../../../getting-started/01-prerequisites/README.md#windows-on-arm), including the steps for an existing virtual environment, and install the requirements again.

## Don't
- Never print `.env`, credentials, keys, or connection strings.
- Use only the workshop's example orders; do not enter real personal data.
- Never execute a refund or claim the tool issued one.
- Never provision, assign roles, or delete resources without learner approval.
