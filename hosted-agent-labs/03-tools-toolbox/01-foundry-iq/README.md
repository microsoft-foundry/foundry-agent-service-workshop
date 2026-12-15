# Lab 03.1 - Foundry IQ

**Parent:** [Lab 03 - Tools and integrations](../).

**Prerequisite:** [Evaluations](../../02-observability-and-evals/02-evals/) and
the deployed shopping assistant.

**About 25 minutes** · **Uses setup's knowledge base** · **Deploys a new agent version**

When a customer asks, "Can I still return the scarf I bought at the outlet?",
the order tells the assistant when it was bought. It doesn't tell the
assistant which return policy applies. Its instructions tell it not to invent
store policies, so today the best it can do is say it doesn't know.

In this lab, we'll ground the assistant in Street Archive's return and refund
policies with **Foundry IQ**. The workshop setup already loaded the five
customer policy PDFs into a knowledge base. We'll explore that knowledge base,
give the agent a tool that queries it, and deploy a **new version of the same
shopping assistant**.

<!-- Keep this image in sync with website/overrides/diagrams/foundry-iq.html. -->
![Foundry IQ flow: 1. The customer asks a policy question. 2. Inside the hosted agent, the LangGraph graph calls the chat model and picks a tool. For order facts it calls lookup_order; for policy questions it calls the new knowledge_base_retrieve tool. 3. That tool calls the Foundry IQ knowledge base in Azure AI Search with the agent's identity. The knowledge base searches its knowledge source, five customer policy PDFs, and writes an answer with citations. 4. The customer gets a cited reply.](images/foundry-iq-flow.svg)

## What Foundry IQ does

Foundry IQ is the knowledge layer for agents, built on Azure AI Search. It has
two parts:

| Part | What it is | In this workshop |
| --- | --- | --- |
| **Knowledge source** | The content and how to index it. A file source chunks and embeds the uploaded files for you. | `refund-policies-source`: the five customer policy PDFs |
| **Knowledge base** | What agents query. It plans searches over its sources, ranks the passages, and returns them with references. | `refund-policies`, set to **answer synthesis** |

With **answer synthesis**, the knowledge base uses a chat model to write the
answer from the retrieved passages and cites them. The agent gets a grounded
answer and the names of the documents behind it in one call.

The policy documents:

- [Returns and refunds policy](../../../data/synthetic/knowledge/refunds/customer/street-archive-us-returns-refunds-policy-v1.0.pdf) (`SA-RET-POL-001`)
- [How to return guide](../../../data/synthetic/knowledge/refunds/customer/street-archive-us-how-to-return-guide-v1.0.pdf)
- [Refund payments and calculations guide](../../../data/synthetic/knowledge/refunds/customer/street-archive-us-refund-payments-calculations-guide-v1.0.pdf)
- [California, New York, and Texas supplement](../../../data/synthetic/knowledge/refunds/customer/street-archive-us-ca-ny-tx-state-supplement-v1.0.pdf) (`SA-RET-LEG-001`)
- [Return request forms](../../../data/synthetic/knowledge/refunds/customer/street-archive-us-return-request-forms-v1.0.pdf)

### How setup built this knowledge base

During [Setting up Foundry](../../../getting-started/03-setting-up-foundry/),
[`setup-foundry/setup.py`](../../../setup-foundry/setup.py)
(`ensure_policy_knowledge_base`) created the knowledge source and knowledge base
against the Azure AI Search REST API:

1. **Create the knowledge source (`refund-policies-source`)** as a `file` source
   with `contentExtractionMode: "minimal"` and an `azureOpenAI` embedding model
   pointing at your Foundry account's embedding deployment.
2. **Upload the five customer policy PDFs** from
   `data/synthetic/knowledge/refunds/customer/` to the source's `/files`
   endpoint (`upload_policy_document`). Azure AI Search automatically extracts,
   chunks, embeds, and indexes each PDF.
3. **Create the knowledge base (`refund-policies`)** linked to
   `refund-policies-source`, connected to your Foundry chat model deployment
   using the Search service's managed identity (granted **Cognitive Services
   OpenAI User** on the Foundry account), with `outputMode: "answerSynthesis"`,
   `retrievalReasoningEffort: "low"`, and `answerInstructions` that require
   grounding in the retrieved documents with document ID and section citations.

