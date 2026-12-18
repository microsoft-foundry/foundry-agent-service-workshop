# Lab 02 (Observability and evaluations): instructions for coding agents

Read root `AGENTS.md` and the selected sub-lab README before running steps.

## Goal
- The learner can use traces, monitoring, and an evaluation baseline to investigate agent behavior.

## Prerequisites and state
- Lab 01 agent is deployed; its `azd` environment is selected at the repository root.
- `LAB_ID` is unique among learners sharing the Foundry project.
- `azd` is signed in; evaluation requires Foundry User on the Foundry resource.
- `azd ai eval version` is `1.0.0-beta.2` or later; if missing or older, ask before installing/upgrading the extension.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `AZURE_LOCATION`, `LAB_ID` | No | `azd env get-value <NAME>` |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Lab 01 `azd` environment; use as judge model |
| `FOUNDRY_PROJECT_ENDPOINT` | No | Root `azd` environment; used by the human-review script |
| Application Insights connection | No | `workshop-monitoring`, created by setup; read with `azd ai connection list --kind app-insights` |
| `AGENT_NAME`, `DATASET_NAME`, `EVAL_NAME` | No | `shopping-assistant-<LAB_ID>`, `refund-queries-<LAB_ID>`, `lab02-refund-baseline-<LAB_ID>` |
| Rubric and workflow evaluation names | No | `return-workflow-<LAB_ID>`, `return-workflow-quality-<LAB_ID>` |
| Connection strings, keys, tokens | Yes | Never print or request them; setup disables Application Insights key auth |

## Steps
### 02.1 Observability
1. Read its README. Confirm the single `workshop-monitoring` connection with auth type `ProjectManagedIdentity`; never create another Application Insights connection.
2. Ask before assigning the agent's instance identity **Monitoring Metrics Publisher** on that resource with the README's commands; without it, `execute_tool` spans are dropped.
3. Follow the return-question, trace, CLI-trace, script-based annotation, and monitoring steps; stop at every portal human step. Install `human-review/requirements.txt` into the existing root uv environment. The script uses Entra ID and enables experimental Foundry SDK GenAI tracing.

### 02.2 Evaluations
4. Read its README. Review the four queries and predict how the agent should respond.
5. If `refund-queries-$LAB_ID` is not listed, register `02-evals/data/refund-queries.jsonl` with `azd ai eval dataset create`.
6. Run `azd ai eval init` with the deployed agent, model deployment, registered dataset, Intent Resolution, and Task Adherence. Pin dataset version `1.0` in `evals/azure.eval.yaml`; keep ignored root `azure.yaml` locally.
7. Ask before starting agent and judge-model calls. Run `azd ai eval create`, `azd ai eval run start --wait`, and `azd ai eval run output list`.
8. Stop for portal review; ask the learner to choose a result and find its trace by agent, time, and input.
9. Explain that the overall score counts passing judgments out of eight (four questions times two evaluators), not a customer-success rate. Have the learner compare their own daypack verdict with the app's separate-confirmation instruction.
10. Follow `02-evals/AGENTS.md` and README steps 6-8. Review the rubric's reference records and conditional workflow; distinguish missing judge evidence from a missing lookup.
11. Register the reviewed rubric, add its exact name-only local catalog entry, and configure `return-workflow-quality-<LAB_ID>` with Intent Resolution and the rubric only. Keep earlier evaluations and run `agent-original` before deploying changes.
12. Review the supplied improved agent, change only its source path in root `azure.yaml`, and ask before deploying the same named service. Run `agent-improved` with the same judging configuration. Record both agent versions and the rubric version; don't publish a rubric version between the two runs.

## Human steps
- 02.1: Stop for portal setup, trace inspection, annotation rating/comment, and monitoring; give the time and message, then wait for confirmation. The learner runs the annotation script from the repository root.
- 02.2: Before the run, explain that the four questions invoke the agent and evaluators use the judge model; wait for confirmation. Stop for portal review and wait while the learner compares a result with its trace.
- 02.2 rubric: Stop for rubric/code review and predictions, confirm deployment and each new run, then wait while the learner compares row-level reasons and traces.

## Verify
- 02.1: `azd ai connection list --kind app-insights` shows only `workshop-monitoring`; the agent role assignment succeeded; learner confirms a trace with `execute_tool` spans, the saved script annotation, and monitoring charts.
- 02.2: Four rows have usable judgments for both built-ins; resolve errors/missing scores before interpreting quality. Low scores are discussion points.
- Comparison: Four rows include Intent Resolution and the rubric before and after the agent update. The deployment lesson is unchanged; learner explains a judgment using the response and trace.

## Teach-back
1. What does a successful span tell you, and what doesn't it tell you?
2. What can agent runs, token usage, and hosting resources tell you?
3. Which query surprised you, and what does its trace show?
4. What must stay the same to compare a future run with this baseline?
5. Why can asking for confirmation be correct even when a judge calls the task incomplete?
6. Did the agent change, or the judging criteria? How would you isolate an evaluator change?

## Cost
- Application Insights, Log Analytics, and hosted-agent deployment incur usage. Each evaluation run invokes the agent for four questions plus judge-model calls.

## Cleanup
- Ask before deleting anything. Keep project-wide Application Insights and evaluation assets unless the learner asks to remove them.

## Known issues
| Symptom | Fix |
|---|---|
| Dataset or eval already exists | Reuse the matching asset; don't recreate or overwrite it. |
| Authorization errors or missing scores | Check Foundry User on the Foundry resource and inspect row errors before rerunning. |
| Trace not visible | Wait, check time range, and confirm Log Analytics Reader. |
| Trace has agent and model spans but no `execute_tool` | Assign the agent identity Monitoring Metrics Publisher (README step 1), then send a new message. |
| Human-review script cannot find a span | Check the Trace ID and wait for trace ingestion. |
| Human-review script gets an authorization error | Confirm [local credential selection](../01-hosted-agent/01-create-langgraph-agent/README.md#use-your-azure-cli-sign-in-for-a-local-run) first, then verify Monitoring Metrics Publisher on Application Insights for the selected identity. |
| Human-review dependencies fail on Intel macOS | Use a Linux or Windows environment; see [macOS on Intel](../../getting-started/01-prerequisites/README.md#macos-on-intel). |
| Evaluator is registered but `init` rejects it | Match its name exactly in the top-level local catalog; remote registration alone isn't sufficient. |
| Judge says lookup evidence is missing | Inspect the trace; don't assume that the tool wasn't called. Check claims against the rubric's reference records. |
| Rubric needs revision | Keep current results. Publish a new version only after the agent comparison, and test it on saved responses. |

## Don't
- Never print connection strings or run an evaluation against an agent that can change real orders or issue refunds.
- Don't chase scores by loosening the rubric or changing the judge while comparing agents. Use saved responses to isolate judging changes; never claim a rubric change improved the agent.
