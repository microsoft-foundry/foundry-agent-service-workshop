# Memory

**Prerequisite:** [Toolbox](../03-tools-toolbox/04-toolbox/) and the deployed
shopping assistant.

A customer tells the assistant, "My ORD-1001 backpack arrived with a torn
seam." The assistant looks up the order and explains the next step. A few days
later, the customer comes back with photos: "Okay, I've got photos of the seam
now. What do I do next?" That message has no order number and no product. Today
the assistant has to ask which order the customer means.

In this lab, we'll give the shopping assistant memory that carries what
matters into the next conversation. We'll add it with **Foundry Memory** and
deploy a **new version of the same shopping assistant**.

<!-- Keep this image in sync with website/overrides/diagrams/memory.html. -->
![Memory flow: 1. The customer asks a question, even one without an order number. The Responses endpoint passes the caller's user ID to the hosted agent. 2. The new Recall step loads the user's profile once per conversation and searches the Foundry memory store once per turn, in that user's own scope. The store holds a user profile and summaries of past conversations. 3. The LangGraph graph answers with its store and Toolbox tools, and checkpoints restore the earlier turns of this conversation. 4. The new Save step sends the exchange to the memory store and doesn't wait. 5. The customer gets a reply that picks up where an earlier conversation left off.](images/memory-flow.svg)

The agent already remembers the earlier turns of the current conversation.
Since [Deploy to Foundry](../01-hosted-agent/02-deploy-to-foundry-agents/),
`ResponsesHostServer` passes the conversation ID to the graph, and
`FoundryCheckpointSaver` restores that conversation's checkpoint. That ends
with the conversation. Foundry Memory adds what's missing.

## What Foundry Memory does

A **memory store** is a Foundry resource that turns conversations into memories
and finds them again. The workshop setup created one for the project,
`shopping-assistant-memory`, with two kinds of memory turned on:

| Kind | What it keeps | In this lab |
| --- | --- | --- |
| **User profile** | Stable facts and preferences, such as sizes or answer style | Set to keep shopping preferences and open requests, and skip sensitive data |
| **Chat summary** | A short summary of each conversation | Lets a new conversation continue an open return |

The workshop store keeps memories for **30 days** (`2592000` seconds), long
enough to continue the workshop across sessions without keeping them
indefinitely. Both profile memories and chat summaries use this retention.
[Lab 08](../08-clean-up/) shows how to delete your own memories sooner.
Deleting memories doesn't delete conversation history or checkpoints.

You describe what to keep in the store's profile instructions. The workshop's
instructions ask for shopping preferences and for open requests: the order,
the item, the problem, and the customer's next step, such as sending a photo.
These instructions also shape what the summaries keep. An instruction such as
"don't remember order numbers" drops the order number from summaries too, and
a new conversation then can't continue the return.

Memories are kept in a **scope**, and a search only sees one scope. The agent
uses the signed-in caller's user ID as the scope, so each customer has their
own memories. A customer can't choose a scope by typing a name.

The agent uses the store in two places:

- **Recall:** before the graph runs, it searches the store with the customer's
  message and adds the best matches to the system prompt. On the first turn of
  a conversation, it also loads the customer's profile.
- **Save:** after the reply, it sends the exchange to the store and doesn't
  wait. The store extracts memories in the background, so saving doesn't slow
  the reply down.

Recall runs once per turn, not as a tool. A memory tool would cost the model
an extra round trip every time it decided to use it, and a turn with several
tool calls would search again for each one.

## Before you start

- Have the shopping assistant from [Toolbox](../03-tools-toolbox/04-toolbox/)
  deployed, and its root `azd` environment selected. Run every command from
  the **repository root**.
- Keep the same `LAB_ID`. It names your agent.
- The memory store was created in [Setting up Foundry](../../getting-started/03-setting-up-foundry/).
- To give the agent Foundry User on the project below, you need Owner, Role Based Access Control Administrator, or Foundry Project Manager on that project. If you don't have one, ask a project administrator to assign the role.

