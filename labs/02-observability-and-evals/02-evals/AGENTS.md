# Evaluations: instructions for coding agents

Read root `AGENTS.md`, the parent `AGENTS.md`, and this folder's README.

## Goal
- Establish a baseline, review judging evidence, and compare an improved assistant with fixed criteria.

## Prerequisites and state
- The existing shopping assistant is deployed; reuse its root azd environment.
- Keep the deployment lesson's source unchanged. The improved source is `shopping-assistant/` here.
- `LAB_ID` is unique; azd is signed in; evaluation requires Foundry User.
- Check preview CLI syntax with `--help`; ask before installing or upgrading tooling.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | `azd env get-value LAB_ID` |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | `azd env get-value AZURE_AI_MODEL_DEPLOYMENT_NAME` |
| Agent name | No | `shopping-assistant-<LAB_ID>` from the existing deployment |
| Dataset name/version | No | `refund-queries-<LAB_ID>`, version `1.0` |
| Baseline evaluation | No | `lab02-refund-baseline-<LAB_ID>` |
| Rubric / comparison evaluation | No | `return-workflow-<LAB_ID>` / `return-workflow-quality-<LAB_ID>` |
| Connection strings, keys, tokens | Yes | Never print or request them |

## Steps
1. Follow README steps 1-5 against the existing deployed agent with Intent Resolution and Task Adherence.
2. Review the rubric and reference order records. Predict confirmation, blocked-return, incorrect-fact, and invented-refund judgments.
3. Register the reviewed rubric once. If an earlier definition exists, review it before publishing a new version; record the version.
4. Run the README command that appends the name-only top-level `evaluators:` entry to `evals/azure.eval.yaml`; don't hand-edit it. A remote evaluator isn't automatically declared locally.
5. Configure the separate comparison with exactly Intent Resolution and the rubric, then run evaluation `create`.
6. Ask before the `agent-original` run. Keep earlier evaluations and record evaluation/run IDs and active agent version.
7. Review responses and traces. Missing tool evidence in the judge input isn't proof of missing tool use.
8. Explain the supplied agent changes and preview-only tool result. Run the README's "Point azd at this folder" command to change only the existing hosted service's `project:` path in root `azure.yaml` to this folder's `shopping-assistant`; confirm the printed `project:` line.
9. Ask before deploying only that service. Keep its name, model, checkpointing, protocol, and environment; confirm the new version is active.
10. Ask before `agent-improved`. Keep the same evaluation, dataset version, judge, rubric version, weights, and threshold. No new evaluation `create` is needed for an agent-only change; don't publish a rubric version between runs.
11. Compare row-level answers, reasons, and traces. Don't change the rubric during the agent comparison.

## Human steps
- Ask for predictions before each key experiment and approval before any paid run or deployment.
- Stop for portal result and trace review; wait for the learner's interpretation.

## Verify
- The original baseline remains available.
- Both comparison runs have four usable rows for exactly Intent Resolution and the same rubric version.
- The same named agent has a new active version from this folder; the deployment lesson is unchanged.
- The learner explains an improvement or regression using the answer and trace, not just the overall score.

## Teach-back
1. Why can a correct confirmation question receive a low generic completion score?
2. What can reference records prove, and what needs a trace?
3. Why isn't a reason needed to explain an outside-window result?
4. What must stay fixed when comparing agent versions?
5. What can the return tool prepare, and what can't it do?

## Cost
- Each run makes four agent calls plus judge-model calls. Deployment/build and hosting incur usage.

## Cleanup
- Ask before deleting named assets. Keep the project, agent, models, dataset, and historical evaluations.

## Known issues
| Symptom | Fix |
|---|---|
| Registered rubric rejected by `init` | Check the exact name in the local top-level evaluator catalog. |
| Existing three-evaluator workflow | Keep it; use the separate `return-workflow-quality-<LAB_ID>` comparison. |
| Incorrect rubric judgment | Check evidence first; a rubric revision is a separate, versioned experiment. |

## Don't
- Never print secrets, issue refunds, or introduce a money-moving tool.
- Don't promise better scores, treat absent judge evidence as fabrication, or loosen criteria to get a pass.
- Don't deploy automatically, provision another project, change earlier lesson code, or revise the rubric mid-comparison.
