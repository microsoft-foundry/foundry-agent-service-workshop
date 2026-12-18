# Lab 08 (Clean up): instructions for coding agents

Read the root `AGENTS.md` first, then this folder's `README.md`. Use the
`cleanup-lab` skill. Run commands from the repository root.

## Goal

Remove the learner's workshop agent, every version, its identity's access, and
its memories without touching anything other learners use. Show why the order
matters. This lab is optional: confirm the learner wants to clean up before
starting.

## Prerequisites and state

- The learner has finished the labs they plan to do and has a deployed
  `shopping-assistant-<LAB_ID>` in the root azd environment.
- Ask whether the learner uses their own setup environment or a shared project.
  Only someone with their own environment does README step 5.
- Skip the inventory app-role commands unless the agent was granted
  `Inventory.Read` in Lab 03.2. Skip memory deletion if the learner didn't use
  Lab 04; confirm no other assistant needs the same user scope before deleting it.

## Settings

| Setting | Secret | Source |
|---|---|---|
| `LAB_ID` | No | `azd env get-value LAB_ID` |
| `INVENTORY_MCP_SP_ID` | No | `azd env get-value INVENTORY_MCP_SP_ID --cwd setup-foundry` |
| `FOUNDRY_PROJECT_ENDPOINT`, `MEMORY_STORE_NAME` | No | Root azd env; read by `delete_memories.py` |
| Agent identity principal ID | No | `azd ai agent show <name> --output json` |

## Steps

1. Run README step 1. Ask the learner to predict the roles first, then read the
   table together.
2. Explain what step 2 removes, ask for confirmation, then run it. Remove the
   identity's grants before deleting the agent.
3. If applicable, ask the learner to predict the result of step 3. Have them stop
   messaging the agent and run `delete_memories.py` themselves in a terminal.
   Never type `DELETE MY MEMORIES` for them. It deletes only the Azure CLI
   user's scope; never delete the store or other scopes.
4. Ask the learner to predict what callers see, then have them run
   `azd ai agent delete` themselves so they see its prompt. Don't add `--force`
   unless the learner confirms nobody is using the agent.
5. Only for the learner's own environment, point to Setting up Foundry's cleanup
   and have the learner run it in an interactive terminal.

## Human steps

- Confirm the path (own environment or shared project) before any deletion.
- The learner confirms each delete and runs `azd ai agent delete` and setup
  cleanup themselves.

## Verify

- `az role assignment list --assignee-object-id <id> --all --query "[?principalId=='<id>']"`
  returns no rows. If the inventory app role was granted, the README's Graph
  check in step 2 prints `0`.
- `azd ai agent show <name>` reports that the agent wasn't found.

## Teach-back

1. Why remove the identity's roles before deleting the agent?
2. Why can a shared-project learner delete their agent but not the memory store?
3. What does cleanup leave behind, and where does it live?

## Cost

Cleanup stops hosted compute charges for the agent. Setup's resources keep
billing until step 5, or until the person who ran setup cleans up.

## Cleanup

This lab is the cleanup. Never delete a shared project, model deployment,
Toolbox, or memory store that others use.

## Known issues

| Symptom | Fix |
|---|---|
| Delete fails because of active sessions | Wait and retry; use `--force` only after confirming nobody is using the agent. |
| Role or app role delete is denied | Ask the person who granted it, usually an administrator, to remove it. |
| Step 2 says `agent_id` is empty | The shell lost step 1's variables. Read the agent identity again in the same command as the delete. |
| Memory-deletion dependencies fail on Intel macOS | Use a Linux or Windows environment; see [macOS on Intel](../../getting-started/01-prerequisites/README.md#macos-on-intel). |

## Don't

- Don't run `azd down`, `azd -C setup-foundry down`, or `--purge` against a
  shared project.
- Don't print `.env`, keys, tokens, or connection strings.
- Don't reuse `agent_id` from an earlier shell. Read it in the same command as
  step 2's delete, and stop if it's empty.
- Don't delete another learner's agent, scopes, or roles.
