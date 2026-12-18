# Lab 02 - Tools and Toolbox

**Prerequisite:** [Lab 01 - Create your first prompt agent](../01-prompt-agent/).

**About 1 hour 40 minutes** · **Five parts** · **Publishes new agent versions**

The prompt agent from Lab 01 can draft a return email, but it can't answer
"What's my last day to return this?" or "Do you have it in size M?" Where
should it get those answers, and how do you keep it from making them up?

In this lab, you'll add those sources to the same agent one at a time. You
start by extending the agent's instructions and adding Web Search for public
questions. Then you connect the sources that the workshop
setup already deployed: the refund-policy knowledge base in Foundry IQ, the
inventory MCP server, and the outdoor inventory web API. Finally, you replace
those three direct integrations with one Toolbox that a platform team manages.

Each part saves a new version of the same agent. You don't write code. Part 1
works in the portal or terminal; Part 2 uses the portal's **Knowledge** section.

## How the pieces connect

| Source | Added in | What it gives the agent | How it authenticates |
| --- | --- | --- | --- |
| Web Search | Part 1 | Public product-care information, with citations | Web IQ, managed by Foundry |
| Foundry IQ knowledge base `refund-policies` | Part 2 | Return windows and exceptions from five policy PDFs | Azure AI Search connection, project identity |
| Inventory MCP server | Part 3 | Products, stock by location, and store locations | Connection `inventory-mcp`, project identity |
| Inventory web API | Part 4 | A separate outdoor catalog with prices and availability | Connection `inventory-api`, API key stored in the connection |
| Toolbox `shopping-assistant-toolbox` | Part 5 | The three sources above, behind one endpoint | Your connection, your Entra sign-in |

Notice the last column. A prompt agent doesn't have code that holds
credentials. Every authenticated tool points at a **project connection**, and
the connection decides how Foundry signs the call. Setup granted the project's
identity access to Search and the inventory server. Part 2 checks for a Search
connection, Parts 3 and 4 reuse the setup's inventory connections, and Part 5
adds one connection of your own. You don't assign any roles in this lab.

None of these sources can look up an order, approve a return, or issue a
refund. The instructions tell the agent so, and the tools don't expose those
operations.

## What you'll do

1. **[Part 1 - Web Search](01-web-search/):** Update the agent instructions
   and add Web Search. Watch the agent refuse to
   guess a return deadline because it has no policy source yet.
2. **[Part 2 - Foundry IQ](02-foundry-iq/):** Attach the refund-policy knowledge
   base under **Knowledge** and ask the same question. The agent answers from
   the policy documents and names them.
3. **[Part 3 - MCP](03-mcp/):** Connect the inventory MCP server and check
   stock by location.
4. **[Part 4 - Web API](04-web-api/):** Describe the outdoor inventory API
   with OpenAPI and let the agent call it, without the model ever seeing the
   API key.
5. **[Part 5 - Toolbox](05-toolbox/):** Replace the three direct integrations with
   the platform team's Toolbox and compare the traces.

## Before you start

Complete [Lab 01](../01-prompt-agent/) and keep the agent you created there.
Continue with your Lab 01 path in Part 1. From Part 2 onward, use the portal
for agent edits so you don't lose changes made there. Only use a later `azd`
alternative if your generated `azure.yaml` matches the saved version,
including all tools and knowledge. Don't edit the repository's root manifest.

Parts 2 to 5 use resources from
[Setting up Foundry](../../getting-started/03-setting-up-foundry/). If you brought
your own project without running setup, you can do Part 1 only.

> [!NOTE]
> Azure AI Search is billed while it exists, even when idle. Web Search
> calls are billed separately from model calls. Leave setup resources in
> place during the lab. [Lab 06 - Clean up](../06-clean-up/) covers what to
> remove when you finish the track.

## References

- [Tools and integrations in the hosted track](../../hosted-agent-labs/03-tools-toolbox/)
- [Workshop security and identity boundaries](../../docs/security.md)

[Next: Part 1 - Web Search](01-web-search/)
