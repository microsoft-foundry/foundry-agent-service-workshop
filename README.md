# Foundry Agents Workshop

**Bring your agent to production with Microsoft Foundry Agent Service.**

Take a LangGraph application from your laptop to a hosted endpoint, then build out
the tools, memory, checks, and user experience around it. Labs 01–04 add one
capability at a time to the same Shopping Assistant, and later labs review its
security, put it in a web chat, and diagnose latency. By the end you have a
working, traced, and evaluated agent, and you understand every piece of it.

[**Start the workshop →**](labs/00-getting-ready/)

> [!NOTE]
> Foundry hosted agents, Memory, and Evaluations are in preview. Features and
> commands may change; each lab notes what it depends on.

## From prototype to production, without the plumbing

Getting an agent working on your laptop is the fun part. Running it for customers
usually means building a lot around it. Foundry Agent Service gives you those
pieces, so you can keep the framework you already use and focus on the agent.

| Capability | What Foundry handles | What you skip | Lab |
| --- | --- | --- | --- |
| **Hosting** | Deploy your container and Foundry runs it, scales it, and keeps it available. | Provisioning and managing a cluster | [01](labs/01-hosted-agent/) |
| **Sessions** | Each conversation keeps its own state and picks up where it left off, even after a restart. | Building a state store | [01](labs/01-hosted-agent/) |
| **Observability and evals** | Tracing, evaluations, and insights show how answers change and where time goes. | Stitching together a telemetry stack | [02](labs/02-observability-and-evals/) |
| **Tools** | A Toolbox puts APIs, MCP servers, and search indexes behind one governed endpoint. | Per-tool sign-in plumbing | [03](labs/03-tools-toolbox/) |
| **Memory** | Foundry Memory remembers what matters about each customer and recalls it next time. | Designing a memory pipeline | [04](labs/04-memory/) |
| **Identity** | The agent gets its own Microsoft Entra identity, and Foundry checks every caller's access. | Keys in your code | [05](labs/05-basic-security-and-governance/) |

You keep your agent code. Foundry takes care of what surrounds it.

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

A **Shopping Assistant** for an online store. Customers ask it about returns and
refunds; it checks the store's return policy, looks up stock, remembers earlier
conversations, and answers in a web chat. You trace and evaluate it along the
way. Labs 01–04 each deploy a new version of the same agent rather than
creating a new one.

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

- An Azure subscription where you can create resources
- Git, Python, uv, the Azure CLI, and the Azure
  Developer CLI (`azd`)
- An editor and a shell: Bash on macOS/Linux or PowerShell on Windows

[Getting ready](labs/00-getting-ready/) walks you through the tools, the Foundry
project, and the model deployment. See the full
[prerequisites](labs/00-getting-ready/01-prerequisites/) for versions and roles.
You can read the lessons before setting anything up.

## Two ways to take the workshop

- **Step by step.** Follow each lab's README and run the commands yourself.
- **With a coding agent.** Open this repo in GitHub Copilot (VS Code or CLI),
  Claude Code, or OpenAI Codex and ask, for example:

  ```text
  Use the run-lab skill to guide me through Lab 01.
  ```

  The agent explains each concept, asks you to predict results, stops at
  portal-only steps, verifies the outcome, and checks your understanding at the
  end. See [Coding agent setup](labs/00-getting-ready/02-coding-agent/).

Both paths use the same labs, data, and checks.

## The labs

Start with setup and deployment. Labs 02–05 build on the same assistant. Once
your agent is deployed, you can run the web chat and latency labs in any order.
Observability and evaluations are required from Lab 02 onward.

| Lab | What you'll do |
| --- | --- |
| [00 · Getting ready](labs/00-getting-ready/) | Meet the scenario, set up your tools, and provision Foundry |
| [01 · Your first hosted agent](labs/01-hosted-agent/) | Build a LangGraph agent and deploy it as a Foundry hosted agent |
| [02 · Observability and evals](labs/02-observability-and-evals/) | Add tracing, an evaluation baseline, and agent insights |
| [03 · Tools and integrations](labs/03-tools-toolbox/) | Connect Foundry IQ, an MCP server, an existing API, and a Toolbox |
| [04 · Memory](labs/04-memory/) | Remember customers across conversations with Foundry Memory |
| [05 · Basic security and governance](labs/05-basic-security-and-governance/) | Review the security you get by following each lab's best practices |
| [06 · Web chat experience](labs/06-user-interface/) | Bring the assistant into a customer-facing web chat |
| [07 · Latency diagnostics](labs/07-latency/) | Diagnose slow requests in the memory-enabled assistant |
| [08 · Clean up](labs/08-clean-up/) | Optional: remove your agent, its access, and its memories |

## What's in this repo

```text
labs/            One folder per lab: README.md is the lesson, AGENTS.md guides coding agents
setup-foundry/   One-time Foundry provisioning and the sample services the labs call
data/synthetic/  Sample customers, orders, products, and return-policy documents
docs/            Architecture, design decisions, and the security reference
website/         Source for the workshop's documentation site
```

## Learn more

- [Architecture](docs/architecture.md): how the pieces fit together
- [Security in this workshop](labs/05-basic-security-and-governance/01-security-in-this-workshop/)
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
or logos are subject to those third-party's policies.
