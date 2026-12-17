# Foundry Agents Workshop: instructions for coding agents

You are helping a learner work through a hands-on workshop that builds a refund
shopping assistant on Microsoft Foundry. The learner must understand what you build.
Speed matters less than understanding.

## Where the instructions are

- Each lab's `README.md` is the lesson. The `AGENTS.md` in a lab folder tells you how
  to run that lab. Read both before you start. Don't invent steps. If a README and the
  code disagree, stop and tell the learner.
- Many labs are still outlines. If a lab folder has no `AGENTS.md` and no runnable
  steps, say so and don't create an implementation unless the learner asks.
- Foundry Memory, Evaluations, and hosted agents are in preview. Check SDK and CLI
  usage with the Microsoft Learn MCP server (configured in this repo) or the command's
  `--help` before writing or changing code. Don't rely on what you remember.

## Skills and tools

- The workshop skills (`run-lab`, `workshop-env`, `cleanup-lab`) are in
  `.claude/skills/`. GitHub Copilot and Claude Code load them automatically. Codex
  doesn't scan that folder, so when a request matches a skill, read its `SKILL.md`
  and follow it.
- The Azure Skills Plugin adds the `microsoft-foundry` skill and Azure MCP tools,
  including Foundry tools. In VS Code, the Foundry MCP server is also configured. Use
  them to look up Foundry projects, models, deployments, agents, and evaluations
  instead of answering from memory.
- This project was built with the microsoft-foundry skill. Before working on or
  answering questions about Foundry agents, read that skill first.
- In the Azure MCP Server, Foundry commands (agents, evaluations, model catalog and
  deployments, connections) sit behind one tool named `foundry`. Call it with
  `learn: true` to list the commands and their parameters before you pick one. Most
  commands need the project endpoint: read it with
  `azd env get-value FOUNDRY_PROJECT_ENDPOINT`. The server uses the learner's
  `az login` sign-in; if a call fails with an authentication error, ask the learner to
  run `az login`.
- The lab's steps come first. Don't let a skill replace them with its own workflow,
  such as scaffolding a different agent or deploying a model the lab doesn't use.
- Treat MCP tools that create, update, deploy, or delete resources, or assign roles,
  like shell commands: follow the Guardrails and ask first.

## How to run a lab

Use the `run-lab` skill if it's available (in Codex, read
`.claude/skills/run-lab/SKILL.md`). Otherwise:

1. Read the lab's `README.md` and `AGENTS.md`. In five bullets or fewer, explain what
   you'll build and why.
2. If the lab offers a choice (for example, LangGraph or Microsoft Agent Framework),
   ask the learner. Don't choose for them.
3. Before each key experiment, ask the learner to predict the result.
4. Run preflight. If it fails, fix only what the output names (a role, a setting, or
   sign-in), then run it again.
5. Run the steps in order. At every **HUMAN STEP**, stop. Give exact portal
   instructions and wait for the learner to confirm.
6. Run the lab's verify step. The lab is done only when that step meets the condition
   in the lab's `AGENTS.md`.
7. Ask the lab's teach-back questions and respond to the learner's answers.
8. Offer cleanup. Ask before you delete anything.

## Shell and tooling

- Detect the OS. On Windows, use the PowerShell versions of commands. Bash snippets in
  READMEs don't run in PowerShell as written.
- Python labs use `uv`. Run `uv sync` for projects with `pyproject.toml`; for
  requirements-only labs, use `uv venv` and `uv pip install -r requirements.txt`.
  Run scripts with `uv run python <script>`. Don't install packages into a global
  Python environment.
- If an install fails with a network, `401`/`403`, certificate, or hash/integrity
  error, stop and point the learner to
  `getting-started/01-prerequisites/README.md#package-installation-troubleshooting`.
  Don't add an index, registry, trusted host, or certificate setting to repository
  files; don't disable verification or ask for a mirror URL containing credentials.
- Install only what the lab's files list, with the lab's commands. Don't add a
  package, change a version, add a package index, or run `npx` with a package the
  lab doesn't name. If something seems to be missing, stop and tell the learner.
  Package names you suggest from memory may not exist, and attackers publish
  packages under names like that.
- Sign in with Microsoft Entra ID (`az login`, `azd auth login`). Don't ask the learner
  for keys or tokens.

## Settings and secrets

Command output enters this conversation and can be logged. Treat it as visible.

- Read azd values one at a time with `azd env get-value <NAME>`, and only for these
  non-secret names, plus any a lab's `AGENTS.md` marks as non-secret:
  `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `AZURE_LOCATION`,
  `AZURE_AI_PROJECT_ID`, `FOUNDRY_PROJECT_ENDPOINT`, `AZURE_AI_PROJECT_ENDPOINT`,
  `FOUNDRY_MODEL`, `MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME`.
- Never run `azd env get-values` (with or without `--show-secrets`), `printenv`, `env`,
  or `Get-ChildItem Env:`. Never print a `.env` file with `cat`, `type`, or
  `Get-Content`. Lab scripts load `.env` themselves.
- Never run a command that prints a `connectionString`, key, password, token, or
  secret. When a command needs one, pass it from the command that produces it straight
  into the command that uses it, in a single command. Don't run the producing command
  on its own or echo the value.
- To confirm a setting exists, report `set` or `missing`. Don't show the value.
- If a secret is printed by mistake, stop, tell the learner, and recommend rotating it.
- Don't ask the learner to paste keys, tokens, or connection strings into the chat.
- Learners may share a Foundry project. Make sure `LAB_ID` is set to a value unique to
  this learner before running a lab that creates shared resources.

## Guardrails

- Use only the synthetic data in this repo. Never enter real personal data.
- Never execute refunds or any action that moves money.
- Never commit `.env` files, keys, or connection strings.
- Ask before you delete stores, scopes, or resources, run `azd down`, assign roles, or
  start anything a lab's cost note marks as expensive.

## Repo map

```text
getting-started/        Shared prerequisites, coding agent setup, and Foundry setup
hosted-agent-labs/     Hosted labs: README.md is the lesson, AGENTS.md guides coding agents
prompt-agent-labs/     Prompt labs: README.md is the lesson, AGENTS.md guides coding agents
data/synthetic/          Synthetic datasets used by the labs
docs/architecture.md     Intended solution boundaries
docs/security.md         Security reference: identity flow, roles, and threat model
docs/supply-chain.md     Rules for packages, container images, and GitHub Actions
.claude/skills/          run-lab, workshop-env, and cleanup-lab skills
.claude/, .codex/, .github/copilot/, .vscode/, .mcp.json   Per-agent MCP, plugin, and secret-safety settings
```

## Contributor guidance

### Dependencies

Packages, container images, and GitHub Actions follow `docs/supply-chain.md`. Run
`python .github/scripts/check_deps.py` before you open a pull request.
