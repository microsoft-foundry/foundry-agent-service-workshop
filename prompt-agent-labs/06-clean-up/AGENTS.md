# Lab 06 - Clean up: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`. Use the cleanup-lab skill.

## Goal
- Remove learner-owned prompt-track resources without affecting shared setup.

## Prerequisites and state
- The learner is done with their prompt agent. Determine which Lab 02 steps they completed.

## Settings
| Name | Secret? | Source |
|---|---|---|
| Project, agent, and Toolbox connection names | No | The learner's lab choices and Foundry portal |
| `LAB_ID` | No | Learner's unique workshop identifier |

## Steps
1. Inventory the exact resources named in the README and confirm ownership.
2. Explain what each deletion affects. Wait for consent before each one.
3. Guide the learner through agent deletion first, then the learner-owned Toolbox connection, if they created one.

## Human steps
- All deletions and list checks happen in the portal. Wait for the learner after each action.

## Verify
- The learner confirms that their resources are absent and that the shared Toolbox and connections remain.

## Teach-back
1. Why delete the agent before the connection it references?
2. Which shared resources are still running?

## Cost
- About 10 minutes. No new deployment or model call.

## Cleanup
- The README is the cleanup procedure. Leave the Lab 03 dataset and evaluation results in place. Treat setup teardown as a separate task.

## Known issues
- If ownership is uncertain or another learner uses a resource, leave it in place.

## Don't
- Don't delete the project, model, shared Toolbox, setup connections, or another learner's resources. Don't run `azd down`.
