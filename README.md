# Foundry Agents Workshop

**Bring your agent to production with Microsoft Foundry Agent Service.**

Take a LangGraph application from your laptop to a hosted endpoint, then build out
the tools, memory, checks, and user experience around it. Labs 01–04 progressively
add capabilities to the same Shopping Assistant, and later labs review its
security, run a local web chat, and diagnose latency. By the end you have a
working, traced, and evaluated agent, and you understand every piece of it.

[**Start the workshop →**](https://microsoft-foundry.github.io/foundry-agent-service-workshop/)

> [!NOTE]
> Some features used in this workshop are in preview. The relevant labs note
> when a feature is in preview and what it depends on.

## From prototype to production, without the plumbing

Getting an agent working on your laptop is the fun part. Running it for customers
usually means building a lot around it. Foundry Agent Service gives you those
pieces, so you can keep the framework you already use and focus on the agent.

| Capability | What Foundry provides | What you do | Lab |
| --- | --- | --- | --- |
| **Hosting** | Runs and scales your container with an endpoint, versioning, and managed sessions. | Build and deploy the agent. | [01](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/01-hosted-agent/) |
| **Conversation state** | Stores conversation history and provides a durable state store for graph checkpoints. | Connect a checkpointer to the graph. | [01](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/01-hosted-agent/) |
| **Observability and evals** | Provides tracing in Application Insights and runs evaluations. | Configure access and evaluation criteria; review the results. | [02](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/02-observability-and-evals/) |
| **Tools** | A Toolbox exposes policy knowledge, MCP and API tools, and web search through one endpoint. | Connect and authorize sources; handle approvals in the agent. | [03](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/03-tools-toolbox/) |
| **Memory** | Stores and retrieves scoped profiles and chat summaries across conversations. | Add recall and save steps, and scope memory by signed-in user. | [04](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/04-memory/) |
| **Security and governance** | Supports identity, access controls, and monitoring. | Learn how security practices apply and review gaps; nothing to provision. | [05](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/05-security-and-governance/) |
| **Chat experience** | Authorizes signed-in users and streams agent responses. | Run a local web chat that forwards the caller's token. | [06](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/06-user-interface/) |
| **Latency diagnostics** | Reports hosted-session start types and timing signals, and supports startup snapshots. | Compare sessions, prompts, and optional snapshots. | [07](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/07-latency/) |

You keep your agent code; Foundry supplies managed services around it. You still
connect services, assign access, and evaluate your application.

## Who this workshop is for

This is a hands-on introduction to Foundry Agent Service for **developers
responsible for one agent application**. You don't need an existing agent; you'll
build the example together.

We use hosted agents because that's where many developers start: the agent
already exists in LangGraph or another framework, and the hard part is running
it, not writing it. Hosted agents run that code without switching frameworks, so
what you learn here carries over to your own agent.

Platform teams that standardize many use cases across an organization also use
Foundry, but that's outside this workshop's scope.

## What you'll build

A **Shopping Assistant** for an online store. Using synthetic customer
scenarios, you'll ask it about returns and refunds; it checks the store's
return policy, looks up stock, remembers earlier conversations, and answers
in a local web chat. You trace and evaluate it along the way. Labs 01–04 deploy
versions of the same agent rather than creating a new one.

Shopping is just the example. The same building blocks apply to customer support,
internal knowledge assistants, and other agentic applications.

## How the pieces fit together

This landing-page overview shows the architecture built across the core labs.

![Shopping Assistant architecture](website/overrides/diagrams/solution-architecture.svg)

For the detailed architecture, security boundaries, and open design decisions,
see [the architecture reference](docs/architecture.md).

All customers, orders, and policies in this repo are sample data. The assistant
never executes real refunds.

## Before you start

You'll need:

- An Azure subscription with access to a Foundry project, or permission to
  create one during setup
- Git, Python, uv, the Azure CLI, and the Azure
  Developer CLI (`azd`)
- Node.js 22+ and npm for the Lab 06 web chat
- An editor and a shell: Bash on macOS/Linux or PowerShell on Windows

[Getting ready](https://microsoft-foundry.github.io/foundry-agent-service-workshop/getting-started/)
walks you through the tools, the Foundry project, and the model deployment.
See the full
[prerequisites](https://microsoft-foundry.github.io/foundry-agent-service-workshop/getting-started/01-prerequisites/)
for versions and roles. You can read the lessons before setting anything up.

## Two ways to take the workshop

- **Step by step.** Follow each lab's instructions and run the commands yourself.
- **With a coding agent.** Open this repo in GitHub Copilot (VS Code or CLI),
  Claude Code, or OpenAI Codex and ask, for example:

  ```text
  Use the run-lab skill to guide me through Lab 01.
  ```

  The agent explains each concept, asks you to predict results, stops at
  portal-only steps, verifies the outcome, and checks your understanding at the
  end. See
  [Coding agent setup](https://microsoft-foundry.github.io/foundry-agent-service-workshop/getting-started/02-coding-agent/).

Both paths use the same labs, data, and checks.

## Hosted agent labs

Start with setup and deployment. Labs 02–05 build on the same assistant. Run the
web chat after Lab 01 or later; latency diagnostics requires the memory-enabled
agent from Lab 04. Observability and evaluations are required from Lab 02 onward.

| Lab | What you'll do |
| --- | --- |
| [00 · Getting ready](https://microsoft-foundry.github.io/foundry-agent-service-workshop/getting-started/) | Meet the scenario, set up your tools, and provision Foundry |
| [01 · Your first hosted agent](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/01-hosted-agent/) | Build a LangGraph agent and deploy it as a Foundry hosted agent |
| [02 · Observability and evals](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/02-observability-and-evals/) | Trace requests, establish an evaluation baseline, and compare an improved agent |
| [03 · Tools and integrations](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/03-tools-toolbox/) | Connect Foundry IQ, an MCP server, an API, and web search through a Toolbox |
| [04 · Memory](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/04-memory/) | Recall user-scoped context across conversations with Foundry Memory |
| [05 · Security and governance](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/05-security-and-governance/) | Learn how security practices apply and review gaps; nothing to provision |
| [06 · Web chat experience](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/06-user-interface/) | Run a local, signed-in web chat with streaming and traces |
| [07 · Latency diagnostics](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/07-latency/) | Diagnose slow requests in the memory-enabled assistant |
| [08 · Clean up](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/08-clean-up/) | Optional: remove your agent, its access, and its memories |

For the no-code path, start with [Prompt agent Lab 01](prompt-agent-labs/01-prompt-agent/).

## What's in this repo

```text
getting-started/    Shared scenario, prerequisites, coding agent setup, and Foundry setup lesson
hosted-agent-labs/  One folder per hosted lab: README.md is the lesson, AGENTS.md guides coding agents
prompt-agent-labs/  Prompt agent track, starting with a tool-free Shopping Assistant
setup-foundry/      One-time Foundry provisioning and the sample services the labs call
data/synthetic/     Sample customers, orders, products, and return-policy documents
docs/               Architecture, design decisions, and the security reference
website/            Source for the workshop's documentation site
```

## Learn more

- [Architecture](docs/architecture.md): how the pieces fit together
- [Security in this workshop](https://microsoft-foundry.github.io/foundry-agent-service-workshop/hosted-agent-labs/05-security-and-governance/01-security-in-this-workshop/)
  and the [security reference](docs/security.md) for identity flow, roles, and
  threat model
- [Sample datasets](data/synthetic/README.md)
- [Glossary](GLOSSARY.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution and review instructions.
To preview the documentation site locally, follow the [site instructions](website/README.md).

## Code of conduct

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for more information.

## Security

Please do not report security vulnerabilities through public GitHub issues.
See [SECURITY.md](SECURITY.md) for reporting instructions.

## Trademarks

This project may contain trademarks or logos for projects, products, or services.
Authorized use of Microsoft trademarks or logos is subject to and must follow
[Microsoft's Trademark & Brand Guidelines](https://www.microsoft.com/en-us/legal/intellectualproperty/trademarks/usage/general).
Use of Microsoft trademarks or logos in modified versions of this project must not
cause confusion or imply Microsoft sponsorship. Any use of third-party trademarks
or logos is subject to those third parties' policies.