## Before you start

- Have the shopping assistant from [Evaluations](../../02-observability-and-evals/02-evals/)
  deployed, and its root `azd` environment selected. Run every command from
  the **repository root**.
- Keep the same `LAB_ID`. It names your agent.
- You need permission to assign roles on the Search service, such as
  **Owner** or **Role Based Access Control Administrator**, for step 4.
- The knowledge base was created in [Setting up Foundry](../../../getting-started/03-setting-up-foundry/).

Set the agent name for this terminal:

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    ```

## 1. Copy the knowledge base settings

The setup saved the Search endpoint, the knowledge base name, and the Search
service ID in its own azd environment. Copy them into the root environment,
where the agent is deployed from:

=== "macOS / Linux (bash)"

    ```bash
    for name in AZURE_AI_SEARCH_ENDPOINT AZURE_AI_SEARCH_KNOWLEDGE_BASE LAB03_SEARCH_SERVICE_ID; do
      value=$(azd env get-value "$name" --cwd setup-foundry) && azd env set "$name" "$value"
    done
    azd env get-value AZURE_AI_SEARCH_KNOWLEDGE_BASE
    ```

=== "Windows (PowerShell)"

    ```powershell
    foreach ($name in 'AZURE_AI_SEARCH_ENDPOINT', 'AZURE_AI_SEARCH_KNOWLEDGE_BASE', 'LAB03_SEARCH_SERVICE_ID') {
      $value = azd env get-value $name --cwd setup-foundry
      if ($LASTEXITCODE -eq 0) { azd env set $name $value }
    }
    azd env get-value AZURE_AI_SEARCH_KNOWLEDGE_BASE
    ```

**Check:** The last command prints `refund-policies`. If it reports that the
value isn't found, run `azd provision` in `setup-foundry` and repeat this step.

## 2. Explore the knowledge base

Before the agent uses the knowledge base, ask it questions yourself.

1. In the [Azure portal](https://portal.azure.com), open the Azure AI Search
   service from your workshop resource group.

2. Select **Agentic retrieval > Knowledge bases > refund-policies**.

3. Use its chat playground. Start a new chat for each question below.

4. After each answer, expand the references and the activity view to see
   which passages and documents it used.

**Before you run the questions:** The outlet window is in the main policy. Do
you expect the holiday question to need more than one section? What should
happen when the documents don't cover a question?

| Question | What to look for |
| --- | --- |
| What is the return window for purchases at a Street Archive outlet? | The outlet window from `SA-RET-POL-001`. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | The outlet rule **and** the holiday extension in section 14, giving the January 31, 2027 deadline. Which deadline wins, and why? |
| What internal thresholds do staff use to flag return abuse? | The customer documents don't include staff guidance. The answer should say so, not invent numbers. |
| Does Florida law give me extra rights to return an online order? | The state supplement covers California, New York, and Texas only. The answer should say that Florida isn't covered. |

**Check:** You can point to the passage behind the holiday deadline, and you
saw at least one answer that says the documents don't cover the question.

## 3. Review the code changes

The supplied [`shopping-assistant`](./shopping-assistant/main.py) folder
continues the Evaluations version. The order tools and the rest of the agent
are unchanged. There are three changes.

**Optional (for VS Code IntelliSense):** This lab deploys directly to Foundry
and doesn't require running the agent locally. If you want VS Code to resolve
the `azure-search-documents` imports and provide IntelliSense while you explore
`policy_tools.py`, install the lab's requirements into your local `uv`
environment:

=== "macOS / Linux (bash)"

    ```bash
    uv pip install -r hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant/requirements.txt
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv pip install -r .\hosted-agent-labs\03-tools-toolbox\01-foundry-iq\shopping-assistant\requirements.txt
    ```

**A new tool,** [`policy_tools.py`](./shopping-assistant/policy_tools.py). It
sends the customer's question to the knowledge base and returns the
synthesized answer with the names of the cited documents. It signs in with
the agent's own identity, just like the model calls:

```python
@tool
def knowledge_base_retrieve(question: str) -> dict[str, object]:
    """Answer a question about Street Archive return and refund policies.

    Returns a grounded answer with citations and the source document names.
    """
    with KnowledgeBaseRetrievalClient(
        endpoint=os.environ["AZURE_AI_SEARCH_ENDPOINT"],
        knowledge_base_name=os.environ["AZURE_AI_SEARCH_KNOWLEDGE_BASE"],
        credential=_credential,
    ) as client:
        result = client.retrieve(
            retrieval_request=KnowledgeBaseRetrievalRequest(
                messages=[
                    KnowledgeBaseMessage(
                        role="user",
                        content=[KnowledgeBaseMessageTextContent(text=question)],
                    )
                ]
            )
        )
    return {
        "answer": result.response[0].content[0].text,
        "sources": sorted(
            {ref.doc_name for ref in result.references or [] if getattr(ref, "doc_name", None)}
        ),
    }