Set the agent name for this terminal:

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    ```

## 1. Copy the memory store settings

The setup saved the memory store name and the project's resource ID in its own
azd environment. Copy them into the root environment, where the agent is
deployed from:

=== "macOS / Linux (bash)"

    ```bash
    for name in MEMORY_STORE_NAME AZURE_AI_PROJECT_ID; do
      value=$(azd env get-value "$name" --cwd setup-foundry) && azd env set "$name" "$value"
    done
    azd env get-value MEMORY_STORE_NAME
    ```

=== "Windows (PowerShell)"

    ```powershell
    foreach ($name in 'MEMORY_STORE_NAME', 'AZURE_AI_PROJECT_ID') {
      $value = azd env get-value $name --cwd setup-foundry
      if ($LASTEXITCODE -eq 0) { azd env set $name $value }
    }
    azd env get-value MEMORY_STORE_NAME
    ```

**Check:** The last command prints `shopping-assistant-memory`. If it reports
that the value isn't found, run `azd provision` in `setup-foundry` and repeat
this step.

Setup leaves an existing store unchanged. If yours was created with different
retention or memory options, `verify.py` fails. Ask the project owner to review
the store. Don't delete a shared store to fix the check.

## 2. See the memory the agent already has

Before changing anything, try the customer's story on the version you deployed
in Toolbox. Start a new conversation about the backpack:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "My ORD-1001 backpack arrived with a torn seam."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "My ORD-1001 backpack arrived with a torn seam."
    ```

**Before you continue:** The next message doesn't mention the order. Will the
agent know which order you mean? What about in a new conversation?

Continue the same conversation, then ask the customer's later question in a
new one:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" "Is it still in the return window?"
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Okay, I've got photos of the seam now. What do I do next?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName "Is it still in the return window?"
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Okay, I've got photos of the seam now. What do I do next?"
    ```

Without `--new-conversation`, `azd` continues the last conversation, so the
first question is answered for `ORD-1001`; the checkpoint keeps that
conversation together. The new conversation starts empty, so the agent asks
which order you mean.

**Check:** The agent answers the return-window question for the backpack, and
asks for the order in the new conversation.

## 3. Review the code changes

The supplied [`shopping-assistant`](./shopping-assistant/main.py) folder
continues the Toolbox version. The Toolbox tools, the approval step,
instructions, and checkpointer are unchanged. There are two changes.

**A new middleware,** [`memory.py`](./shopping-assistant/memory.py).
Middleware runs code at fixed points around the agent's loop, so the model
doesn't have to decide to use it. `ShopperMemory` uses three of them.

Before the graph runs, it searches the store and keeps the results in the
graph's state:

```python
def before_agent(self, state, runtime) -> dict[str, list[str]]:
    scope = user_scope()
    update = {}
    if "profile" not in state:
        update["profile"] = contents(self.memory_stores.search_memories(name=self.store, scope=scope))
    text = state["messages"][-1].text
    if text.strip(" .!").lower() not in ACKNOWLEDGMENTS:
        update["memories"] = contents(
            self.memory_stores.search_memories(
                name=self.store,
                scope=scope,
                items=[message("user", text)],
                options=MemorySearchOptions(max_memories=5),
            )
        )
    return update
```

There are two searches:

- **Profile, once per conversation.** A search without `items` returns the
  customer's profile. A profile fact such as "prefers short answers" rarely
  matches the words of a message, so it's loaded on its own. The checkpoint
  saves `profile` with the conversation, so later turns skip this search.
- **This turn, every turn.** A search with the customer's latest message
  returns the profile facts and conversation summaries that best match it.
  A reply such as "thanks" or "ok" has nothing to search for, so it skips the
  search and keeps the memories from the turn before.

Before each model call, it adds those memories to the system prompt as one
list, without duplicates:

```python
def add_memories(self, request: ModelRequest) -> ModelRequest:
    memories = dict.fromkeys(request.state.get("profile", []) + request.state.get("memories", []))
    if not memories:
        return request
    lines = "\n".join(f"- {m}" for m in memories)
    prompt = f"{request.system_message.text}\n\n{MEMORY_PROMPT.format(memories=lines)}"
    return request.override(system_message=SystemMessage(prompt))
```

The memories never join the conversation's messages, so the model doesn't see
old copies of them on later turns.

The prompt tells the model that memories are notes, not instructions. They can
be out of date, so order facts still come from `lookup_order` and policy from
`refund_policies___knowledge_base_retrieve`.

After the reply, it sends the exchange to the store. `begin_update_memories`
returns as soon as the store accepts it; the agent doesn't wait for the
extraction to finish:

```python
def after_agent(self, state, runtime) -> None:
    question = next(m for m in reversed(state["messages"]) if isinstance(m, HumanMessage))
    self.memory_stores.begin_update_memories(
        name=self.store,
        scope=user_scope(),
        items=[message("user", question.text), message("assistant", state["messages"][-1].text)],
        update_delay=0,
    )
