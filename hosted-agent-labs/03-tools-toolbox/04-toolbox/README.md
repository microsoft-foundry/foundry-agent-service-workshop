# Lab 03.4 - Toolbox

**Parent:** [Lab 03 - Tools and integrations](../).

**Prerequisite:** [Web API](../03-web-api/) and the deployed shopping assistant.

**About 25 minutes** · **Creates a Toolbox** · **Deploys a new agent version**

At the end of the last lesson, the outdoor API's paths, parameters, error
handling, and key lived inside the shopping assistant's code. A second
agent that needs the same API would need its own copy of all of that.
Multiply that by every tool and every agent, and each team ends up
managing URLs, keys, and permissions for services it doesn't own.

In many companies, a **platform team** solves this once. In this workshop,
the platform team has already published a **Toolbox** for you: one
endpoint, `shopping-assistant-toolbox`, that serves the return policy
knowledge base, the inventory MCP server, and the outdoor inventory API.
In this lab, you'll connect the shopping assistant to it, then publish a
new Toolbox version that adds **web search**. The assistant will ask the
customer before each search runs.

<!-- Keep this image in sync with website/overrides/diagrams/toolbox.html. -->
![Toolbox flow: A customer asks the hosted shopping assistant a question. The LangGraph graph works with the chat model and chooses tools. The order tools stay local. Before a tool that needs approval runs, such as web search, the agent pauses and asks the customer. Every other tool goes through one MCP client that signs in to the shopping Toolbox with the agent's Microsoft Entra identity. The platform team publishes the Toolbox. It serves its default version and uses project connections to reach each target: the return policy knowledge base and the inventory MCP server with the project identity, the outdoor inventory API with an API key the agent never sees, and web search, which you add in a new Toolbox version.](images/toolbox-flow.svg)

## What a Toolbox gives you

A **Toolbox** is a named, versioned set of tools in your Foundry project.
Agents reach every tool in it through **one MCP endpoint**, so the agent
needs a single client, whatever the tools are underneath.

| Target in the Toolbox | Tool names the agent sees | How the Toolbox reaches it |
| --- | --- | --- |
| Return policy knowledge base (Foundry IQ) | `refund_policies___knowledge_base_retrieve` | Project connection, project identity |
| Inventory MCP server | `inventory___search_products`, `inventory___get_stock`, ... | Project connection, project identity |
| Outdoor inventory API (OpenAPI) | `inventory_api___findProducts`, `inventory_api___getProduct` | Project connection holding the API key |

Four ideas matter in this lesson:

- **Credentials stay in the project.** The agent signs in to the Toolbox
  with its Microsoft Entra identity. The Toolbox then uses project
  connections to reach each target. The agent's code holds no tool URLs
  and no API key.
- **Versions are immutable.** Each change creates a new version, and
  only publishing a version changes the **default version**. Agents can
  track the default version to pick up published updates automatically,
  or pin to a specific version and upgrade on their own schedule.
- **Names carry their source.** The Toolbox prefixes each tool with its
  target's label and `___`, so the model and your traces show where every
  call goes.
- **The Toolbox labels approval; the agent enforces it.** The platform
  team marks each tool's `require_approval` setting. The Toolbox reports
  it, and the agent's code decides whether to pause before the tool runs.

## Before you start

- Complete [Web API](../03-web-api/). Keep the same root azd environment,
  learner-unique `LAB_ID`, and deployed agent.
- Run every command from the **repository root**, using the existing
  Python 3.14 interpreter and uv environment.
- The setup must have published `shopping-assistant-toolbox`. If the setup
  reported **Shopping Toolbox: not ready**, complete
  [Setting up Foundry](../../../getting-started/03-setting-up-foundry/)
  before continuing.

## 1. Connect to the Toolbox

The setup saved the Toolbox name in its own azd environment. Copy it to
the **root azd environment**, which deploys the agent, and to your
terminal, which the helper scripts use. Neither value is a secret.

=== "macOS / Linux (bash)"

    ```bash
    if toolbox=$(azd env get-value SHOPPING_TOOLBOX_NAME --cwd setup-foundry) &&
       endpoint=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT) &&
       lab_id=$(azd env get-value LAB_ID) &&
       test -n "$toolbox" && test -n "$endpoint" && test -n "$lab_id"; then
      azd env set SHOPPING_TOOLBOX_NAME "$toolbox"
      export SHOPPING_TOOLBOX_NAME="$toolbox" FOUNDRY_PROJECT_ENDPOINT="$endpoint"
      agent_name="shopping-assistant-$lab_id"
      app=hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant
      echo "Toolbox: $SHOPPING_TOOLBOX_NAME"
    else
      echo "Could not read SHOPPING_TOOLBOX_NAME, FOUNDRY_PROJECT_ENDPOINT, or LAB_ID."
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $toolbox = azd env get-value SHOPPING_TOOLBOX_NAME --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $toolbox) { throw 'SHOPPING_TOOLBOX_NAME is missing. Rerun the setup.' }
    $endpoint = azd env get-value FOUNDRY_PROJECT_ENDPOINT
    if ($LASTEXITCODE -ne 0 -or -not $endpoint) { throw 'FOUNDRY_PROJECT_ENDPOINT is missing.' }
    $labId = azd env get-value LAB_ID
    if ($LASTEXITCODE -ne 0 -or -not $labId) { throw 'LAB_ID is missing.' }
    azd env set SHOPPING_TOOLBOX_NAME $toolbox
    $env:SHOPPING_TOOLBOX_NAME = $toolbox
    $env:FOUNDRY_PROJECT_ENDPOINT = $endpoint
    $agentName = "shopping-assistant-$labId"
    $app = 'hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant'
    Write-Host "Toolbox: $env:SHOPPING_TOOLBOX_NAME"
    ```

**Check:** You see `Toolbox: shopping-assistant-toolbox`. Compare this step
with step 1 of the last lesson: there's no key to capture.

## 2. Inspect the Toolbox

**Before you run it:** The platform team put three targets in this
Toolbox. How many tools do you expect, and which version will agents use?

=== "macOS / Linux (bash)"

    ```bash
    azd ai toolbox show "$SHOPPING_TOOLBOX_NAME"
    azd ai toolbox versions list "$SHOPPING_TOOLBOX_NAME"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai toolbox show $env:SHOPPING_TOOLBOX_NAME
    azd ai toolbox versions list $env:SHOPPING_TOOLBOX_NAME
    ```

`show` prints the default version, its **Endpoint**, and its three
**tool sources**: two `mcp` tools, each backed by a project connection,
and one `openapi` tool. A tool source can contain many tools; you'll see
them in the next step. `versions list` marks the default version with
`*`.

You share this project, and this Toolbox, with other learners. If someone
has already finished this lab, you'll see more versions, and the default
may already include `web_search`.

**Check:** You can name the default version and the endpoint, and you
didn't see a URL or key for any target.

## 3. Call the tools yourself

Before the agent uses the Toolbox, call it yourself. Install this lesson's
agent dependencies into the existing root virtual environment, then list
the tools:

The local helpers (`explore.py`, `add_web_search.py`, and `approve.py`) use
`DefaultAzureCredential`. On an Azure VM, [select Azure CLI for the local command](../../01-hosted-agent/01-create-langgraph-agent/#use-your-azure-cli-sign-in-for-a-local-run)
to use your learner account instead of the VM's managed identity.

If installation fails, see
[Package installation troubleshooting](../../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py
    ```

The supplied [`explore.py`](explore.py) signs in with **your** Entra
identity, connects to the Toolbox's MCP endpoint, and prints each tool
with its approval label. Each tool name starts with its target's label.
The inventory MCP tools are labeled `never`: the platform team marked them
safe to run without asking. Tools without a label show `not set`.

Look up the brown Summit Waterproof Hiking Boot in size 9, then list the
store locations. This direct tool call uses the product's SKU as its
argument; a customer doesn't need to know it. Both calls go through the
same endpoint:

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory_api___getProduct sku=BOOT-SUMMIT-BRN-09
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory___list_locations
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory_api___getProduct sku=BOOT-SUMMIT-BRN-09
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory___list_locations
    ```

**Before you run it:** In the last lesson, an unknown SKU returned HTTP
404. What will the Toolbox return, and will the error show the API key?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory_api___getProduct sku=NOT-A-SKU
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py inventory_api___getProduct sku=NOT-A-SKU
    ```

The Toolbox reports a tool error that includes the API's 404. Look at the
request it describes: the `X-API-Key` header is `REDACTED`.

**Check:** You found the Summit Waterproof Hiking Boot with the same price
and availability as in the last lesson, without an API key in your
terminal. You saw the inventory MCP tools labeled `never`.

## 4. Review the agent code

The supplied [`shopping-assistant`](shopping-assistant/main.py) folder
continues the last lesson. The order tools, model, Responses host, and
checkpointing remain. The prompt uses the Toolbox tool names. The agent
carries no policy, MCP, or API code: the Toolbox serves those tools.

The agent connects to the Toolbox with one MCP client. It needs only the
project endpoint and the Toolbox name:

```python
def toolbox_client(credential: TokenCredential) -> Client:
    endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip().rstrip("/")
    toolbox = os.environ["SHOPPING_TOOLBOX_NAME"].strip()
    url = f"{endpoint}/toolboxes/{toolbox}/mcp?api-version=v1"
    return Client(url, auth=EntraAuth(credential))
```

`EntraAuth` adds a Microsoft Entra token for `https://ai.azure.com` to
each request. In Foundry, that's the agent's own identity.

When the agent starts, it lists the Toolbox's tools and decides which
ones must pause for the customer:

```python
# Tools that always pause for the customer, whatever the Toolbox says.
ALWAYS_ASK = {"web_search"}
...
ask_first = {t.name for t in toolbox_tools if toolbox_requires_approval(t)} | ALWAYS_ASK
approval = HumanInTheLoopMiddleware(
    interrupt_on={name: {"allowed_decisions": ["approve", "reject"]} for name in ask_first},
    description_prefix="The shopping assistant wants to run this tool",
)
```

`toolbox_requires_approval` reads the label you saw in step 3. If the
platform team marks a tool `always`, the agent pauses on it without a
code change. `ALWAYS_ASK` adds the app's own rule: a web search sends the
customer's words outside the store, so the customer decides each time.
`HumanInTheLoopMiddleware` pauses the graph before those tools run, and
the checkpointer keeps the paused state until the customer answers.

**Before deploying:** The agent still runs `lookup_order` and
`create_return` locally. Why might a team keep some tools in the agent
instead of the Toolbox?

## 5. Point azd at this folder

From the repository root, update the **existing shopping assistant service**
in `azure.yaml`. Change its `project:` path from the Web API folder to this
lesson's folder, and replace the tool settings with the Toolbox name:

=== "macOS / Linux (bash)"

    ```bash
    perl -0pi -e '
      s{^([ ]+)[^\s:#][^:\r\n]*:[ \t]*\r?\n(?:(?!\1\S)[^\r\n]*(?:\r?\n|\z))*}{
        my $service = $&;
        if ($service =~ m{(?m)^[ ]+project:[ \t]*hosted-agent-labs/03-tools-toolbox/(?:03-web-api|04-toolbox)/shopping-assistant[ \t]*\r?$}
            && $service =~ m{(?m)^[ ]+AZURE_AI_MODEL_DEPLOYMENT_NAME:[^\r\n]*\r?$}) {
          $service =~ s{(?m)^[ ]+(?:AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):[^\r\n]*(?:\r?\n|\z)}{}g;
          $service =~ s{(?m)^([ ]+)(AZURE_AI_MODEL_DEPLOYMENT_NAME:[^\r\n]*)(\r?\n)}{$1$2$3$1SHOPPING_TOOLBOX_NAME: \${SHOPPING_TOOLBOX_NAME}$3} unless $service =~ m{(?m)^[ ]+SHOPPING_TOOLBOX_NAME:};
          $service =~ s{hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant}{hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant};
        }
        $service
      }gme
    ' azure.yaml
    grep -n "project:" azure.yaml
    grep -n -oE '^[[:space:]]*(SHOPPING_TOOLBOX_NAME|AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):' azure.yaml
    azd ai agent doctor --local-only
    ```

=== "Windows (PowerShell)"

    ```powershell
    $yaml = Get-Content azure.yaml -Raw
    $servicePattern = '(?m)^([ ]+)[^\s:#][^:\r\n]*:[ \t]*\r?\n(?:(?!\1\S)[^\r\n]*(?:\r?\n|\z))*'
    $yaml = [regex]::Replace($yaml, $servicePattern, [System.Text.RegularExpressions.MatchEvaluator]{
      param($match)
      $service = $match.Value
      if ($service -match '(?m)^[ ]+project:[ \t]*hosted-agent-labs/03-tools-toolbox/(03-web-api|04-toolbox)/shopping-assistant[ \t]*\r?$' -and
          $service -match '(?m)^[ ]+AZURE_AI_MODEL_DEPLOYMENT_NAME:[^\r\n]*\r?$') {
        $service = $service -replace '(?m)^[ ]+(AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):[^\r\n]*(\r?\n|\z)', ''
        if ($service -notmatch '(?m)^[ ]+SHOPPING_TOOLBOX_NAME:') {
          $service = $service -replace '(?m)^([ ]+)(AZURE_AI_MODEL_DEPLOYMENT_NAME:[^\r\n]*)(\r?)$', ('$1$2$3' + "`n" + '$1SHOPPING_TOOLBOX_NAME: $${SHOPPING_TOOLBOX_NAME}')
        }
        $service = $service -replace 'hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant', 'hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant'
      }
      return $service
    })
    Set-Content azure.yaml $yaml -NoNewline
    Select-String -Path azure.yaml -Pattern 'project:'
    Select-String -Path azure.yaml -Pattern '^\s*(SHOPPING_TOOLBOX_NAME|AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):' | ForEach-Object { $_.Matches.Value.Trim() }
    azd ai agent doctor --local-only
    ```

The agent service should now look like this:

```diff
     env:
       AZURE_AI_MODEL_DEPLOYMENT_NAME: ${AZURE_AI_MODEL_DEPLOYMENT_NAME}
