# Instructor guide - Hosted Agent latency deep dive

This guide prepares and facilitates the 60-minute Lab 07 experience. Learners should receive active agents and spend their time measuring and diagnosing, not provisioning infrastructure.

## Required environment

Provide:

| Resource | Required configuration |
|---|---|
| Foundry project | Reachable from the workshop network; participants have `Foundry User` at project scope for agent inspection, invocation, and session deletion |
| Primary Hosted Agent | The deployed Lab 04 shopping assistant; active, returns streaming text, uses Foundry Memory, and has `FoundryCheckpointSaver` |
| Snapshot comparator | Optional but recommended; preferably two immutable versions of the primary agent, identical except for the snapshot setting. A second matched agent is also supported |
| Model deployment | The same deployment for both comparison targets |
| Memory store | The Lab 04 store, with the same configuration for both comparison targets |
| Workload | Sample refund-guidance prompt; no external customer data or financial action |
| Participant machine | Python 3.14, `uv`, Azure CLI, and outbound HTTPS access |

For the snapshot A/B, prefer two versions of one agent and keep these values identical:

- immutable image digest and code;
- agent instructions and environment variables;
- model and tool configuration;
- memory-store configuration;
- CPU/memory allocation;
- project, region, network path, and identity;
- protocol version.

The harness verifies target status and snapshot flags. It cannot prove the remaining
configuration is identical, so retain the deployment manifests used for both targets.
Do not use a snapshot-enabled target when the workload depends on `$HOME`, local
files, or process memory surviving idle suspension and resumption.

## Capacity planning

Use one comparison target pair per small group when possible. If all attendees
share one pair:

- create a Cost Management budget and alert at the subscription or resource-group
  scope before the session; alerts notify but do not stop usage;
- stagger group starts by 15-30 seconds;
- keep the default at five samples;
- monitor model, agent-session, and regional capacity;
- account for one memory search per request and one post-reply memory update
  that calls the chat and embedding models; long-prompt trials pass their
  prompts through that update too;
- do not interpret a quota-limited cohort as a latency comparison;
- remind learners that repeated trials can update their own memory scope and
  affect later recall.

Run the full lab once from the workshop network before the event. Save the JSON artifacts as a fallback for the `report` command, but do not publish their latency as an attendee target.

## Instructor preflight

From the repository root, install the runner's dependencies and configure its
settings as described in the [lesson](README.md#1-configure-the-runner), then run:

```bash
az login
uv run python hosted-agent-labs/07-latency/latency_lab.py preflight
uv run python -m unittest discover -s hosted-agent-labs/07-latency/tests
```

If Ruff 0.17.3 or later is already available, also run `ruff format --check
hosted-agent-labs/07-latency` and `ruff check hosted-agent-labs/07-latency`.

For the optional snapshot comparison, configure the comparator name or matched
version pair in the lab's `.env` as described in the lesson.

Confirm:

1. all configured targets are active;
2. if comparing snapshots, the snapshot target reports `Snapshot=True`;
3. if comparing snapshots, the comparator target reports `Snapshot=False`;
4. a baseline run returns text, tokens, debug headers, and request IDs;
5. the resulting JSON reports `passed: true`;
6. cleanup has one successful record for every created session.

## Run of show

| Minute | Instructor action | Learner action | Teaching point |
|---:|---|---|---|
| 0-5 | Introduce the end-to-end path | Predict where latency can enter | Latency is a timeline, not one number |
| 5-10 | Explain headers, TTFT, completion, memory recall, and lifecycle type | Run preflight | Authentication is refreshed before timing |
| 10-20 | Start Exercise 1 | Run fresh baseline and inspect an outlier | Fresh does not necessarily mean cold |
| 20-30 | Start Exercise 2 | Compare paired fresh/reused rows | Session reuse isolates lifecycle, not chat history |
| 30-40 | Start Exercise 3 | Compare short/long prompts and tokens | Prompt consumption can change latency independently |
| 40-50 | Start step 5 | Compare snapshot on/off | Snapshots target initialization, not the whole request |
| 50-57 | Assign the diagnosis challenge | Defend one hypothesis using three signal types | Correlation needs multiple aligned signals |
| 57-60 | Debrief | State one supported and one unsupported conclusion | Small cohorts guide investigation; they do not prove an SLA |

## Questions to ask

### Baseline

- Which client milestone is closest to what a user experiences?
- Did all fresh sessions report the same lifecycle type?
- Where would blocking memory recall appear when the platform headers stay stable?
- What evidence would you retain if only one request was slow?

### Session reuse

- Which stage changed most within each pair?
- Why can total latency remain variable after readiness improves?
- What would be different if the second request also included conversation history?

### Prompt size

- Did token usage move in the direction predicted?
- If TTFT rose but platform stages stayed stable, which team or trace should you inspect next?
- Why is comparing requests with different prompt consumption not a clean platform-overhead test?

### Snapshots

- Is the effect concentrated in readiness or spread across the request?
- Did lifecycle types make the A/B easier or harder to interpret?
- What variables could still invalidate the comparison?

## Expected patterns, not target numbers

Do not give attendees a fixed latency target. Region, model, capacity, image initialization, network, and lifecycle selection can all change the result.

Reasonable patterns to discuss:

| Scenario | Pattern that may appear | Pattern that is not guaranteed |
|---|---|---|
| Fresh versus reused | Reuse may reduce infrastructure or readiness work | Every fresh request is cold |
| Short versus long prompt | Input tokens should increase; TTFT may rise | Latency grows linearly with characters |
| Snapshot off versus on | Snapshot may reduce initialization or readiness | Snapshot removes model, network, or tool latency |
| Repeated memory-enabled trials | Recall state and input tokens may evolve | Every request has an immutable application workload |
| Repeated identical trials | A central cluster plus some variation | Five samples define a production P95 |

If results contradict expectations, treat that as the lab's diagnosis exercise rather than forcing the data into the expected story.

## Fallback paths

| Failure | Fallback |
|---|---|
| Snapshot comparator is unavailable | Leave the comparator agent and version settings empty; `all` skips only the snapshot scenario |
| Live invocation is temporarily unavailable | Distribute a previously captured JSON artifact and use the lesson's `report` command |
| Debug headers are absent | Continue with client milestones and tokens; retain request IDs and explain the evidence gap |
| Token usage is absent | Continue with lifecycle and client timings; do not make a prompt-consumption claim |
| Workshop network is unstable | Compare within the same machine and time window; label the network limitation |
| Session cleanup fails | Stop new runs and reconcile sessions before continuing |

## Evidence handling

The runner does not write answer text or raw session IDs to its artifacts.
Checkpointed agents require Responses storage, so stored responses become part
of the signed-in caller's conversation history; other users cannot read or list
that history. Artifacts contain request/response identifiers, timestamps,
endpoint host/fingerprint, and performance metadata. Review those identifiers
before sharing artifacts outside the organization.

For a service investigation, collect:

- project resource information through the approved internal channel;
- exact UTC time range;
- agent name and version;
- region and caller location;
- immutable image digest and model deployment;
- JSON artifact and request IDs;
- whether the session was fresh or reused and its reported lifecycle type.

## Facilitator close

The desired learner conclusion is:

> First establish a controlled comparison, then use client milestones, lifecycle/debug headers, token consumption, and inner traces to locate the latency layer. Do not infer platform overhead from one end-to-end delta.
