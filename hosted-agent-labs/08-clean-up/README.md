# Lab 08 - Clean up

**Prerequisite:** Finish every lab you plan to do. This lab deletes the
shopping assistant that the other labs build on.

**About 20 minutes** · **Optional** · **Deletes your agent and its access** · **Can stop ongoing charges**

This lab is optional. Skip it if you want to keep building on the assistant, or
come back when you're done with it.

The shopping assistant is still running in Foundry. Every version you deployed
since Lab 01 is still there, and anyone with access to the project can still
call it. Its Microsoft Entra identity still holds any roles you gave it. If
you completed Lab 04, the memories it saved are still stored.

Leaving those behind costs money, and every unused version and role is one
more thing an attacker could use. In this lab, we'll remove what you created,
in an order that doesn't leave orphaned access behind, and then check that
nothing is still callable.

## Before you start

- Finish the labs you plan to do with this agent. Keep the root azd
  environment and `LAB_ID` used to deploy it.
- Sign in with `az login` and `azd auth login`. You need permission to
  inspect and remove the agent and its role assignments; if a removal is
  denied, ask the person who granted the access.
- Decide whether your setup environment belongs only to you or is shared.
  Remove shared resources only when their owner confirms nobody else needs them.
- Follow the memory step only if you used Lab 04. Check whether another
  assistant uses your memories in the same store before deleting your scope.

## Choose your path

Your path depends on who owns the Foundry project.

- **Your own setup environment.** You ran setup with your own environment name
  and nobody else uses it. Do steps 1 and 4 to see the cleanup happen, then
  delete everything with step 5. Steps 2 and 3 are optional: step 5 deletes
  those resources anyway.
- **A shared project.** An instructor or teammate ran setup and other
  learners use the same project. Do steps 1 to 4. Skip step 5; the person who
  ran setup cleans it up when everyone is done.

Skip the inventory app-role commands in step 2 if you didn't grant the agent
`Inventory.Read` in Lab 03.2, and skip step 3 if you didn't use Lab 04.

Never delete the shared project, its model deployments, the Toolbox, or the
memory store while other learners still use them.

## 1. See what you're about to delete

From the repository root, read your agent's details and list the roles its
identity holds:

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent show "$agent_name"
    agent_id=$(azd ai agent show "$agent_name" --output json \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["principal_id"])')
    az role assignment list --assignee-object-id "$agent_id" --all \
      --query "[?principalId=='$agent_id'].{role:roleDefinitionName, scope:scope}" --output table
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent show $agentName
    $agentId = (azd ai agent show $agentName --output json | Out-String | ConvertFrom-Json).instance_identity.principal_id
    az role assignment list --assignee-object-id $agentId --all `
      --query "[?principalId=='$agentId'].{role:roleDefinitionName, scope:scope}" --output table
    ```

**Before you look:** Which roles do you expect the agent's identity to hold,
and which lab gave it each one?

**Check:** The agent's status shows, and the table lists the roles you gave
it. You'd usually see **Monitoring Metrics Publisher** from Lab 02.1,
**Search Index Data Reader** from Lab 03.1, and **Foundry User** on the
project from Lab 04. Keep this terminal open; the next
steps reuse `agent_name` and `agent_id`.

The identity belongs to this agent. Remove its grants before you delete the
agent. After the agent is gone, you can't easily look up its identity, and its
grants stay behind as unknown assignments.

## 2. Remove the agent identity's access

Delete the Azure role assignments you just listed. The commands stop if the
agent's ID is empty, for example because you opened a new terminal. With an
empty ID, `az role assignment list` drops its filter and returns every
assignment in the subscription. The `--query` filter is a second guard. It
keeps only assignments that belong to the agent.

