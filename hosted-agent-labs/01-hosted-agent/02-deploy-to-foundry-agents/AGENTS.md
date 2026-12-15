# Lab 01.2 run instructions

## Goal
Explore the Lab 01.1 shopping assistant with a Responses host, then run it locally and on Foundry.

## Prerequisites and state
- Read the README and root `AGENTS.md`.
- Python 3.14, `uv`, `az`, `azd`, `az login`, and `azd auth login`.
- Existing Foundry project and chat deployment from Lab 01.1.
- Foundry User and Foundry Project Manager on the existing project.
- Use a `LAB_ID` unique among learners sharing the project.
- Run all commands from the repository root.
- Resume an existing agent configuration; don't regenerate `LAB_ID` just to retry.

## Settings
- `FOUNDRY_PROJECT_ENDPOINT` — non-secret; selected project, stored in the azd environment.
- `AZURE_AI_PROJECT_ID` — non-secret; selected Foundry project resource ID in the `setup-foundry` azd environment.
- `FOUNDRY_MODEL` — non-secret; selected model deployment in the `setup-foundry` azd environment.
- `AZURE_AI_MODEL_DEPLOYMENT_NAME` — non-secret; selected model deployment, stored in the azd environment.
- `LAB_ID` — non-secret; unique learner ID, stored in the azd environment.
- Settings are managed by azd. Never print `.azure` environment values.

## Steps
1. Follow README steps 1-2: explain the prepared Responses host, then run `azd ai agent init` from the repository root. The command reads the existing project ID and model deployment from the `setup-foundry` azd environment and passes them to `init`; answer any remaining azd prompts. Don't create a Foundry project or model deployment.
2. Verify the generated `azure.yaml` configures only Responses. Run `azd ai agent doctor --local-only`; stop if a local check fails.
3. Before the first local run, prepare the app's Python 3.14 environment at `hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant/.venv` (separate from the repository-root `.venv`):
   - On x64 / Apple Silicon: `uv venv --python 3.14 hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant/.venv` (skip if already correct).
   - On Windows on Arm (PowerShell): set `$env:UV_PYTHON_ARCH = 'x86_64'`, run `uv venv --clear --python cpython-3.14-windows-x86_64 hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant\.venv`, and verify `& "hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant\.venv\Scripts\python.exe" -c "import sys, sysconfig; print(sys.version, sysconfig.get_platform())"` prints `win-amd64`.
   - Run `azd ai agent run <agent-name> --no-client` in the same terminal, let azd install requirements, and wait for port 8088 to be ready. Invoke from another terminal with `azd ai agent invoke <agent-name> --local --protocol responses "..."`
4. Ask the learner to review the project and cost note before deploying. Deploy with `azd deploy <agent-name>` only after they confirm.
5. Check status and guide the learner through the Playground return flow.
6. Follow README step 5 using only Responses. Start with `--new-session --new-conversation`, then send the price follow-up with neither flag. Optionally run `invoke_agent.py` to demonstrate calling the deployed agent programmatically via the OpenAI Python client (Responses API) with Entra ID.

## Human steps
- At init, explain that an azd project-name prompt is for the local `azure.yaml` project label; `--project-id` selects the existing Foundry project.
- Before deploy, explain hosted compute and model usage costs; wait for confirmation.
- Ask before deleting the agent or any Azure resource.

## Verify
- The local Responses invocation returns the order and price and calls `lookup_order`.
- The deployed agent is active and returns the expected simulated return in the Playground.
- The remote CLI conversation identifies the Trail Daypack, then returns its $69 price without the learner repeating the order number.
- Never claim a real return or refund occurred.

## Teach-back
1. What does `ResponsesHostServer` add to the LangGraph app?
2. What does the Responses protocol provide that a custom Invocations payload doesn't?
3. Why is `azure.yaml` at the repository root?

## Cost
Local and remote model calls may incur usage charges. A deployed agent incurs hosted compute costs until deleted.

## Cleanup
Keep the agent for later workshop labs. [Lab 08](../../08-clean-up/) covers cleanup. Ask before deleting the agent or any Azure resource. Do not delete the shared project or model deployment.

## Known issues
- Authentication or access errors: verify `az login`, `azd auth login`, and the required project roles.
- Missing model setting: reselect the existing model deployment through azd; never print environment values.
- Dependency build errors: check the command output and `requirements.txt`.
- Windows on Arm wheel errors (`tiktoken` or `cryptography` during `azd ai agent run`): `azd` uses `shopping-assistant\.venv`, not the repo-root `.venv`. Set `$env:UV_PYTHON_ARCH = 'x86_64'`, recreate `shopping-assistant\.venv` with `uv venv --clear --python cpython-3.14-windows-x86_64`, confirm `sysconfig.get_platform()` is `win-amd64`, and rerun `azd ai agent run` without disabling wheel-only installs. See [Windows on Arm](../../../getting-started/01-prerequisites/README.md#windows-on-arm).
- Initial source deployment can take several minutes; wait for success before show/invoke.
- `--new-session` alone can retain response history; also use `--new-conversation` for a fresh test.
- `httpx.HTTPStatusError` import error: reinstall this lab's requirements with `uv`; the current LangGraph SDK needs HTTPX below 1.0.

## Don't
- Don't change Lab 01.1.
- Don't create a new project, model deployment, registry, or container image.
- Don't add Invocations or Activity to this lab's protocol list.
- Don't print `.azure` values, credentials, or tokens.
- Use only the workshop's sample orders; never execute a refund.
