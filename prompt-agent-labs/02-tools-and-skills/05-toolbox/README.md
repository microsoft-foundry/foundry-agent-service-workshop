# Lab 02.5 - Connect the platform team's Toolbox

**Prerequisite:** [Lab 02.4 - Web API](../04-web-api/).

**About 20 minutes** · **Creates a project connection and deploys a new agent version**

Your agent has three direct integrations for policy and stock. Replace those
entries with one connection to the `shopping-assistant-toolbox` that setup
published. Keep the instructions and Web Search on the agent so you
can compare what changed with what stayed the same.

## 1. Find the Toolbox version

From the repository root, read the project endpoint from setup and inspect
the Toolbox. Check that the project matches the one from Lab 01.

=== "macOS / Linux (bash)"

    ```bash
    endpoint=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry) &&
      test -n "$endpoint" &&
      azd ai toolbox show shopping-assistant-toolbox --project-endpoint "$endpoint" --output json
    ```

=== "Windows (PowerShell)"

    ```powershell
    $endpoint = azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $endpoint) { throw 'FOUNDRY_PROJECT_ENDPOINT is missing.' }
    azd ai toolbox show shopping-assistant-toolbox --project-endpoint $endpoint --output json
    ```

Record `default_version`. Use it in place of `1` below and copy the returned
MCP endpoint for that specific version:

=== "macOS / Linux (bash)"

    ```bash
    version=1
    azd ai toolbox show shopping-assistant-toolbox \
      --version "$version" --project-endpoint "$endpoint" --output json
    ```

=== "Windows (PowerShell)"

    ```powershell
    $version = '1'
    azd ai toolbox show shopping-assistant-toolbox `
      --version $version --project-endpoint $endpoint --output json
    ```

**Check:** The Toolbox version exposes policy retrieval, inventory MCP, and
the outdoor API. The MCP URL ends with `/versions/<version>/mcp?api-version=v1`.
Stop if the Toolbox or project isn't found; don't create another one.

## 2. Create your connection

Use your unique workshop `LAB_ID` in the connection name. Replace `demo`
and paste the exact versioned MCP URL from step 1 where indicated. This
connection uses your Entra sign-in. You need **Foundry Project Manager** to
create it and **Foundry User** (or equivalent access) to call the Toolbox.
Ask the organizer if you can't create the connection. It doesn't store an
API key. If you already have this connection,
reuse it only if its target, authentication, and version metadata match.
Don't overwrite a connection.

=== "macOS / Linux (bash)"

    ```bash
    connection=shopping-toolbox-demo
    toolbox_url='<versioned MCP URL from step 1>'
    azd ai connection create "$connection" --kind remote-tool \
      --target "$toolbox_url" --auth-type user-entra-token --audience https://ai.azure.com \
      --metadata type=toolbox_MCP --metadata toolboxName=shopping-assistant-toolbox \
      --metadata "toolboxVersion=$version" --project-endpoint "$endpoint"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $connection = 'shopping-toolbox-demo'
    $toolboxUrl = '<versioned MCP URL from step 1>'
    azd ai connection create $connection --kind remote-tool `
      --target $toolboxUrl --auth-type user-entra-token --audience https://ai.azure.com `
      --metadata type=toolbox_MCP --metadata toolboxName=shopping-assistant-toolbox `
      --metadata "toolboxVersion=$version" --project-endpoint $endpoint
    ```

**Check:** The connection points to the exact versioned endpoint and uses
user Entra authentication.

## 3. Replace the direct integrations in the portal

1. In Foundry, open your agent under **Build** > **Agents** and add a custom
   **Model Context Protocol (MCP)** tool.
2. Name it `shopping-assistant-toolbox`. Use the versioned URL from step 1
   and select your existing connection from step 2. Keep approval set to
   **Always**. If the editor doesn't offer your connection, stop rather than
   switching to unauthenticated access.
3. Remove `refund-policies` from the agent's **Knowledge** section. Remove
   `inventory` and `inventory_api` from **Tools**. Don't delete the knowledge
   base or any project connections. Keep Web Search and save the new version.

**Check:** The agent lists the Toolbox and Web Search under **Tools**, and
`refund-policies` is no longer attached under **Knowledge**.

## 3. Alternative: Replace the direct integrations with azd

Use this alternative only if your generated `azure.yaml` already matches
the saved agent, including the knowledge base attached in Part 2.

In the generated `azure.yaml`, remove the knowledge base integration and the
`inventory` and `inventory_api` tools. Keep `web_search` and add the item
below to `tools`. Use the exact URL and the connection name from steps 1 and 2.

```yaml
  - type: mcp
    server_label: shopping-assistant-toolbox
    server_url: "<versioned MCP URL from step 1>"
    project_connection_id: shopping-toolbox-demo
    require_approval: always
```

=== "macOS / Linux (bash)"

    ```bash
    azd deploy --no-prompt
    azd ai agent show --output json
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy --no-prompt
    azd ai agent show --output json
    ```

**Check:** The active definition points at the Toolbox through your connection
and no longer has the direct integrations.

## 4. Compare the traces

**Before you ask:** The data sources are the same, but the agent reaches them
differently. What change should you see in the tool names?

Use the Foundry playground for both paths so you can approve each Toolbox
call. Start a fresh chat for each question:

| Question | What to look for |
| --- | --- |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | `refund_policies___knowledge_base_retrieve`; January 31, 2027, with policy evidence. |
| Do you have the Archive Cotton Crew Tee in Ink, size M? Which locations have it? | `inventory___get_stock`; stock by location. |
| Do you have waterproof hiking boots under 130 US dollars? | `inventory_api___findProducts`; matching outdoor products. |

Open **Traces** and compare these calls with the direct calls in the previous
lessons. If a call is forbidden, check the exact connection target and ask
the organizer to confirm your Foundry User access. Don't change project roles.

**Check:** The traces show the Toolbox calls with source-prefixed operation
names. None of the answers approves a return, issues a refund, or reserves stock.

## What you learned

The platform team manages the integrations in one place. The agent pins a
Toolbox version instead of configuring the knowledge base and inventory tools
separately. It still decides which tool to request and what to do with the result.

## References

- [Foundry Toolbox](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/toolbox)
- [Workshop setup and shared resources](../../../getting-started/03-setting-up-foundry/)

[Next: Lab 03 - Evaluations](../../03-evaluations/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Use the run-lab skill to guide me through `prompt-agent-labs/02-tools-and-skills/05-toolbox`.
> Pause before creating my connection and ask what I expect to change in the traces.

</details>