```

The model reads the tool's docstring to decide when to call it, so keep it
specific.

**The agent gets the tool and instructions to use it,** in
[`main.py`](./shopping-assistant/main.py):

```diff
+from policy_tools import knowledge_base_retrieve
 from store_tools import create_return, lookup_order
```

```diff
+Answer policy questions from the knowledge base:
+- For questions about return or refund rules, deadlines, exceptions, fees, or
+  state requirements, call knowledge_base_retrieve with the customer's question.
+- Base the answer on its result and name the documents it cites. If the result
+  doesn't cover the question, say so; don't fill the gap from general knowledge.
+- Order facts still come from lookup_order. A policy doesn't confirm an order.
```

```diff
-        tools=[lookup_order, create_return],
+        tools=[lookup_order, create_return, knowledge_base_retrieve],
```

**A new package,** in [`requirements.txt`](./shopping-assistant/requirements.txt):

```diff
+azure-search-documents==12.2.0b1
```

Knowledge base retrieval is in preview, so this pins the preview SDK version.

**Before deploying:** For the holiday scarf question, which tools do you
expect the agent to call? What would the answer look like without the new
tool?

## 4. Let the agent read the knowledge base

The agent calls the knowledge base with its own Microsoft Entra identity. Give
that identity the **Search Index Data Reader** role on the Search service.
The identity was created when you first deployed the agent, and new versions
keep it, so you only do this once.

=== "macOS / Linux (bash)"

    ```bash
    agent_id=$(azd ai agent show --output json \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["principal_id"])')
    search_id=$(azd env get-value LAB03_SEARCH_SERVICE_ID)
    az role assignment create --assignee-object-id "$agent_id" --assignee-principal-type ServicePrincipal \
      --role "Search Index Data Reader" --scope "$search_id"
    sleep 120
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentId = (azd ai agent show --output json | Out-String | ConvertFrom-Json).instance_identity.principal_id
    $searchId = azd env get-value LAB03_SEARCH_SERVICE_ID
    az role assignment create --assignee-object-id $agentId --assignee-principal-type ServicePrincipal `
      --role "Search Index Data Reader" --scope $searchId
    Start-Sleep -Seconds 120
    ```

A new role assignment takes a few minutes to apply, so the last command waits
two minutes.

The knowledge base itself calls the chat model to write the answer. It uses
the Search service's own identity for that, which the setup already allowed.

**Check:** The `az role assignment create` command finishes without an error
and prints the new assignment.

## 5. Point azd at this folder

The root `azure.yaml` still deploys the agent from the Evaluations folder, and
the agent doesn't know where the knowledge base is. From the repository root,
change the service's `project:` path and add the two Search settings to its
`env:` block:

=== "macOS / Linux (bash)"

    ```bash
    perl -0pi -e 's#hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant#hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant#; s#^( +)(AZURE_AI_MODEL_DEPLOYMENT_NAME: [^\n]*\n)(?! +AZURE_AI_SEARCH_ENDPOINT:)#$1$2$1AZURE_AI_SEARCH_ENDPOINT: \${AZURE_AI_SEARCH_ENDPOINT}\n$1AZURE_AI_SEARCH_KNOWLEDGE_BASE: \${AZURE_AI_SEARCH_KNOWLEDGE_BASE}\n#m' azure.yaml
    grep -n "project:\|AZURE_AI_SEARCH" azure.yaml
    ```

