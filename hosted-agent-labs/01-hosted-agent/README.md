# Lab 01 - Build and host your first agent

**Prerequisite:** [Lab 00 - Getting ready](../../getting-started/).

**About 55 minutes** · **Two parts** · **Deploys your first hosted agent**

In this lab, you'll build a shopping assistant, test it locally, then deploy it
as a Microsoft Foundry hosted agent. You'll see how the agent uses a model and
tools to handle a return, then try it in the Foundry Playground.

## From an agentic framework to a hosted agent

Most teams start by building an agent with an agentic framework. The proof of concept
works, and the demo goes well. Then comes the next question: how do you make it
available to users? Where will it run? How will you manage access, keep
conversations separate, and investigate an unexpected answer?

[Foundry Hosted Agents](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents)
can help with that next step. In this lab, you'll build a LangGraph shopping
assistant, connect it to a model and return tools, and test it locally. Then
you'll deploy the same application to Foundry without switching frameworks.

LangGraph continues to handle the conversation and tool logic. Foundry Agents runs the
application as a hosted agent and provides its endpoint, identity, versioning,
sessions, and tracing.

Prompt agents are another valid choice: you configure their instructions, model,
and tools in Foundry rather than bringing your own agentic framework code. They can be a
good fit when that configuration is enough. This workshop focuses on hosted
agents because it follows an agent built with an agentic framework into Foundry; the
[prompt agent documentation](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/prompt-agents)
explains the alternative.

## Follow a request

Every request goes through Microsoft Entra ID twice. The caller signs in to reach
the agent's endpoint, and the agent uses its own
[agent identity](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-identity),
which Foundry creates when you deploy, to call the model. Foundry handles both
out of the box, so the app never stores an API key.

Inside the agent, the model decides when a tool can help. The application runs that
tool and gives its result back to the model, which then prepares a reply.
The checkpointer saves graph state in Foundry State Store so the agent can
continue a conversation across turns.

<!-- Keep this image in sync with website/overrides/diagrams/hosted-agent.html. -->
![Hosted agent request flow: The customer signs in with Microsoft Entra ID, then sends a message and token to the Responses endpoint. The LangGraph graph calls the chat model using the agent's identity and runs lookup_order or create_return when needed. FoundryCheckpointSaver saves and restores graph state in Foundry State Store. The customer receives the reply.](images/hosted-agent-flow.svg)

You'll build and run the assistant on your computer in
[Lab 01.1](01-create-langgraph-agent/). In
[Lab 01.2](02-deploy-to-foundry-agents/), Foundry runs the same application and
provides its endpoint.

## What you'll do

1. **[Lab 01.1 - Create a LangGraph agent](01-create-langgraph-agent/):** Set up a
   Foundry project and a chat model deployment, or reuse your own. Look at the graph
   and its two tools, then run the assistant on your computer and chat with it.
2. **[Lab 01.2 - Deploy to Foundry Agents](02-deploy-to-foundry-agents/):**
   Explore how the app uses the Responses hosting adapter, then deploy it from
   source with `azd`. The CLI creates `azure.yaml` at the repository root so
   later labs can reuse it. Then try the agent in the Foundry Playground.

> [!NOTE]
> Keep the deployed agent for later labs. [Lab 08](../08-clean-up/) covers
> cleanup at the end of the workshop.

## Learn more

- [What is Microsoft Foundry Agent Service?](https://learn.microsoft.com/en-us/azure/foundry/agents/overview): agent types, tools, and the development lifecycle.
- [Hosted agents](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents): how hosted agents run, plus their protocols, versions, sessions, and scaling.
- [Prompt agents](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/prompt-agents): the declarative alternative to hosting your own code.
- [Runtime components](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/runtime-components): conversations, responses, and other building blocks agents use.
- [Agent identity](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-identity): how a deployed agent authenticates to models and tools.
- [Agent development lifecycle](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/development-lifecycle): how building, testing, deploying, and monitoring fit together.
- [Host LangGraph agents](https://learn.microsoft.com/en-us/azure/foundry/how-to/develop/langchain-hosted-agents): the guide behind this lab's implementation.
- [Quickstart: Deploy your first hosted agent](https://learn.microsoft.com/en-us/azure/foundry/agents/quickstarts/quickstart-hosted-agent): Microsoft's end-to-end hosted-agent walkthrough.
- [Foundry Playgrounds](https://learn.microsoft.com/en-us/azure/foundry/concepts/concept-playgrounds): testing models and agents in the portal.

[Next: Lab 01.1 - Create a LangGraph agent](01-create-langgraph-agent/)
