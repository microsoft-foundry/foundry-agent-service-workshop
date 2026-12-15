# Lab 07 (Latency): instructions for coding agents

Read the root `AGENTS.md` and this lab's `README.md` before running commands.

## Goal

Measure latency across scenarios without treating a small sample as an SLA.

## Prerequisites and state

- Use the learner's deployed Lab 04 memory agent, `shopping-assistant-<LAB_ID>`,
  from the root azd environment. A no-snapshot agent or matched version pair is
  optional and instructor-provided. Don't deploy or modify agents.
- Treat blocking memory recall as part of the workload. Memory updates begin after
  the answer, but repeated test trials can affect later recall in the caller's scope.
- Prefer a matched version pair. Do not run the snapshot comparison when the
  workload depends on `$HOME` or local files surviving idle resume.
- Require `Foundry User` on the Foundry project, the Getting ready Python and `uv`
  setup, and `az login`.
- Run commands from the repository root and use its Python 3.14 environment.
- If the class shares one comparison target pair, confirm the instructor configured
  a cost alert.

## Settings

All settings are non-secret. Load them from `.env`; never print the file.

| Name | Secret? | Source |
|---|---|---|
| `FOUNDRY_PROJECT_ENDPOINT` | No | `azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry` |
| `FOUNDRY_AGENT_NAME` | No | `shopping-assistant-` plus `azd env get-value LAB_ID` |
| `FOUNDRY_MODEL` | No | `azd env get-value FOUNDRY_MODEL --cwd setup-foundry` |
| `FOUNDRY_AGENT_NO_SNAPSHOT_NAME` | No | Optional matched no-snapshot agent |
| `FOUNDRY_AGENT_SNAPSHOT_VERSION` | No | Optional snapshot-enabled version |
| `FOUNDRY_AGENT_NO_SNAPSHOT_VERSION` | No | Optional matched no-snapshot version |
| `LAB_LATENCY_SAMPLES` | No | Local sample default; normally `5` |
| `LAB_LATENCY_TIMEOUT_SECONDS` | No | Local request timeout |
| `LAB_LATENCY_OUTPUT_DIR` | No | Local evidence directory |

## Steps

1. Install the requirements and write the three required settings to
   `hosted-agent-labs/07-latency/.env` with README step 1's bash or PowerShell block, without
   printing values. Run the preflight command from the README.
2. Before each experiment, ask the learner to predict which latency stage will move.
3. Run `baseline`, `sessions`, and `prompt-size` in README order.
4. Run `snapshots` only when a matched agent or version comparator is configured and
   preflight passes.
5. Run `all` for the diagnosis challenge or the README's `report` command to
   reprint saved evidence without invoking an agent.

## Human steps

- Stop when settings, roles, active agents, or snapshot flags are missing.
- Confirm before starting model-backed scenarios on shared comparison targets.
- Ask before deleting anything other than sessions created by the runner.

## Verify

- Preflight reports every configured target active and, if a comparator is set,
  the expected snapshot flags.
- Each completed run reports `PASS`; failed requests or cleanup keep the run failed.
- Run `uv run python -m unittest discover -s hosted-agent-labs/07-latency/tests`.
- If Ruff 0.17.3 or later is already available, also run
  `ruff format --check hosted-agent-labs/07-latency` and `ruff check hosted-agent-labs/07-latency`.

## Teach-back

1. Why is a fresh session not necessarily a cold start?
2. Why is Foundry Memory recall part of TTFT even when platform stages are stable?
3. What state does a memory snapshot restore, and what state remains per session?
4. Why can a five-sample P95 guide diagnosis but not define an SLA?

## Cost

Each sample uses model and Hosted Agent compute, runs one memory search, and starts
one post-reply memory update that calls the chat and embedding models. Long-prompt
trials also pass their prompts through that update. Use a budget alert and keep five
samples.

## Cleanup

On cleanup failure, stop runs, retain JSON, and ask the instructor to reconcile; keep
shared agents.

## Known issues

- For local runner authentication errors or a missing caller user ID, check [local credential selection](../01-hosted-agent/01-create-langgraph-agent/README.md#use-your-azure-cli-sign-in-for-a-local-run) before checking sign-in or permissions.
- Missing snapshot comparator skips only README step 5.
- On Intel macOS, use a Linux or Windows environment; see [macOS on Intel](../../getting-started/01-prerequisites/README.md#macos-on-intel).
- Checkpointed agents require Responses storage; keep the runner's `store=True`.
- Missing debug headers or token usage limits the diagnosis; retain request IDs.
- Quota or shared-load effects invalidate a latency comparison.

## Don't

- Don't print `.env`, tokens, session IDs, connection strings, or answer text.
- Don't assign roles, deploy agents, raise sample counts, or delete shared resources
  without approval.
- Don't claim a production SLA or causal snapshot improvement from this small lab.