=== "Windows (PowerShell)"

    ```powershell
    $yaml = (Get-Content azure.yaml -Raw) -replace 'hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant', 'hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant'
    if ($yaml -notmatch 'AZURE_AI_SEARCH_ENDPOINT:') {
      $yaml = $yaml -replace '(?m)^( +)(AZURE_AI_MODEL_DEPLOYMENT_NAME: [^\r\n]*)', ('$1$2' + "`n" + '$1AZURE_AI_SEARCH_ENDPOINT: $${AZURE_AI_SEARCH_ENDPOINT}' + "`n" + '$1AZURE_AI_SEARCH_KNOWLEDGE_BASE: $${AZURE_AI_SEARCH_KNOWLEDGE_BASE}')
    }
    Set-Content azure.yaml $yaml -NoNewline
    Select-String -Path azure.yaml -Pattern 'project:', 'AZURE_AI_SEARCH'
    ```

The agent service should now look like this:

```diff
     env:
       AZURE_AI_MODEL_DEPLOYMENT_NAME: ${AZURE_AI_MODEL_DEPLOYMENT_NAME}
+      AZURE_AI_SEARCH_ENDPOINT: ${AZURE_AI_SEARCH_ENDPOINT}
+      AZURE_AI_SEARCH_KNOWLEDGE_BASE: ${AZURE_AI_SEARCH_KNOWLEDGE_BASE}
-    project: hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant
+    project: hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant
```

At deploy time, azd fills each `${...}` from the values you copied in step 1.
The service name doesn't change, so azd updates the same agent.

## 6. Deploy and ask a policy question

Run `azd ai agent doctor --local-only` and fix any failed checks. Then deploy
only the shopping assistant. Deployment can incur hosting and build usage:

=== "macOS / Linux (bash)"

    ```bash
    azd deploy "$agent_name"
    azd ai agent show "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy $agentName
    azd ai agent show $agentName
    ```

This deploys a **new version of the same agent**. Its name, identity, and
earlier tools don't change.

**Before you ask:** Will the agent call `lookup_order`, the new tool, or both?

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
    ```

Compare the reply with what you saw in the playground in step 2. Then try a
question that mixes order facts and policy, such as "Can I still return order
ORD-1001?".

To see which tools ran, open the agent's **Traces** tab in the
[Foundry portal](https://ai.azure.com), as in
[Observability](../../02-observability-and-evals/01-observability/). Find the
`execute_tool knowledge_base_retrieve` span and its input and output.

![A trace with the execute_tool knowledge_base_retrieve span selected between two chat calls. The Input shows the question the model sent to the tool. The Output shows the knowledge base's answer with reference IDs and the policy PDFs it used as sources.](./images/knowledge-base-retrieve-trace.png)

**Check:** The reply gives the January 31, 2027 deadline and names a policy
document, and the trace shows an `execute_tool knowledge_base_retrieve` span.

If the tool returns a `Forbidden` error, the role from step 4 may not have
applied yet. Wait a few minutes and ask again.

## What you learned

You explored a Foundry IQ knowledge base and saw how answer synthesis cites
its sources and handles questions it can't answer. You gave the shopping
assistant a tool that queries the knowledge base with its own identity, and
deployed it as a new version of the same agent.

> [!NOTE]
> Keep the knowledge base and the agent for later labs.
> [Lab 08](../../08-clean-up/) covers cleanup at the end of the workshop.

## References

- [What is Foundry IQ?](https://learn.microsoft.com/azure/foundry/agents/concepts/what-is-foundry-iq)
- [Create a knowledge base](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base)
- [Create a file knowledge source](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-file)
- [Retrieve data from a knowledge base](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-retrieve)
- [Test agentic retrieval in the portal](https://learn.microsoft.com/azure/search/get-started-portal-agentic-retrieval#test-agentic-retrieval)

[Next: MCP](../02-mcp/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 03.1. Reuse my deployed agent
and root azd environment. Copy the knowledge base settings without printing
values, and stop while I explore the knowledge base playground. Ask before
assigning the Search role and before deploying.
```

</details>