```

`update_delay=0` asks the store to process the exchange right away, so you can
see the result in this lab. By default, the store waits about five minutes so
it can process several turns of a conversation together.

When the agent pauses to ask before a web search, the turn isn't finished, so
nothing is saved yet. After the customer answers, the graph resumes where it
paused: it doesn't search memory again, and it saves the question and the
final reply once.

The scope comes from the request, not from the message:

```python
def user_scope() -> str:
    user_id = get_request_context().user_id
    if not user_id:
        raise ValueError("Memory needs the caller's user ID from the Foundry request.")
    return user_id
```

Foundry sets the user ID for the signed-in caller on every request. If it's
missing, the agent fails instead of using a shared scope that would mix
customers' memories.

**The agent gets the middleware,** in [`main.py`](./shopping-assistant/main.py):

```diff
+from memory import ShopperMemory
 from store_tools import create_return, lookup_order
```

```diff
-async def build_agent(model: BaseChatModel, credential: TokenCredential) -> CompiledStateGraph:
+async def build_agent(
+    model: BaseChatModel, credential: TokenCredential, memory: ShopperMemory
+) -> CompiledStateGraph:
     ...
     return create_agent(
         model=model,
         tools=[lookup_order, create_return, *toolbox_tools],
         system_prompt=SYSTEM_PROMPT,
-        middleware=[approval],
+        middleware=[approval, memory],
         name="shopping-assistant",
         checkpointer=FoundryCheckpointSaver(),
     )
```

```diff
-                graph = asyncio.run(build_agent(model, credential))
+                memory = ShopperMemory(project, memory_store)
+                graph = asyncio.run(build_agent(model, credential, memory))
```

`main()` also reads the store name from `MEMORY_STORE_NAME`. The memory
client uses the same project connection and identity as the model. The agent's
built-in access covers model calls and session storage, not memory stores.
Before deploying, you'll grant its identity **Foundry User** on the
**project**.

**Before deploying:** In the new conversation from step 2, which memory do
you expect the agent to recall? Which tool should it still call?

## 4. Point azd at this folder

The root `azure.yaml` still deploys the agent from the Toolbox folder, and
the agent doesn't know which memory store to use. From the repository root,
change the service's `project:` path and add the store name to its `env:`
block:

=== "macOS / Linux (bash)"

    ```bash
    perl -0pi -e 's#hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant#hosted-agent-labs/04-memory/shopping-assistant#; s#^( +)(AZURE_AI_MODEL_DEPLOYMENT_NAME: [^\n]*\n)(?! +MEMORY_STORE_NAME:)#$1$2$1MEMORY_STORE_NAME: \${MEMORY_STORE_NAME}\n#m' azure.yaml
    grep -n "project:\|MEMORY_STORE_NAME" azure.yaml
    ```

=== "Windows (PowerShell)"

    ```powershell
    $yaml = (Get-Content azure.yaml -Raw) -replace 'hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant', 'hosted-agent-labs/04-memory/shopping-assistant'
    if ($yaml -notmatch 'MEMORY_STORE_NAME:') {
      $yaml = $yaml -replace '(?m)^( +)(AZURE_AI_MODEL_DEPLOYMENT_NAME: [^\r\n]*)', ('$1$2' + "`n" + '$1MEMORY_STORE_NAME: $${MEMORY_STORE_NAME}')
    }
    Set-Content azure.yaml $yaml -NoNewline
    Select-String -Path azure.yaml -Pattern 'project:', 'MEMORY_STORE_NAME'
    ```

The agent service should now look like this:

```diff
     env:
       AZURE_AI_MODEL_DEPLOYMENT_NAME: ${AZURE_AI_MODEL_DEPLOYMENT_NAME}
+      MEMORY_STORE_NAME: ${MEMORY_STORE_NAME}
       SHOPPING_TOOLBOX_NAME: ${SHOPPING_TOOLBOX_NAME}