-      AZURE_AI_SEARCH_ENDPOINT: ${AZURE_AI_SEARCH_ENDPOINT}
-      AZURE_AI_SEARCH_KNOWLEDGE_BASE: ${AZURE_AI_SEARCH_KNOWLEDGE_BASE}
-      INVENTORY_MCP_URL: ${INVENTORY_MCP_URL}
-      INVENTORY_MCP_AUDIENCE: ${INVENTORY_MCP_AUDIENCE}
-      INVENTORY_API_URL: ${INVENTORY_API_URL}
-      INVENTORY_API_KEY: ${INVENTORY_API_KEY}
+      SHOPPING_TOOLBOX_NAME: ${SHOPPING_TOOLBOX_NAME}
-    project: hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant
+    project: hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant
```

Keep the service name, model, identity, and hosting settings. The API key
stays in your root azd environment from the last lesson, but this service
doesn't reference it, so azd doesn't send it to the agent.

**Check:** The existing service points to `04-toolbox/shopping-assistant`,
has `SHOPPING_TOOLBOX_NAME` as its only tool setting, and the doctor
reports no failed checks. If it doesn't, check that `azure.yaml` still has
the Web API service configuration before continuing. Don't print the resolved
configuration to check the key.

## 6. Deploy and follow the tool calls

Deploy only the shopping assistant. This can incur build, hosting, and
model usage.

=== "macOS / Linux (bash)"

    ```bash
    azd deploy "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy $agentName
    ```

This deploys a **new version of the same agent**. A new session uses the
latest deployed version.

**Before you run the question:** Which Toolbox tool will the model call,
and what will its trace name be?

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Do you have the Summit Waterproof Hiking Boot in brown, size 9, women's version? How much does it cost and how many are available?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Do you have the Summit Waterproof Hiking Boot in brown, size 9, women's version? How much does it cost and how many are available?"
    ```

