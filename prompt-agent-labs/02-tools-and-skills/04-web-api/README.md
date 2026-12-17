# Lab 02.4 - Call the outdoor inventory API

**Prerequisite:** [Lab 02.3 - MCP](../03-mcp/).

**About 20 minutes** · **Deploys a new agent version**

The inventory MCP server knows about Street Archive products. Hiking boots
are in a separate catalog exposed as a web API. Give the agent the API's
OpenAPI schema so it can search that catalog without writing a wrapper or
handling an API key.

## 1. Prepare the OpenAPI schema

Open the [workshop schema](../../../setup-foundry/inventory-api/openapi.json).
`findProducts` searches the catalog and `getProduct` retrieves one SKU. The
schema describes an `X-API-Key` header, but the key itself lives in the
`inventory-api` project connection created by setup.

From the repository root, generate a copy of the schema in your home directory.
The command sets `servers` to your deployed API URL and drops the operation
that returns the schema itself. It doesn't read the API key.

=== "macOS / Linux (bash)"

    ```bash
    if api_url=$(azd env get-value INVENTORY_API_URL --cwd setup-foundry) && test -n "$api_url"; then
      uv run --no-project python - "$api_url" "$HOME/prompt-inventory-openapi.json" <<'PY'
    import json, sys
    from pathlib import Path
    spec = json.loads(Path("setup-foundry/inventory-api/openapi.json").read_text(encoding="utf-8"))
    spec["servers"] = [{"url": sys.argv[1].rstrip("/")}]
    del spec["paths"]["/openapi.json"]
    Path(sys.argv[2]).write_text(json.dumps(spec, ensure_ascii=True) + "\n", encoding="utf-8")
    PY
    else
      printf '%s\n' 'INVENTORY_API_URL is missing.' >&2
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $apiUrl = azd env get-value INVENTORY_API_URL --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $apiUrl) { throw 'INVENTORY_API_URL is missing.' }
    $specPath = Join-Path $HOME 'prompt-inventory-openapi.json'
    @'
    import json, sys
    from pathlib import Path
    spec = json.loads(Path("setup-foundry/inventory-api/openapi.json").read_text(encoding="utf-8"))
    spec["servers"] = [{"url": sys.argv[1].rstrip("/")}]
    del spec["paths"]["/openapi.json"]
    Path(sys.argv[2]).write_text(json.dumps(spec, ensure_ascii=True) + "\n", encoding="utf-8")
    '@ | uv run --no-project python - $apiUrl $specPath
    if ($LASTEXITCODE -ne 0) { throw 'Could not generate the inventory API schema.' }
    ```

**Check:** `prompt-inventory-openapi.json` contains the deployed server URL
and only `/products` and `/products/{sku}` under `paths`. If the setting is
missing, stop and check shared setup.

## 2. Add the API in the portal

1. In Foundry, open your agent under **Build** > **Agents**.
2. Under **Tools**, select **Add** > **Add tools**. On the **Custom** tab,
   select **OpenAPI**.
3. Use `inventory_api` as the name and `Read-only outdoor product and stock
   lookups` as the description. Paste the generated schema into the OpenAPI
   schema field. Choose the existing `inventory-api` connection for API-key
   authentication. If the editor doesn't let you select that connection,
   stop and ask the organizer, or use the azd alternative if you meet its
   prerequisite. Don't paste a key.
4. Add the tool, then select **Save and start new chat**.

**Check:** The saved agent lists the new OpenAPI tool.

## 2. Alternative: Add the API with azd

Use this alternative only if your generated `azure.yaml` already matches
the saved agent, including the knowledge base attached in Part 2. Otherwise,
use the portal to keep the knowledge base attached.

In the generated `azure.yaml`, append this item to the agent's `tools` list.
Replace `{}` after `spec:` with the entire one-line JSON document from step 1.
JSON objects can be used inline in YAML. Leave the existing tools in place.

```yaml
  - type: openapi
    openapi:
      name: inventory_api
      description: Read-only outdoor product and stock lookups.
      spec: {}
      auth:
        type: project_connection
        security_scheme:
          project_connection_id: <project-resource-id>/connections/inventory-api
```

Replace `<project-resource-id>` with the same `AZURE_AI_PROJECT_ID` you used
in Lab 01. It starts with `/subscriptions/`. The resource ID tells Foundry
which connection to use; it isn't a credential.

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

**Check:** The deployed definition contains the OpenAPI entry, both catalog
operations, and a connection reference, not a key.

## 3. Search the outdoor catalog

**Before you ask:** Which catalog holds the boots? Where should the `$130`
limit show up in the trace?

Start a new chat for each question in the playground. If you deployed this
part with `azd`, you can also run these from your generated directory:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke --new-conversation --no-prompt \
      "Do you have waterproof hiking boots under 130 US dollars?"
    azd ai agent invoke --new-conversation --no-prompt \
      "Check the outdoor catalog for SKU NOT-A-SKU."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke --new-conversation --no-prompt `
      "Do you have waterproof hiking boots under 130 US dollars?"
    azd ai agent invoke --new-conversation --no-prompt `
      "Check the outdoor catalog for SKU NOT-A-SKU."
    ```

Open **Traces**. Compare the search arguments and the returned products with
the first reply. Unlike the MCP catalog, this API reports prices in dollars.
For the second question, look for a failed lookup, not a stock count of zero.

**Check:** The search uses `findProducts`, and the reply matches its results
under the requested price. `getProduct` can't find `NOT-A-SKU`, and the agent
doesn't invent a product.

## What you learned

OpenAPI tells the agent which operations exist and which arguments to send.
The connection authenticates those requests independently of the model.

## References

- [Connect agents to OpenAPI tools](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/openapi)
- [Workshop inventory API schema](../../../setup-foundry/inventory-api/openapi.json)

[Next: Lab 02.5 - Toolbox](../05-toolbox/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Use the run-lab skill to guide me through `prompt-agent-labs/02-tools-and-skills/04-web-api`.
> Pause for portal actions and ask what I expect the trace to show for each question.

</details>