=== "macOS / Linux (bash)"

    ```bash
    if [ -z "$agent_id" ]; then
      echo "agent_id is empty. Run step 1 again in this terminal."
    else
      az role assignment list --assignee-object-id "$agent_id" --all \
        --query "[?principalId=='$agent_id'].id" --output tsv |
        while read -r id; do az role assignment delete --ids "$id"; done
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    if (-not $agentId) {
      Write-Host "agentId is empty. Run step 1 again in this terminal."
    } else {
      $ids = az role assignment list --assignee-object-id $agentId --all `
        --query "[?principalId=='$agentId'].id" --output tsv
      if ($ids) { az role assignment delete --ids $ids }
    }
    ```

If you granted the agent `Inventory.Read` in Lab 03.2, remove that role too.
It isn't an Azure role: it's an app role assignment in Microsoft Entra ID, so
remove it with Microsoft Graph. Setup made you an owner of the inventory app
registration, which lets you remove it:

=== "macOS / Linux (bash)"

    ```bash
    inventory_sp=$(azd env get-value INVENTORY_MCP_SP_ID --cwd setup-foundry)
    assignment=$(az rest --method get \
      --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventory_sp/appRoleAssignedTo" \
      --query "value[?principalId=='$agent_id'].id | [0]" --output tsv)
    if [ -n "$assignment" ]; then
      az rest --method delete \
        --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventory_sp/appRoleAssignedTo/$assignment"
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $inventorySp = azd env get-value INVENTORY_MCP_SP_ID --cwd setup-foundry
    $assignment = az rest --method get `
      --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventorySp/appRoleAssignedTo" `
      --query "value[?principalId=='$agentId'].id | [0]" --output tsv
    if ($assignment) {
      az rest --method delete `
        --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventorySp/appRoleAssignedTo/$assignment"
    }
    ```

**Check:** Run the `az role assignment list` command from step 1 again. The
table is empty. If you removed the inventory app role, check that it is gone.
This prints `0`:

=== "macOS / Linux (bash)"

    ```bash
    az rest --method get \
      --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventory_sp/appRoleAssignedTo" \
      --query "length(value[?principalId=='$agent_id'])"
    ```

=== "Windows (PowerShell)"

    ```powershell
    az rest --method get `
      --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventorySp/appRoleAssignedTo" `
      --query "length(value[?principalId=='$agentId'])"
    ```

If a delete fails with an authorization error, you don't have permission to
remove the role. Ask the person who granted it, usually an administrator with
**Owner** or **Role Based Access Control Administrator**, to remove it.

## 3. Delete your memories

Skip this step if you didn't use Lab 04. If you did, the shopping assistant
saved memories about you in the shared memory store. They're kept in a
**scope** named after your Microsoft Entra user ID. Deleting that scope removes
your memories from the store, including any used by another assistant in the
same project. The store, other learners' memories, and your conversations stay.

On an Intel Mac, use a Linux or Windows environment for this script; see
[macOS on Intel](../../getting-started/01-prerequisites/#macos-on-intel).

If installation fails, see
[Package installation troubleshooting](../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/08-clean-up/requirements.txt
    uv run python hosted-agent-labs/08-clean-up/delete_memories.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/08-clean-up/requirements.txt
    uv run python hosted-agent-labs/08-clean-up/delete_memories.py
    ```

The script reads your user ID from the Azure CLI and asks you to type
`DELETE MY MEMORIES`. Anything else cancels without deleting.

**Check:** The script confirms that your memories were deleted, or says no
memories were found for your account.

Delete the memory store itself only if you created it and nobody else uses it.

## 4. Delete the agent and all its versions

**Before you run it:** After this command, what happens to a website or a
teammate that still calls `shopping-assistant-<LAB_ID>`?

Delete the agent. This removes every version you deployed since Lab 01:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent delete "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent delete $agentName
    ```

Read the prompt and confirm. If deletion fails because the agent has active
sessions, wait a few minutes and try again. Add `--force` only if you're sure
nobody is still talking to the agent, because it ends their sessions.

Now check that the agent can't be called:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent show "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent show $agentName
    ```

**Check:** The command reports that the agent wasn't found. Callers now get an
error instead of an answer.

## 5. Delete the setup resources (your own environment only)

If you ran setup with your own environment, follow
[Cost and cleanup in Setting up Foundry](../../getting-started/03-setting-up-foundry/#cost-and-cleanup).
It deletes the inventory server's app registration first, then everything the
setup environment created, including the Search service, the inventory apps,
Application Insights, and the Foundry project.

Run it yourself in a terminal so that you see its confirmation prompt. Never
run it against a shared project.

## What cleanup leaves behind

- **Telemetry.** Traces and logs already sent to Application Insights stay
  until its retention period ends, or until step 5 deletes the resource.
- **Evaluation runs and datasets** from Lab 02 stay in the project. In a shared
  project, delete yours from the Foundry portal if you don't need the history.
- **Roles given to you.** Setup or an administrator gave your own account
  roles such as Foundry User and Foundry Project Manager. Step 5 removes the
  ones on resources it deletes. In a shared project, ask the administrator to
  remove them.
- **Local files.** Your `.env` files, virtual environments, and azd environment
  folders stay on your computer. They hold no keys, but you can delete them.

## What you learned

Cleanup has an order. You removed any agent identity access while you could
still look it up, then deleted the agent and every version, and checked that
nobody could call it. You also saw how your memory scope differs from the shared
store. The resources setup created are deleted separately, and only by the
person who owns them.

## References

- [Hosted agent permissions reference](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-permissions)
- [Remove Azure role assignments](https://learn.microsoft.com/azure/role-based-access-control/role-assignments-remove)
- [Delete an app role assignment granted to a service principal](https://learn.microsoft.com/graph/api/serviceprincipal-delete-approleassignedto)

[Back to the workshop overview](../../)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the cleanup-lab skill to guide me through Lab 08. Ask whether I use my
own setup environment or a shared project. Before each step, tell me what it
deletes and wait for my confirmation. Let me run the deletes myself, and
never delete shared resources.
```

</details>
