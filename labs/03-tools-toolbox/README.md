# Lab 03 - Tools and integrations

**Prerequisite:** [Lab 02 - Observability and evaluation](../02-observability-and-evals/).

**About 1.5 hours** · **Four parts** · **Deploys new agent versions**

Your shopping assistant can look up an order and prepare a return. But the
real return deadline can depend on where someone bought the item, whether it
was final sale, or whether a holiday extension applies. Where should the
assistant get those rules?

In this lab, you'll give the same assistant the store's return policies and
inventory tools, then connect it to existing APIs. Finally, you'll reach all of
them through one Toolbox. Each lesson deploys a new version of the agent you
built in Lab 01.

## How the pieces connect

The diagram shows the Toolbox version you'll build in the last lesson.

<!-- Keep this image in sync with website/overrides/diagrams/tools-toolbox.html. -->
![Tools overview: A customer asks the shopping assistant about orders, policies, or stock. Order lookup stays local. The assistant reaches Foundry IQ, the inventory MCP server, the outdoor API, and approved web searches through a Toolbox. Earlier lessons connect the sources directly.](images/tools-overview.svg)

Order lookup tells the agent what was bought. MCP inventory reports products
and stock by location. The web API searches a separate outdoor catalog and
checks its availability. The policy documents tell it which rules apply. Web
search answers general questions, after the customer approves each search.
None of these gives the agent permission to approve a return or issue a refund.

The first three lessons connect each source directly to the agent. The last
one moves them behind a Toolbox that the platform team manages.

## What you'll do

1. **[Lab 03.1 - Foundry IQ](01-foundry-iq/):** Explore the return policy
   knowledge base that the workshop setup created, then give the assistant a
   tool that queries it and deploy a new version.
2. **[Lab 03.2 - MCP](02-mcp/):** Discover the setup-deployed inventory
   server's tools, call them directly, then add them to the same assistant.
3. **[Lab 03.3 - Web API](03-web-api/):** Add local Python tools that call the
   setup-deployed outdoor API directly, keeping credentials out of model arguments.
4. **[Lab 03.4 - Toolbox](04-toolbox/):** Connect the assistant to the
   platform team's Toolbox for policy, MCP, and API tools, then publish a
   version that adds web search with customer approval.

## Before you start

Complete [Lab 02](../02-observability-and-evals/) and keep your deployed
assistant, its root azd environment, and your `LAB_ID`. Run every command from
the repository root.

If you started Lab 03 before the folder was renamed, check the existing
agent service's `project:` path in your root `azure.yaml`. Change only its
Lab 03 folder segment to `03-tools-toolbox` before continuing.

> [!NOTE]
> Azure AI Search is billed while it exists, even when idle. Keep it for
> later labs. [Lab 08](../08-clean-up/) covers cleanup at the end of the
> workshop.

## Learn more

- [What is Foundry IQ?](https://learn.microsoft.com/azure/foundry/agents/concepts/what-is-foundry-iq): knowledge bases and knowledge sources for agents.
- [Agentic retrieval in Azure AI Search](https://learn.microsoft.com/azure/search/agentic-retrieval-overview): how a knowledge base plans, searches, and answers.

[Next: Lab 03.1 - Foundry IQ](01-foundry-iq/)
