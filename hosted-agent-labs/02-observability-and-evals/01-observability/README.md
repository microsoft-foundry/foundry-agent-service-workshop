# Lab 02.1 - Observability

**Parent:** [Lab 02 - Observability and evaluation](../).

**Prerequisite:** The deployed shopping assistant from [Lab 01](../../01-hosted-agent/).

**About 15 minutes** · **Uses your deployed assistant** · **No new deployment**

In Lab 01, we deployed the shopping assistant so customers can use it. Now
imagine a customer contacts support because the assistant gave an unexpected
answer about a return. The answer alone doesn't tell us whether the model
misread the request, `lookup_order` returned something unexpected, or a step
failed along the way.

This is the architecture from [Lab 01.2](../../01-hosted-agent/02-deploy-to-foundry-agents/),
with one addition. While the hosted session handles a request, it sends
[OpenTelemetry](https://opentelemetry.io/docs/what-is-opentelemetry/) data about the agent, model, and tool calls to the Application
Insights resource connected to the project. The Foundry portal reads that data
to show traces, the annotations we add during review, and the monitoring
dashboard.

<!-- Keep this image in sync with website/overrides/diagrams/observability.html. -->
![Hosted agent tracing flow: The customer signs in with Microsoft Entra ID, then sends a message and token to the Responses endpoint. The LangGraph graph calls the chat model using the agent's identity and runs lookup_order or create_return when needed. The hosted agent sends OpenTelemetry spans to Application Insights. The customer receives the reply, and you review the trace in the Foundry portal under Traces, Annotations, and Monitor.](images/observability-flow.svg)

We'll connect the Foundry project to Application Insights, send a return
question, and follow that request through a trace. Then we'll review the answer
and monitor how the assistant is being used. The next lab uses evaluations to
check response quality across a set of test questions.

## What a trace shows

A request can involve the agent, one or more model calls, and tools. A trace
records that path so we can follow how a customer question became an answer:

| Concept | What to look for |
| --- | --- |
| **Trace** | The recorded path of one request, identified by a **Trace ID**. |
| **Span** | One operation in that path, such as the agent invocation, model call, or `lookup_order`, with its own duration and status. |
| **Parent and child spans** | Nested operations. Expand the agent span to follow the work it performed. |
| **Attributes** | Details recorded for a span, such as the model, token usage, or tool input and result. |
| **Conversation ID** | Groups turns in a conversation. Each turn can have its own trace. |

Foundry uses **OpenTelemetry** to record and organize these operations in the
connected **Application Insights** resource. The hosted-agent integration
provides traces for the agent, model, and tool calls without adding tracing
code to the shopping assistant.

Use the timing bars to spot slow operations. Parent and child spans can overlap,
so adding their durations does not give the total request latency. A successful
span means the operation completed without a recorded error; it doesn't tell
you whether the answer was correct or helpful. Compare the tool result with
what the assistant told the customer.

Span inputs and outputs hold conversation content, such as the customer's
messages and their order details. Limit who can read the Application Insights
resource. In production, record message content only while you debug.

## Before you start

- Open your workshop project in the [Foundry portal](https://ai.azure.com/) with
  **New Foundry** turned on. See
  [Tour the Foundry portal](../../../getting-started/03-setting-up-foundry/#tour-the-foundry-portal)
  if you need a refresher.
- The workshop setup already created an Application Insights resource and
  connected it to your project. 
- Have access to read its telemetry. For log queries, you need **Log Analytics
  Reader** on the connected Application Insights resource; the workshop setup
  grants it to you. **Foundry User** on the project alone does not grant
  access to traces.
- To save a human review, you also need **Monitoring Metrics Publisher** on
  Application Insights. The workshop setup grants this role; the review script
  uses your Microsoft Entra sign-in instead of an instrumentation key.
- Use the workshop's sample order `ORD-1001`. Traces can include the customer's
  message and tool details, so don't enter real customer information.

## 1. Check the Application Insights connection

Foundry stores traces in Application Insights. The workshop setup already
created a resource and connected it to your project as `workshop-monitoring`.
A project can have only one Application Insights connection, and it applies to
every agent in the project, so don't create another one.

The setup turns off key-based (local) authentication on the resource, so
everything that writes telemetry signs in with Microsoft Entra ID. That's why
the portal's **Connect** option with **API Key** authentication doesn't work for
this resource.

From the repository root, list the project's Application Insights connection:

=== "macOS / Linux (bash)"

    ```bash
    azd ai connection list --kind app-insights
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai connection list --kind app-insights
    ```

**Check:** One connection, `workshop-monitoring`, is listed with auth type
`ProjectManagedIdentity`. In the Foundry portal, **Build > Agents > Traces**
no longer asks you to connect a resource. Foundry now records server-side
traces, such as the agent run and model calls, with the project's identity.

### Let the agent send its tool spans

Foundry records the agent run and model calls for you. Your agent sends its own
tool-call spans, such as `execute_tool lookup_order`, using its own identity.

Each hosted agent gets its own Microsoft Entra identity when you first deploy
it. That identity isn't the project's identity, so the setup couldn't grant it
anything ahead of time. Give the agent's identity the **Monitoring Metrics
Publisher** role on the Application Insights resource. Without it, the trace
shows the agent run and model calls, but no tool calls, and the agent's logs
show `Forbidden` errors from the exporter.

From the repository root, run these commands. They read the agent's identity
and the Application Insights resource, then assign the role. You need
permission to assign roles on that resource, such as **Owner** or **Role Based
Access Control Administrator**.

=== "macOS / Linux (bash)"

    ```bash
    agent_id=$(azd ai agent show --output json \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["principal_id"])')
    app_insights_id=$(azd ai connection list --kind app-insights --output json \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["target"])')
    az role assignment create --assignee-object-id "$agent_id" --assignee-principal-type ServicePrincipal \
      --role "Monitoring Metrics Publisher" --scope "$app_insights_id"
    sleep 120
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentId = (azd ai agent show --output json | Out-String | ConvertFrom-Json).instance_identity.principal_id
    $appInsightsId = (azd ai connection list --kind app-insights --output json | Out-String | ConvertFrom-Json)[0].target
    az role assignment create --assignee-object-id $agentId --assignee-principal-type ServicePrincipal `
      --role "Monitoring Metrics Publisher" --scope $appInsightsId
    Start-Sleep -Seconds 120
    ```

You only need to do this once. New versions of the agent keep the same
identity, so you don't need to redeploy. A new role assignment takes a few
minutes to reach Application Insights, so the last command waits two minutes
before you send traffic.

**Check:** The `az role assignment create` command finishes without an error
and prints the new assignment.

## 2. Send a return question

1. In the Foundry portal, open your deployed shopping assistant's
   **Playground**.
2. Ask about the daypack from the workshop's sample order:

   ```text
   I want to return the daypack from order ORD-1001. It is too small for my
   laptop, unused, and still has its tags.
   ```

**Before you send it:** What should the assistant check before it answers?

3. Wait for the assistant to check the order.

   ![Foundry Playground showing the daypack return question, the order lookup, and the assistant asking whether to prepare a return request.](./images/return-question-playground.png)

**Check:** The assistant looks up the order, explains whether it is eligible,
and asks for confirmation. It does not create a return just because you asked
about eligibility.

## 3. Follow the request through its trace

1. Under the assistant's answer in the Playground, select **Traces**. If the
   trace isn't ready yet, wait a minute and try again.

   ![The Playground response toolbar with the Traces button highlighted.](./images/playground-traces-button.png)

   Alternatively, select **Traces** in your agent's menu, then find and open
   the request by its time and input.

   ![The Traces tab in the shopping assistant's menu.](./images/agent-traces-tab.png)

2. In **Trajectories**, expand the spans and follow the request from the agent
   to the model and `lookup_order`.
3. Select the tool span. Compare its input and result with what the assistant
   told the customer. Check the duration, status, and any recorded errors in
   **Input + Output** and **Metadata**.

   ![Foundry trace for ORD-1001 with the lookup_order span selected, showing the order lookup input and the daypack's return-window details.](./images/tool-call-trace-example.png)

   The tool found the daypack and returned the details the assistant needed:
   it was delivered 7 days ago, is within the 30-day return window, and
   requires the item to be unused with tags. Compare those details with what
   the assistant told the customer.

4. Open the **Conversation ID** to see the other turns in the conversation.

**Check:** You can point to the model's response and the `lookup_order`
result that informed it. A successful span says the operation completed; it
doesn't establish that the answer was helpful or correct.

## 4. Trace a request from the CLI

The store website won't use the Foundry Playground. It will call the same
endpoint through a client library or service. For this exercise, use `azd` to
send a request to the deployed agent from the terminal.

From the repository root, start a new conversation and ask the same return
question. `azd` uses the selected Lab 01 environment and the agent in
`azure.yaml`.

**Before you send it:** Will the CLI request follow a different path through
the agent than the Playground request?

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke --protocol responses --new-session \
      "I want to return the daypack from order ORD-1001. It is too small for my laptop, unused, and still has its tags."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke --protocol responses --new-session `
      "I want to return the daypack from order ORD-1001. It is too small for my laptop, unused, and still has its tags."
    ```

Note the time the command runs. In **Build > Agents > Traces**, find the new
request by its time and input.

**Check:** The CLI request appears in the same trace list as the Playground
request. Expand it and find the agent, model, and `lookup_order` spans.

## 5. Record a human review (preview)

Traces show what ran. Use a [human annotation](https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/trace-annotations)
to record whether the response helped the customer.

1. Open a trace and select the agent span with the response.

2. Read **Input + Output** and compare the answer with the customer's request
    and the tool result.

3. Choose **Good** or **Bad** based on the answer, not whether the span
    succeeded. Write a short explanation based on the trace. For example:

    ```text
    The agent used the order lookup and its answer matches the tool result.
    ```

4. Install the review script's dependencies in the existing root Python
    environment:

    On an Intel Mac, use a Linux or Windows environment for this script; see
    [macOS on Intel](../../../getting-started/01-prerequisites/#macos-on-intel).

    If installation fails, see
    [Package installation troubleshooting](../../../getting-started/01-prerequisites/#package-installation-troubleshooting).

    === "macOS / Linux (bash)"

        ```bash
        uv pip install -r hosted-agent-labs/02-observability-and-evals/01-observability/human-review/requirements.txt
        ```

    === "Windows (PowerShell)"

        ```powershell
        uv pip install -r hosted-agent-labs/02-observability-and-evals/01-observability/human-review/requirements.txt
        ```

5. Copy the trace ID from the selected trace. From the repository root, run
    the script with that ID, your rating, and explanation:

    === "macOS / Linux (bash)"

        ```bash
        trace_id='paste the Trace ID copied from Foundry Traces'
        if FOUNDRY_PROJECT_ENDPOINT=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT) &&
           test -n "$FOUNDRY_PROJECT_ENDPOINT"; then
          export FOUNDRY_PROJECT_ENDPOINT
          uv run python hosted-agent-labs/02-observability-and-evals/01-observability/human-review/annotate_trace.py \
            "$trace_id" good \
            "The agent used the order lookup and its answer matches the tool result."
        else
          echo "FOUNDRY_PROJECT_ENDPOINT is missing from the root azd environment."
        fi
        ```

    === "Windows (PowerShell)"

        ```powershell
        $traceId = 'paste the Trace ID copied from Foundry Traces'
        $env:FOUNDRY_PROJECT_ENDPOINT = azd env get-value FOUNDRY_PROJECT_ENDPOINT
        if ($LASTEXITCODE -ne 0 -or -not $env:FOUNDRY_PROJECT_ENDPOINT) {
          throw 'FOUNDRY_PROJECT_ENDPOINT is missing from the root azd environment.'
        }
        uv run python hosted-agent-labs/02-observability-and-evals/01-observability/human-review/annotate_trace.py `
          $traceId good `
          'The agent used the order lookup and its answer matches the tool result.'
        ```

    Change `good` to `bad` when the answer did not help. The script uses
    `DefaultAzureCredential` to query the agent span and write the review to
    Application Insights. On an Azure VM, [select Azure CLI for the local command](../../01-hosted-agent/01-create-langgraph-agent/#use-your-azure-cli-sign-in-for-a-local-run)
    if you intend to run it as your learner account. It also enables the Foundry SDK's
    experimental GenAI tracing; the script doesn't disable Azure Monitor
    tracing or metrics.

6. Wait a minute or two, then refresh the trace list.

    ![Foundry trace list showing a Builder: Good annotation on the reviewed request.](./images/trace-annotation-list.png)

7. Open the reviewed trace, select the agent span, and open **Annotations**.
    Expand **History** to see your rating and comment.

    ![Foundry trace showing the agent response and a Good rating and comment in annotation history.](./images/human-review-annotation.png)

**Check:** Your rating and explanation appear in the selected span's annotation
history. If you don't see it yet, wait and refresh. The review doesn't change
the agent or rerun the request.

## 6. Monitor the shopping assistant (preview)

You've followed one return request. As more customers use the assistant, the
store also needs to know how often it runs and what resources it uses. The
[agent monitoring dashboard](https://learn.microsoft.com/azure/foundry/observability/how-to/how-to-monitor-agents-dashboard)
shows those trends and lets you return to the traces when you want to
investigate further.

**Before you look:** Which numbers would you expect to change as more
customers use the assistant?

1. On your shopping assistant's page, select **Monitor > Overview**. Choose a
    time range that includes the questions you sent, such as **Last Day** or
    **7D**.

    ![Agent Monitor overview showing token usage, agent runs, and Gen AI errors.](./images/monitor-overview.png)

2. Look at **Agent runs** to see how often your assistant ran during that
    period. Select **View agent traces** to investigate individual requests.
    The **Gen AI errors** chart can help you spot failed operations.

3. Scroll to **Token usage** to see input, output, and cached tokens by model.
    Input tokens are what the model receives; output tokens are what it generates.
    Cached tokens are previously processed input reused when available.

    ![Token usage chart showing daily project token usage by model.](./images/monitor-token-usage-small.png)

    [View the full-size chart](./images/monitor-token-usage.png).

    This chart shows model usage for the **project**, so it can include activity
    beyond your shopping assistant. Select a point or bar to view agent traces
    for that period. If usage increases, traces can help you investigate whether
    longer conversations or additional model calls contributed.

4. Scroll further down in **Overview** to find **Hosting compute** and
    **Hosting memory**. These charts show resources used by active hosted-agent
    sessions over time: CPU in **vCPU-hours** and memory in **GiB-hours**. One
    vCPU-hour means one vCPU for one hour; one GiB-hour means one GiB of memory
    for one hour.

    ![Hosting compute and memory charts alongside tool calls and agent runs.](./images/monitor-hosting-resources.png)

    These hosting resources are separate from model token usage. A
    [session](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents#session-compute-lifecycle)
    can remain active after an answer, until its idle timeout.

5. Compare **Tool calls and agent runs**. The assistant can call `lookup_order`
    to answer a return question, but a run can use a tool more than once or not
    at all.

**Check:** You can find the agent's runs, project token usage, and hosted
compute and memory charts. If a chart is empty, check the time range and allow
time for new data to appear.

## If you don't see traces

- Confirm Application Insights is connected to the same project as your agent.
- Send a new message after connecting it, wait a few minutes, and refresh.
- Check the time range and any active filters.
- If traces show the agent run and model calls but no `execute_tool` spans,
  give the agent's identity the trace role in
  [Let the agent send its tool spans](#let-the-agent-send-its-tool-spans).
  Then send a new message and wait a few minutes.
- If you see an authorization error, ask your administrator to check telemetry
  access on the connected Application Insights and Log Analytics resources.
- If the review script cannot find the agent span, check that the copied Trace
  ID is correct and wait a few minutes for the trace to arrive.
- If the review script reports an authorization error, ask your administrator
  to check your **Monitoring Metrics Publisher** role on Application Insights.
  Trace-reader access alone does not grant permission to write feedback.

## What you learned

You followed a customer's return question through the agent, model, and order
lookup, then recorded your assessment of the answer. You also explored agent
runs, token usage, and hosting resources. In the [next lab](../02-evals/),
you'll evaluate how the assistant handles a range of customer questions.

## References

- [Agent tracing overview](https://learn.microsoft.com/azure/foundry/observability/concepts/trace-agent-concept)
- [Trace a hosted agent](https://learn.microsoft.com/azure/foundry/observability/quickstarts/quickstart-tracing-hosted-agent)
- [Set up tracing in Microsoft Foundry](https://learn.microsoft.com/azure/foundry/observability/how-to/trace-agent-setup)
- [Annotate traces with human feedback (preview)](https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/trace-annotations)
- [Monitor agents with the Agent Monitoring Dashboard](https://learn.microsoft.com/azure/foundry/observability/how-to/how-to-monitor-agents-dashboard)
- [Hosted agent session compute lifecycle](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents#session-compute-lifecycle)
- [Plan and manage costs for Microsoft Foundry](https://learn.microsoft.com/azure/foundry/concepts/manage-costs#monitor-in-foundry-portal)
- [Application Insights authentication options](https://learn.microsoft.com/azure/azure-monitor/app/azure-ad-authentication)
- [Create Application Insights with Azure CLI](https://learn.microsoft.com/cli/azure/monitor/app-insights/component#az-monitor-app-insights-component-create)
- [Application Insights managed workspaces](https://learn.microsoft.com/azure/azure-monitor/app/managed-workspaces)
- [OpenTelemetry overview](https://opentelemetry.io/docs/what-is-opentelemetry/)

[Next: Evaluations](../02-evals/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 02.1, using the Lab 02
AGENTS.md. Reuse my Lab 01 agent and root azd environment. Ask before
granting the agent identity its monitoring role, and stop while I open the
trace, annotate it, and check the dashboard in the portal.
```

</details>