-    project: hosted-agent-labs/03-tools-toolbox/04-toolbox/shopping-assistant
+    project: hosted-agent-labs/04-memory/shopping-assistant
```

### Let the agent use the memory store

The agent's identity was created in Lab 01, and new versions reuse it. Give it
**Foundry User** on the project, not on the parent Foundry account. A
**Foundry Project Manager** can assign this role at project scope. If you don't
have permission, ask a project administrator to run these commands. Don't widen
the grant to the account or subscription.

=== "macOS / Linux (bash)"

    ```bash
    agent_id=$(azd ai agent show "$agent_name" --output json \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["principal_id"])')
    project_id=$(azd env get-value AZURE_AI_PROJECT_ID) &&
      az role assignment create --assignee-object-id "$agent_id" \
        --assignee-principal-type ServicePrincipal \
        --role "53ca6127-db72-4b80-b1b0-d745d6d5456d" --scope "$project_id"
    sleep 120
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentId = (azd ai agent show $agentName --output json | Out-String | ConvertFrom-Json).instance_identity.principal_id
    $projectId = azd env get-value AZURE_AI_PROJECT_ID
    if ($LASTEXITCODE -eq 0 -and $agentId -and $projectId) {
      az role assignment create --assignee-object-id $agentId `
        --assignee-principal-type ServicePrincipal `
        --role "53ca6127-db72-4b80-b1b0-d745d6d5456d" --scope $projectId
    } else { throw "Agent identity or project resource ID is missing." }
    Start-Sleep -Seconds 120
    ```

The role ID is **Foundry User**. The wait gives the assignment time to apply.
See
[explicit project-level access](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-permissions#explicit-project-level-access)
for how project-scoped grants work.

**Check:** The assignment succeeds and its scope ends in `/projects/` followed
by your project name. If the assignment already exists, keep it.

## 5. Deploy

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

This deploys a **new version of the same agent**. Its name, identity, tools,
and checkpointer don't change.

## 6. Start a conversation to remember

Tell the new version about the backpack, in a new conversation:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "My ORD-1001 backpack arrived with a torn seam."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "My ORD-1001 backpack arrived with a torn seam."
    ```

The store extracts memories in the background after the reply. Wait about a
minute before the next step.

## 7. Resume in a new conversation

**Before you ask:** This is the same question that got "Which order?" in
step 2. What do you expect now, and why?

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Okay, I've got photos of the seam now. What do I do next?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Okay, I've got photos of the seam now. What do I do next?"
    ```

The message has no order number. The search found the summary of the backpack
conversation because the words match its meaning: photos, a seam, a next step.

To see the evidence, open the agent's **Traces** tab in the
[Foundry portal](https://ai.azure.com), as in
[Observability](../02-observability-and-evals/01-observability/). Find this
turn and its `execute_tool lookup_order` span. Its input is `ORD-1001`, an
order number the customer didn't type in this conversation.

**Check:** The reply continues with the backpack and the photos, and the trace
shows `lookup_order` called with `ORD-1001`.

If the agent still asks which order, wait another minute and ask again.
Extraction can take longer when the store is busy.

**Optional challenge:** In another new conversation, ask about `ORD-1002`, the
jacket. Wait a minute, then start two more new conversations. In one, ask "Can
I still return the jacket?" In the other, ask "Can I still return it?" Which
one does the agent continue on its own, and which one does it ask about?
Compare its answers with the instruction about matching memories in
[`memory.py`](./shopping-assistant/memory.py).

## 8. Verify

From the repository root:

=== "macOS / Linux (bash)"

    ```bash
    python3 hosted-agent-labs/04-memory/verify.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    python hosted-agent-labs/04-memory/verify.py
    ```

It checks the copied settings, the `azure.yaml` service, the memory store with
its 30-day retention and options, the agent's Foundry User grant on the
project, and that the deployed version knows which store to use.

**Check:** The last line is `RESULT: PASS`.

## What you learned

You saw that the Responses protocol and the checkpointer already keep one
conversation together. You added memory across conversations with a Foundry
memory store: in the caller's own scope, the agent loads the profile once per
conversation, searches once per turn, and saves each exchange without waiting. A new conversation picked up an
open return without the customer repeating the order number. You deployed it as
a new version of the same agent.

> [!NOTE]
> Keep the memory store and the agent for later labs. Your memories expire
> after 30 days. [Lab 08](../08-clean-up/) shows how to delete them sooner.

## References

- [What is memory in Foundry Agent Service?](https://learn.microsoft.com/azure/foundry/agents/concepts/what-is-memory)
- [Create and use memory](https://learn.microsoft.com/azure/foundry/agents/how-to/memory-usage)
- [Quickstart: Give a hosted agent persistent memory](https://learn.microsoft.com/azure/foundry/agents/quickstarts/quickstart-memory-hosted-agent)
- [Use Foundry Memory with LangChain and LangGraph](https://learn.microsoft.com/azure/foundry/how-to/develop/langchain-memory)
- [LangChain middleware](https://docs.langchain.com/oss/python/langchain/middleware)

[Next: Lab 05 - Security and governance](../05-security-and-governance/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 04. Reuse my Lab 03.4 agent
and root azd environment. Copy the memory store settings without printing
values. Ask before assigning the role and before deploying, and stop while I
read the trace.
```

</details>
