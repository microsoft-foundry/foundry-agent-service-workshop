# Lab 02.3 - Check stock with MCP

**Prerequisite:** [Lab 02.2 - Foundry IQ](../02-foundry-iq/).

**About 15 minutes** · **Deploys a new agent version**

Foundry IQ can tell the Shopping Assistant when a return window closes. It
can't tell the assistant whether a different size is in stock. Add the
workshop's inventory MCP server so the assistant can check a specific variant
at each location.

## 1. Explore the inventory server

The server exposes `search_products`, `get_product`, `get_stock`, and
`list_locations`. The first two let you get from a product name to a variant
SKU. `get_stock` uses that SKU, not the product name. All four tools are
read-only.

From the repository root, read the base URL saved by setup and check that
the server responds. If the setting is missing, stop and check shared setup.

=== "macOS / Linux (bash)"

    ```bash
    inventory_url=$(azd env get-value INVENTORY_MCP_URL --cwd setup-foundry) &&
      test -n "$inventory_url" &&
      curl --fail --silent --show-error "${inventory_url%/}/health"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $inventoryUrl = azd env get-value INVENTORY_MCP_URL --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $inventoryUrl) { throw 'INVENTORY_MCP_URL is missing.' }
    Invoke-RestMethod "$($inventoryUrl.TrimEnd('/'))/health"
    ```

**Check:** The health response says `ok`. This doesn't verify authenticated
MCP access; you'll check that by running the agent.

## 2. Connect MCP in the portal

1. In Foundry, open your agent under **Build** > **Agents**.
2. Under **Tools**, select **Add** > **Add tools**. On the **Custom** tab,
   select **Model Context Protocol (MCP)**.
3. Use `inventory` as the name and append `/mcp` to the base URL from step 1.
   Select the existing project connection `inventory-mcp` for authentication.
   Use **Never** for per-call approval in this read-only exercise.
4. Add the tool, then select **Save and start new chat**. Keep Web Search and
   Foundry IQ.

**Check:** The saved agent lists the new `inventory` tool.

## 2. Alternative: Connect MCP with azd

Use this alternative only if your generated `azure.yaml` already matches
the saved agent, including the knowledge base attached in Part 2. Otherwise,
use the portal to keep the knowledge base attached.

From your generated agent directory, add this item to the existing `tools`
list in `azure.yaml`. Replace the URL with the base URL from step 1 followed
by `/mcp`.

```yaml
  - type: mcp
    server_label: inventory
    server_url: https://<inventory-host>/mcp
    project_connection_id: inventory-mcp
    require_approval: never
```

The setup registered the project's managed identity with the inventory server.
The MCP tool uses that identity through the connection, so you don't pass a
token or assign a role to the agent.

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

**Check:** The deployed definition has the `inventory` MCP entry and still
lists the earlier tools.

## 3. Ask about one variant

**Before you ask:** Which call can identify the Ink tee, and which one can
tell you how many size-M units are available?

Start a new chat in the playground. If you deployed this part with `azd`,
you can also invoke the agent from the generated directory:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke --new-conversation --no-prompt \
      "Do you have the Archive Cotton Crew Tee in Ink, size M? Tell me which locations have it and how much it costs."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke --new-conversation --no-prompt `
      "Do you have the Archive Cotton Crew Tee in Ink, size M? Tell me which locations have it and how much it costs."
    ```

Open **Traces** and find `get_stock`. Compare its inputs and returned counts
with the reply. The catalog reports prices in cents (`3800` means `$38.00`).
If the call is forbidden, confirm the tool uses the setup connection and ask
the workshop organizer to check the project's `Inventory.Read` access.

**Check:** `get_stock` uses `SA-0001-INK-M`, and the reply matches the
returned stock and shows the price in dollars. Try asking for a reservation
in a fresh chat. The agent can check stock, but it can't reserve anything.

## What you learned

One product can have many variants. The trace shows which variant the agent
selected and where its stock numbers came from.

## References

- [Connect agents to MCP tools](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol)
- [Inventory MCP server](../../../setup-foundry/inventory-mcp/inventory_mcp/server.py)

[Next: Lab 02.4 - Web API](../04-web-api/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Use the run-lab skill to guide me through `prompt-agent-labs/02-tools-and-skills/03-mcp`.
> Pause for portal actions and ask which calls I expect before the stock check.

</details>
