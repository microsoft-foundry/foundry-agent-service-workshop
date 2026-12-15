# Lab 07 - Hosted agent latency

**Prerequisite:** The deployed memory-enabled shopping assistant from
[Lab 04 - Memory](../04-memory/).

**About 60 minutes** · **Uses your deployed assistant** · **No new deployment**

This lab measures the latest deployed version of your Lab 04 memory agent.
Foundry does the heavy lifting: it reuses sessions, can restore startup
snapshots, and reports its own timing for each request, so you can see where
the time goes without adding any code.

A customer asks the shopping assistant about a return and waits. And waits.
Was the model slow? Did Foundry have to start a new container for the
session? Or was the request itself much bigger than usual? From the
customer's side, it all looks the same: a slow answer.

In this lab, we'll measure where the time goes in your shopping assistant.
A small runner calls its Responses endpoint directly, so we can see
each boundary: when the response headers arrive, when the first text appears,
and when the answer finishes. We'll compare fresh and reused sessions, short
and long prompts, and, optionally, agent versions with and without memory
snapshots. Then we'll use that evidence to diagnose one slow request.

The Lab 04 workload deliberately stays intact. Blocking Foundry Memory recall,
the model, and tools are part of the measured agent workload; the asynchronous
memory update begins after the answer and should not block completion. The
runner does not claim that end-to-end latency is platform overhead.

## What a latency measurement shows

The runner calls the hosted agent's Responses endpoint directly, so every measurement boundary is visible.

<!-- Keep this image in sync with website/overrides/diagrams/latency.html. -->
![Hosted agent latency measurement: The runner refreshes an Entra token before timing, then sends a streaming Responses request. Foundry prepares or reuses a session and the hosted agent calls its model and tools. The runner records headers, first visible text, completion, debug signals and token usage, saves the results, and deletes the sessions it created.](images/latency-flow.svg)

The runner captures these signals for every request:

| Signal | Unit | What it answers | Source |
|---|---:|---|---|
| Response headers | ms | How long from sending the request until the client receives response headers? | Client clock; includes the caller-to-service path |
| First visible text (TTFT) | ms | How long until the client receives the first visible answer text? | Client clock |
| Complete response | ms | When did the full streamed response finish? | Client clock |
| Session start type | category | Was the lifecycle reported as cold, warm, or resume? | Hosted debug header |
| Platform stages | ms | Which reported platform stage is the largest diagnostic signal? | Hosted debug headers |
| Response begin | ms | How long from service acceptance until response headers are committed? This is not time to the first body byte or event. | Hosted debug header |
| Input/output tokens | tokens | Did prompt or generation work change between cohorts? | Responses usage |
| Request IDs | identifier | Which request can an engineering team correlate with service telemetry? | Response headers |

The four platform timing components add up to the response-begin value. Infrastructure
setup and container-readiness timings are omitted for warm starts; on cold or resumed
starts, they can also be omitted when the service cannot capture those boundaries, with
the time included in platform preprocessing. These are diagnostic signals, not an SLA:
do not use one small run to claim a universal platform overhead.

## Before you start

- Complete [Lab 04 - Memory](../04-memory/) and deploy its latest version of
  the same shopping assistant. Keep the same root azd environment and
  learner-unique `LAB_ID`.