Open the agent's **Traces** tab in the
[Foundry portal](https://ai.azure.com), as in
[Observability](../../02-observability-and-evals/01-observability/).
Find the `execute_tool inventory_api___findProducts` or
`execute_tool inventory_api___getProduct` spans. Inspect their arguments
and results, and compare the product with your direct call in step 3.
The agent may use the SKU in a tool call even though the customer asked
by product name.

![A trace with inventory_api___findProducts selected. The call goes through the Toolbox, and its detailed query returns an empty items list. A second findProducts call appears below.](./images/toolbox-find-products-trace.png)

In this example, the first search returns no items, and the agent tries
another search. Open each span to compare its query and result: the API
matches search keywords literally, so a more specific query may not match.

Try these questions in fresh sessions and conversations, using the same
invocation pattern:

| Question | What to look for |
| --- | --- |
| Do you have the Archive Cotton Crew Tee in Ink, size M? Which locations have it? | `inventory___get_stock` and `inventory___list_locations` through the Toolbox. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | `refund_policies___knowledge_base_retrieve`; the reply gives the January 31, 2027 deadline and names its sources. |
| What did I buy in order ORD-1001? | `lookup_order` still runs locally in the agent. |
| I bought the boots in ORD-1002 but they're outside the return window. Do you have them in size 10? | `lookup_order` runs locally, and the stock check goes through the Toolbox. |
| Reserve two Summit Waterproof Hiking Boots for me. | The assistant explains it can check stock but can't reserve it. |

**Check:** Every earlier capability still works. In the traces, the
policy, MCP, and API calls all carry Toolbox tool names, and no
credentials appear.

## 7. Add web search in a new Toolbox version

Customers also ask general questions no store tool covers, such as how to
care for suede. Web search can answer them. Add it to the Toolbox, and
every agent that uses the Toolbox can use it.

**Before you run it:** Versions are immutable. What happens to the agents
that use this Toolbox when you create a new version?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/add_web_search.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/add_web_search.py
    ```

[`add_web_search.py`](add_web_search.py) reads the default version,
copies its tools, adds `WebSearchToolboxTool()`, and creates a new
version. It prints the version number. If a version with web search
already exists, the script prints that version's number and creates
nothing. If it's already the default because another learner published
it, continue with step 8.

Nothing changes for the agents yet. Try the new version directly before
you publish it. Replace `2` with the version the script printed:

=== "macOS / Linux (bash)"

    ```bash
    version=2
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py --version "$version"
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py --version "$version" web_search "search_query=how to clean suede hiking boots"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $version = 2
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py --version $version
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/explore.py --version $version web_search 'search_query=how to clean suede hiking boots'
    ```

When you're satisfied, publish it. This makes it the default for every
agent tracking the default version:

=== "macOS / Linux (bash)"

    ```bash
    azd ai toolbox publish "$SHOPPING_TOOLBOX_NAME" "$version"
    azd ai toolbox versions list "$SHOPPING_TOOLBOX_NAME"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai toolbox publish $env:SHOPPING_TOOLBOX_NAME $version
    azd ai toolbox versions list $env:SHOPPING_TOOLBOX_NAME
    ```

**Check:** `versions list` marks your new version as the default, and
`explore.py` without `--version` lists `web_search`.

> [!NOTE]
> In a real company, the platform team would review and publish this
> version. Here, you play both roles. The setup owns the platform
> definition: if someone reruns the setup's `azd up`, it publishes that
> definition again, without web search.

In this lab, the shopping assistant connects to the Toolbox's default
version (`/toolboxes/{name}/mcp`), so publishing updates it immediately.
In production, teams choose between two version-consumption patterns
depending on the agent:

- **Pin to a specific version** (`/toolboxes/{name}/versions/{version}/mcp`):
  Custom deployed agents, such as a production shopping assistant, often
  pin to an explicit Toolbox version. When the platform team creates a
  new version, the agent team runs evaluations against it before updating
  the pin, preventing unexpected tool schema changes, behavior shifts, or
  regressions.
- **Use the default version** (`/toolboxes/{name}/mcp`): General-purpose
  agents, such as Copilot-style assistants, often track the default
  version so they automatically receive the latest verified release
  whenever the platform team publishes it.

## 8. Approve or decline a search

The agent lists the Toolbox's tools when a session starts, so a **new
session** picks up the new default version. You don't need to redeploy.

To answer the agent's approval requests, use the supplied
[`approve.py`](approve.py). It sends your question to the
deployed agent. When the agent pauses, the script shows the tool and its
arguments and asks you to approve.

**Before you run it:** Approve the search the first time. Then run the
same question again and decline. What will the assistant say each time?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/approve.py "$agent_name" \
      "My suede hiking boots got muddy. How should I clean them?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/04-toolbox/approve.py $agentName `
      'My suede hiking boots got muddy. How should I clean them?'
    ```

You'll see `The assistant wants to run web_search with {...}` and the
query the model wrote. Read the query before you answer: it's what leaves
the store. When you approve, the reply names its web sources. When you
decline, the assistant answers without searching and tells you so.

Open **Traces** again. Find `execute_tool web_search` in the approved run,
and confirm the declined run has no web search call.

Now ask `approve.py` the stock question about the brown Summit Waterproof
Hiking Boot in size 9. **Before you run it:** Will it ask you to approve?

**Check:** The assistant asked before every web search, and only the
approved run contains `execute_tool web_search`. Store tools ran without a
prompt.

> [!IMPORTANT]
> Web searches can incur usage charges. The query goes to Grounding with
> Bing Search, which runs outside the Azure compliance and Geo boundary.
> The Microsoft [Data Protection Addendum](https://aka.ms/dpa) doesn't
> cover data sent to it. Search queries must never include order numbers,
> names, or other personal details. The prompt tells the model this, and
> the approval step lets the customer check it. See
> [Grounding with Bing Search](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/bing-tools).

## What you learned

You replaced three sets of tool code with one Toolbox endpoint. The
platform team owns the targets, their credentials, and the default
version. Your agent owns its own rules, such as asking before a web
search. Adding a tool took a new Toolbox version and a publish, not a change to
the agent's code. Every agent tracking the default version gets the tool
automatically—while pinned agents can evaluate and adopt it on their own
schedule—and every one of them must still decide when to ask the
customer.

The assistant now answers from orders, policies, two catalogs, and the
web. But each new conversation starts from nothing: it doesn't remember
what the customer told it last time. That's what we'll look at next.

> [!NOTE]
> Keep the Toolbox, its versions, and the agent for later lessons. Don't
> delete Toolbox versions that other learners may use.
> [Lab 08](../../08-clean-up/) covers cleanup at the end of the workshop.

## References

- [Toolbox in Foundry](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/toolbox)
- [Web search tool](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/web-search)
- [LangChain human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop)
- [Host LangGraph agents in Foundry](https://learn.microsoft.com/azure/foundry/how-to/develop/langchain-hosted-agents)

[Next lab](../../04-memory/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 03.4. Reuse my Lab 03.3 agent,
root azd environment, and LAB_ID. Explain how approval labels decide which
tools pause. Ask before publishing a Toolbox version or deploying, and let
me answer every approval prompt myself. Don't create another agent.
```

</details>
