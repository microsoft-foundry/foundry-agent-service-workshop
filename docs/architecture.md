# Intended architecture

The Lab 06 local web chat uses the delegated-token flow shown below. Other arrows
describe intended relationships, not connected or verified components.

The core workshop uses web chat with required observability/evals and security
best practices. Teams, advanced governance (including AI Gateway and
fine-grained MCP denial), and infrastructure-as-code exercises are optional
extensions. The diagram shows the broader solution, not prerequisites for
completing the core labs.

```mermaid
flowchart TD
    Learner[Signed-in learner] --> Entra[Microsoft Entra ID]
    Web[Local React SPA] -->|MSAL delegated token| Entra
    Web -->|Bearer token and chat| API[Local FastAPI API]
    API -->|Forward caller token| Agent[Foundry hosted agent / LangGraph]
    Teams[Optional Teams integration] --> API
    Agent --> Memory[Short-term and long-term memory / snapshots]
    Agent --> Toolbox[Foundry toolbox]
    Toolbox --> Skill[Refund-assistance skill]
    Toolbox --> MCP[MCP tools]
    Toolbox --> IQ[Foundry IQ / return policies]
    MCP --> Inventory[Inventory REST API adapter]
    IQ -. Source to confirm .-> SharePoint[Optional SharePoint]
    Agent --> Model[Model access / AI Gateway placement TBD]
```

Lab 06's API does not use a service identity or persist the caller's token. Foundry
validates the delegated token and applies the signed-in user's access. Toolbox
access is the intended governed boundary for agent tools. The exact REST-to-tool
adapter and AI Gateway placement must be validated before implementation; this
diagram does not assert a deployment topology or automatic compatibility.

## Component responsibilities

| Component | Responsibility |
| --- | --- |
| Web application | Local React/Vite chat UI, MSAL sign-in, version selection, and accessible conversation rendering. |
| Application/channel boundary | Local FastAPI service forwards the user's delegated token, streams Responses events, and continues explicit tool approvals. |
| Hosted agent | LangGraph orchestration of refund guidance, knowledge retrieval, memory, and permitted tool calls. |
| Memory | Responses conversation history for hosted short-term context; Foundry Memory for long-term user memory; explicitly defined snapshots remain separate. |
| Toolbox | Governed access to tools, skills, MCP connections, and knowledge retrieval. |
| Inventory adapter | Translate an approved tool request into the inventory REST API contract. |
| Foundry IQ integration | Retrieve return-policy evidence; keep the source connector decision open. |
| Policy configuration | Server-side MCP tool restrictions, AI Gateway policy, and toxicity guardrails. |
| Observability | Correlated agent/channel/tool traces, monitoring, and agent insights. |
| Evaluations | Refund correctness, grounding, tool policy, safety, memory isolation, and channel behavior. |

## Security and data boundaries

- Lab 06 uses a single-tenant SPA registration and delegated Foundry token. The
  app has no client secret or service identity; each caller still needs Foundry
  access. Teams identity mapping remains unresolved.
- The browser holds the MSAL cache in session storage. The API forwards tokens
  without logging or persisting them. Keep credentials and service tokens out of
  browser code and Git, and authorize access to each user's data.
- Enforce denied MCP tools server-side, not through instructions or hidden UI
  controls. The enforcement location and direct-call bypass prevention are TBD.
- Treat retrieved documents and tool output as untrusted input.
- Toxicity guardrails do not replace authentication or tool authorization.
- Avoid raw personal data in traces, snapshots, memory examples, and eval datasets.
  Define retention and deletion before persisting customer content.
- Refund execution and approval requirements remain undecided; no autonomous
  financial action is authorized by this architecture.

For how the labs handle identity, roles, and security risks, see
[Security in this workshop](../hosted-agent-labs/05-security-and-governance/01-security-in-this-workshop/)
and the more detailed [security reference](security.md).

## References

- [Foundry hosted agents](https://learn.microsoft.com/azure/ai-foundry/agents/concepts/hosted-agents?view=foundry)
- [Foundry tracing](https://learn.microsoft.com/azure/foundry/observability/concepts/trace-agent-concept)
- [LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview)

The LangGraph reference is informational, not a selection of Python over TypeScript.