- Use the Python and uv setup from
  [Prerequisites](../../getting-started/01-prerequisites/). On an Intel Mac, use
  a Linux or Windows environment; see
  [macOS on Intel](../../getting-started/01-prerequisites/#macos-on-intel).
- Your Azure sign-in needs **Foundry User** on the Foundry project. The
  runner reads the agent's configuration, invokes its endpoint, and
  deletes the sessions it creates. **Foundry Agent Consumer** can invoke
  an agent but can't read its configuration. See the
  [Foundry RBAC guide](https://learn.microsoft.com/azure/foundry/concepts/rbac-foundry)
  and [hosted-session management guide](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions).
- Step 5 is optional. Prefer two immutable versions of one agent that differ
  only in the snapshot setting. Two otherwise identical agents are also
  supported. Your instructor may provide this pair.

Every sample uses model tokens and hosted-agent compute. The Lab 04 agent also
runs one memory search for every request. After each reply, it starts a memory
update that calls the chat and embedding models. The prompt-size scenario sends
its long test prompts through that update too. If a whole class shares one
comparison target pair, the instructor should create a
[Cost Management budget alert](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets)
first. Budget alerts notify; they don't stop usage.

Lab 04 also sends each test exchange to Foundry Memory in the signed-in caller's
scope. That background update can affect what later requests recall.
Use only the lab's test prompts, keep the paired order alternating, and use
[Lab 08](../08-clean-up/) to delete your workshop memories when finished.

## 1. Configure the runner

From the **repository root**, install the runner's dependencies and write its
settings to `hosted-agent-labs/07-latency/.env`. The commands read your project endpoint,
model deployment, and `LAB_ID` from azd without printing them.

If installation fails, see
[Package installation troubleshooting](../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/07-latency/requirements.txt
    {
      echo "FOUNDRY_PROJECT_ENDPOINT=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry)"
      echo "FOUNDRY_AGENT_NAME=shopping-assistant-$(azd env get-value LAB_ID)"
      echo "FOUNDRY_MODEL=$(azd env get-value FOUNDRY_MODEL --cwd setup-foundry)"
    } > hosted-agent-labs/07-latency/.env
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/07-latency/requirements.txt
    @(
      "FOUNDRY_PROJECT_ENDPOINT=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry)"
      "FOUNDRY_AGENT_NAME=shopping-assistant-$(azd env get-value LAB_ID)"
      "FOUNDRY_MODEL=$(azd env get-value FOUNDRY_MODEL --cwd setup-foundry)"
    ) | Set-Content hosted-agent-labs/07-latency/.env
    ```

Run the remaining commands from the repository root. For step 5, configure one
comparison mode in `hosted-agent-labs/07-latency/.env`, using the versions or agent name your
instructor gives you:

- Preferred, one agent with two versions: set `FOUNDRY_AGENT_SNAPSHOT_VERSION` and
  `FOUNDRY_AGENT_NO_SNAPSHOT_VERSION`.
- Fallback, two agents: `FOUNDRY_AGENT_NO_SNAPSHOT_NAME=<comparator agent name>`.

Do not combine the modes. `.env.example` lists the optional settings and defaults.

Check access and the agent's deployment state. This and every later `uv run`
command is the same in bash and PowerShell.

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py preflight
```

**Check:** Preflight reports `PASS` and each configured agent is active.
When a snapshot comparator is set, it also confirms snapshots are enabled
on the primary target and disabled on the comparator target.

## 2. Establish a fresh-session baseline

**Before you run it:** Predict which milestone will be largest: response headers,
first visible text, or complete response.

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py baseline --samples 5
```

The runner creates one session per request and deletes it immediately after completion.

Look at your results:

1. What lifecycle types did the service report?
2. Is the largest platform stage also the largest part of client-visible latency?
3. How far apart are response headers, first text, and completion?
4. Is one outlier driving the P95?

> A fresh session is not guaranteed to be a cold start. Use the reported lifecycle type rather than inferring it from the request sequence.

**Check:** The run reports `PASS`, and you can name the largest milestone and
the lifecycle types your requests reported.

## 3. Reuse the session

The next scenario sends a fresh request and then a second request with the returned `agent_session_id`. It repeats this as paired trials.

**Before you run it:** Predict whether the reused request is faster, and in
which milestone.

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py sessions --samples 5
```

For each pair, the runner reports:

```text
reused request latency - fresh request latency
```

A negative delta means the reused request was faster for that metric.

Look at your results:

1. Which platform stages changed after session reuse?
2. Did the lifecycle type change?
3. Did TTFT improve by the same amount as total latency?
4. What variation remains after lifecycle work is reduced?

Session reuse preserves the hosted agent's sandbox lifecycle. It does **not** automatically add the previous prompt or answer to the next model request; each lab request contains an independent prompt.
The Lab 04 memory middleware still searches the caller's Foundry Memory scope
for each independent request, so remaining latency can include memory recall.

**Check:** You can point to the platform stages that changed between the fresh
and reused requests, and the ones that didn't.

## 4. Add prompt and token pressure

This scenario asks the same final question with and without a long block of repeated return-policy text. Each request uses a fresh session, and the short/long order alternates to reduce time-order bias.

**Before you run it:** Predict which signals the longer prompt changes: tokens,
first text, total time, or platform stages.

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py prompt-size --samples 5 --long-context-repeat 30
```

Look at your results:

1. Did reported input tokens increase?
2. Did first-text latency or total latency increase with the longer prompt?
3. Did platform lifecycle stages remain similar?
4. If latency moved without a token change, what layer would you investigate next?

This step prevents a common diagnosis error: blaming all hosted-agent latency on platform startup when the compared requests send very different prompts.

**Check:** Input tokens rose for the long prompt, and you can say whether
first-text and total latency rose with them.

## 5. Optional: Compare memory snapshots

Run this step only when either the no-snapshot agent or both version settings are
configured. Otherwise, read it and continue to step 6.

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py snapshots --samples 5
```

The runner alternates which target runs first in each pair. The primary target must
report snapshots enabled, and the comparator target must report snapshots disabled.
For a same-agent version comparison, the runner explicitly creates a session pinned
to each version. Session creation is included in headers, TTFT, and total latency and
is also reported separately as `session_create_ms`.

Memory snapshots are a preview, service-managed startup baseline for an agent
version's initialized process. Foundry can restore that baseline when it provisions
a new session instead of repeating reusable startup work. A snapshot is not a
checkpoint of an ongoing session, and it does not remove request-time model or tool
work.

Snapshot-enabled sessions currently do **not** preserve changes to `$HOME`, local
files, or process memory across idle suspension and resumption. Platform-managed
Responses conversation history is separate, but application state that must survive
must be stored externally and reloaded. Do not enable snapshots for a workload that
depends on ordinary hosted-session filesystem persistence. See
[Enable memory snapshots for hosted agents](https://learn.microsoft.com/azure/foundry/agents/how-to/use-hosted-agent-memory-snapshots)
and [Manage hosted agent sessions](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions).

Look at your results:

1. Did container readiness move more than model-facing TTFT?
2. Which lifecycle types appeared in each cohort?
3. Did snapshots remove all client-visible latency? Why should they not?
4. Are five samples sufficient to claim a production improvement?

Snapshots target initialization and restore behavior. They do not remove caller networking, platform preprocessing, prompt processing, model generation, or tool latency.

**Check:** You can say which stages moved between the two targets, and why five
samples aren't enough to claim a production improvement.

## 6. Diagnose a slow request

Run all configured scenarios:

```bash
uv run python hosted-agent-labs/07-latency/latency_lab.py all --samples 5
```

Choose one surprising row or paired delta. Make a diagnosis using at least:

1. one client-visible milestone;
2. one platform debug signal or lifecycle type;
3. input/output token evidence;
4. the request timestamp and a request ID when escalation is needed.

Use this map as a starting point, not as an automatic conclusion:

| Observation | Likely layer to inspect first | Evidence that would strengthen the hypothesis |
|---|---|---|
| Fresh is slower; reused removes readiness or infrastructure time | Session lifecycle or container initialization | Paired lifecycle type and stage changes across several trials |
| Long prompt increases tokens and TTFT while platform stages remain stable | Prompt processing or model work | Token delta with stable lifecycle cohorts |
| Preprocessing is high while container and token signals are stable | Hosted ingress or request preprocessing | Repeated header signal plus request IDs and timestamps |
| Container readiness dominates only without snapshots | Import, initialization, or restore path | Controlled snapshot A/B using the same immutable workload |
| Client TTFT rises but reported platform stages do not | Memory recall, network, streaming, model, tool, or unreported work | Caller-region test, inner tracing, memory/model/tool timings, and token usage |

**Check:** Your diagnosis cites at least one client milestone, one platform
signal, and the token evidence, and it names what evidence would confirm it.

## Read the saved evidence

Each scenario writes:

- a JSON evidence artifact with configuration fingerprints, request rows, cohort summaries, paired deltas, and cleanup status;
- a CSV with one request per row for notebooks or spreadsheet analysis.

The runner never writes raw session IDs or answer text to these artifacts. It stores
a SHA-256 session fingerprint, response/request IDs, endpoint host and fingerprint,
and token/timing metadata. Requests use Responses storage because checkpointed hosted
agents require it. Stored responses become part of the signed-in caller's conversation
history; other users cannot read or list that history. Use only the lab's test prompts.
Summaries and paired deltas use successful requests only; a run with any failed
request or cleanup is still marked as failed.

Reprint saved artifacts without invoking an agent:

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/07-latency/latency_lab.py report hosted-agent-labs/07-latency/results/*.json
    ```

=== "Windows (PowerShell)"

    ```powershell
    Get-ChildItem hosted-agent-labs/07-latency/results/*.json | ForEach-Object {
        uv run python hosted-agent-labs/07-latency/latency_lab.py report $_.FullName
    }
    ```

For a longer follow-up outside the workshop, increase `--samples` to 10 or 20 and repeat at different times. Keep the environment and workload fixed, retain raw rows, and label all results with date, region, configuration, and sample count.

## Cleanup

Every successful invocation that creates a session is registered for cleanup. The runner:

- deletes each session after its trial;
- retries transient deletion failures;
- attempts emergency cleanup after interruption;
- fails the artifact when any request or recorded cleanup fails.

If cleanup still reports `FAIL`, keep the JSON artifact, give it to your instructor, and don't treat that run as complete.

## If something goes wrong

| Symptom | Check |
|---|---|
| `401` or `403` | The local runner uses `DefaultAzureCredential`. Check [local credential selection](../01-hosted-agent/01-create-langgraph-agent/#use-your-azure-cli-sign-in-for-a-local-run), then confirm `Foundry User` on the project for the selected identity. |
| Agent inspection returns `404` | Verify the project endpoint and exact agent name |
| Agent is not active | Wait for your agent deployment to finish, then run preflight again |
| The agent reports that the caller user ID is missing | Use the checked-in Responses runner with [Azure CLI selected](../01-hosted-agent/01-create-langgraph-agent/#use-your-azure-cli-sign-in-for-a-local-run); the Lab 04 memory agent scopes recall to the authenticated caller. |
| Snapshot preflight fails | Confirm the primary has snapshots enabled and the comparator has them disabled |
| Invocation returns HTTP `400` mentioning checkpointing or `store=False` | Use the checked-in runner without overriding its request body. It sends `store=true` because checkpointed hosted agents require Responses storage |
| Debug fields are `N/A` | Confirm the request reached the hosted agent endpoint; retain request IDs because a region or service version may expose different diagnostics |
| Input tokens are `N/A` | Confirm the agent returns Responses usage in the completion event |
| Cleanup fails | Retain the artifact, stop creating new trials, and ask the instructor to reconcile the sessions |
| Results vary between runs | Compare lifecycle type, caller location, model/tool latency, service load, and sample count before drawing a conclusion |

## What you learned

A slow answer isn't one number. We split it into client milestones,
platform stages, and token use, then changed one thing at a time: the
session, the prompt size, and the snapshot setting. Memory recall remains part
of the workload. That turns "the agent is slow" into a hypothesis we can test
and, when needed, escalate with request IDs and timestamps.

Keep the limits in mind:

- Small-sample P95 values point to where to look. They aren't production SLO
  or SLA evidence.
- The runner measures end-to-end behavior from your computer, not one
  internal service component.
- A comparison that changes more than one thing describes a difference; it
  doesn't show its cause.

## Complete the lab

Lab 07 is complete when a model-backed scenario reports `PASS`, its session
cleanup succeeds, and you can defend one latency hypothesis with client,
platform, and token evidence. Keep the agent until you finish any optional
practice, then continue to **[Lab 08 - Clean up](../08-clean-up/)**.

## References

- [Hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)
- [Manage hosted agent sessions](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions)
- [Enable memory snapshots for hosted agents](https://learn.microsoft.com/azure/foundry/agents/how-to/use-hosted-agent-memory-snapshots)
- [Reduce startup latency for hosted agents](https://learn.microsoft.com/azure/foundry/agents/how-to/optimize-hosted-agent-latency)
- [Role-based access control for Microsoft Foundry](https://learn.microsoft.com/azure/foundry/concepts/rbac-foundry)

[Back to the workshop overview](../../)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 07. Use my deployed Lab 04
memory agent, root azd environment, and LAB_ID. Let me read each result
before you explain it, and help me diagnose from my own evidence. Ask before
running model-backed scenarios. Don't deploy or change agents, or raise the
sample count.
```

</details>
