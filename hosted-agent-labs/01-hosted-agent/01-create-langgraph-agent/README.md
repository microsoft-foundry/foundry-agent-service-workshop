# Lab 01.1 - Build a LangGraph agent

**Parent:** [Lab 01 - Your first hosted agent](../).

**About 25 minutes** · **Runs on your computer** · **No cloud deployment**

In this lab, we'll work with a supplied LangGraph shopping assistant that helps
customers work out what they need, answers questions about their orders, and
handles returns. A customer might ask what to look for in a laptop backpack,
check how much they paid for a previous purchase, or ask to send an item back.

The complete app is already in [`shopping-assistant/`](shopping-assistant/) —
you don't need to write it from scratch. First, we'll set up its Python
environment and configuration. Then we'll review how it connects to a model,
defines local Python tools to look up orders and prepare return requests, and
sets its instructions. Finally, we'll run it in the terminal and try shopping
advice, an order lookup, and a return to see when it answers on its own and
when it uses a tool.
In [Lab 01.2](../02-deploy-to-foundry-agents/), we'll deploy the assistant to
Foundry so other applications can use it.

## Architecture

In this lab, we'll focus on the developer experience of running and testing a
prototype agent on our computer. The terminal chat, LangGraph agent, and Python
tools all run locally. The agent calls a model deployed in Foundry, and the tools
use hardcoded sample orders. In
[Lab 03](../../03-tools-toolbox/), we'll explore more ways to give the
agent tools and knowledge.

<!-- Keep this image in sync with website/overrides/diagrams/local-agent.html. -->
![Local LangGraph request flow: You chat with the assistant in your terminal without signing in to an agent endpoint. The local graph sends model requests to a Foundry deployment using an Entra token from DefaultAzureCredential, runs local Python tools against hardcoded sample orders when needed, and keeps conversation checkpoints in MemorySaver until the app stops.](images/local-agent-flow.svg)

## Before you start

Complete the [Getting ready](../../../getting-started/) setup, then check that you have:

- Python and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- Sign in with `az login`.
- The Foundry project and chat model deployment from
  [Setting up Foundry](../../../getting-started/03-setting-up-foundry/).

We don't need to copy any values by hand. Setting up Foundry saved the project
endpoint and the chat deployment name in its azd environment, and step 1
copies them into `.env`. To see them in the
[Foundry portal](https://ai.azure.com), open our project: the endpoint is on
its home page, and the deployment is under **Build > Models**. New to the
portal? See
[Tour the Foundry portal](../../../getting-started/03-setting-up-foundry/#tour-the-foundry-portal).

## Step 1: Set up the app

The supplied app is in [`shopping-assistant/`](shopping-assistant/) (`main.py`
and `store_tools.py`). For a condensed runbook and troubleshooting reference,
see [Run and troubleshoot `main.py`](shopping-assistant/RUNNING-MAIN.md).
From the repository root, create the Python environment,
install its dependencies, and create `.env`. If we already created this `.venv`
or a configured `.env`, skip the matching creation step. Choose the commands
for our shell:

If an install fails, see
[Package installation troubleshooting](../../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    app=hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/shopping-assistant
    uv venv --python 3.14
    uv pip install -r "$app/requirements.txt"
    cp -n "$app/.env.example" "$app/.env"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $app = 'hosted-agent-labs\01-hosted-agent\01-create-langgraph-agent\shopping-assistant'
    uv venv --python 3.14
    uv pip install -r "$app\requirements.txt"
    if (-not (Test-Path "$app\.env")) { Copy-Item "$app\.env.example" "$app\.env" }
    ```

In the same terminal, copy the project endpoint and deployment name from the
Setting up Foundry environment into `.env`. These commands replace only those
two lines, and they don't print the values:

=== "macOS / Linux (bash)"

    ```bash
    endpoint=$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry) &&
    model=$(azd env get-value FOUNDRY_MODEL --cwd setup-foundry) &&
    { grep -v -E '^(FOUNDRY_PROJECT_ENDPOINT|MODEL_DEPLOYMENT_NAME)=' "$app/.env"
      printf 'FOUNDRY_PROJECT_ENDPOINT=%s\nMODEL_DEPLOYMENT_NAME=%s\n' "$endpoint" "$model"
    } > "$app/.env.tmp" && mv "$app/.env.tmp" "$app/.env" && echo "Settings written to .env" ||
    echo "Could not read settings from setup-foundry"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $endpoint = azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry
    if ($LASTEXITCODE -eq 0) { $model = azd env get-value FOUNDRY_MODEL --cwd setup-foundry }
    if ($LASTEXITCODE -eq 0) {
        $lines = @(Get-Content "$app\.env" | Where-Object { $_ -notmatch '^(FOUNDRY_PROJECT_ENDPOINT|MODEL_DEPLOYMENT_NAME)=' })
        $lines += "FOUNDRY_PROJECT_ENDPOINT=$endpoint", "MODEL_DEPLOYMENT_NAME=$model"
        Set-Content "$app\.env" $lines
        'Settings written to .env'
    } else { 'Could not read settings from setup-foundry' }
    ```

**Check:** The output ends with `Settings written to .env`. If it says
`Could not read settings from setup-foundry`, open `.env` and fill in the two
values from the Foundry portal instead: the project endpoint from the
project's home page, and the deployment name from **Build > Models**.


## Step 2: Connect the model

A large language model is the “brain” of our agent: it interprets a
customer's request and helps decide what to do next.

Because the agent runs in Python application code rather than a portal-only
configuration, it can connect to models outside Foundry too. Foundry also
offers model deployments from different providers. For this lab, the supplied
app uses a model deployed in our Foundry project.

LangGraph and LangChain are companion libraries from the same team. LangGraph
runs our agent as a graph and saves its state. LangChain provides the building
blocks we pass in: `ChatOpenAI` for the model, `@tool` for tools, and
`create_agent` to assemble the graph.

The full application is already in [`main.py`](shopping-assistant/main.py) —
you don't need to edit it in this step. Let's review how it configures the
model connection and passes it to the LangGraph agent.

The project endpoint and model deployment name come from `.env`.
`DefaultAzureCredential` tries an ordered chain to get a Microsoft Entra token;
we don't store an API key. On a developer machine it often reaches Azure CLI,
but environment and workload identity credentials, then managed identity, come
before Azure CLI. On an Azure VM with managed identity enabled, the script can
get a token as the VM instead of as the learner who ran `az login`. Neither of
these is the deployed Foundry agent's identity. See the [Azure Identity
credential chain](https://learn.microsoft.com/azure/developer/python/sdk/authentication/credential-chains).
`main.py` passes these settings to LangChain's `ChatOpenAI`:

```python
load_dotenv(Path(__file__).with_name(".env"))
endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip()
model_name = os.environ["MODEL_DEPLOYMENT_NAME"].strip()

with DefaultAzureCredential() as credential:
    with AIProjectClient(endpoint=endpoint, credential=credential) as project:
        with project.get_openai_client() as client:
            model = ChatOpenAI(
                model=model_name,
                use_responses_api=True,
                base_url=str(client.base_url),
                api_key=get_bearer_token_provider(
                    credential, "https://ai.azure.com/.default"
                ),
            )
```

`AIProjectClient` gives us the project's OpenAI-compatible endpoint.
`get_bearer_token_provider` returns a token-provider function rather than a
static secret. Whenever `ChatOpenAI` sends a request to the model, it calls
that function to get a fresh Microsoft Entra bearer token for the
`https://ai.azure.com/.default` scope using the signed-in identity from
`DefaultAzureCredential`. We pass it to `api_key` because that is the
parameter where the OpenAI client accepts either a static credential or a
token-provider function for the `Authorization: Bearer` header. No API key is
created or stored.

`use_responses_api=True` tells `ChatOpenAI` to call the model through OpenAI's
Responses API, which supports tool calls for this model.

To test only the Foundry model connection without LangGraph, tools, or a chat
loop, run [`call_model.py`](shopping-assistant/call_model.py). It loads the same
`.env` settings and sends one question: "What is the capital of France?"
In the same terminal used for step 1:

=== "macOS / Linux (bash)"

    ```bash
    uv run python "$app/call_model.py"
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python "$app\call_model.py"
    ```

**Check:** The output ends with an answer such as `answer: Paris`.

## Step 3: Give the agent tools

The model can offer general shopping advice, but it doesn't know this store's
orders or return rules. A tool lets the agent ask our application to run code
when it needs information or wants to perform an operation. These two tools
run locally; we'll connect to external services in
[Lab 03](../../03-tools-toolbox/).

The supplied [`store_tools.py`](shopping-assistant/store_tools.py) defines two
local Python tools for the agent: `lookup_order` to retrieve order details and
`create_return` to check eligibility and return a request result.

The store has three orders and a 30-day return window:

```python
_RETURN_WINDOW_DAYS = 30
_ORDERS: dict[str, _Order] = {
    "ORD-1001": {
        "item": "Trail Daypack",
        "variant": "Forest, 25L",
        "amount_paid": 69.0,
        "delivered_days_ago": 7,
    },
    "ORD-1002": {
        "item": "Summit Waterproof Hiking Boot",
        "variant": "Brown, size 9",
        "amount_paid": 119.0,
        "delivered_days_ago": 45,
    },
    "ORD-1003": {
        "item": "Archive Cotton Crew Tee",
        "variant": "Ink, size M",
        "amount_paid": 38.0,
        "delivered_days_ago": 12,
    },
}
```

`lookup_order` returns the item, variant, amount paid, and how long ago it arrived.
It also checks whether the order is still inside the return window:

```python
@tool
def lookup_order(order_id: str) -> dict[str, object]:
    """Look up an order and check whether it is within the return window."""
    order_id = order_id.strip().upper()
    order = _ORDERS.get(order_id)
    if order is None:
        return {"status": "not_found", "message": "Order not found. Check the order number."}
    return {
        "status": "found",
        "order_id": order_id,
        **order,
        "currency": "USD",
        "return_window_days": _RETURN_WINDOW_DAYS,
        "within_return_window": order["delivered_days_ago"] <= _RETURN_WINDOW_DAYS,
        "requires_unused_with_tags": True,
    }
```

The `@tool` decorator turns the function into a LangChain tool. The model
receives the tool's name, parameter schema, and docstring, so it can choose
`lookup_order` when it needs order details. When it does, the agent graph runs
the function and gives the result back to the model.

`create_return` checks the order, reason, and return policy before it returns a
result:

```python
@tool
def create_return(order_id: str, reason: str, unused_with_tags: bool) -> dict[str, object]:
    """Check eligibility and prepare a preview without saving or issuing a refund."""
    ...
    if order["delivered_days_ago"] > _RETURN_WINDOW_DAYS or not unused_with_tags:
        return {"status": "not_eligible", "message": "Returns require an unused item with tags within 30 days."}
    return {
        "status": "prepared",
        "return_id": f"RET-{order_id.removeprefix('ORD-')}",
        "order_id": order_id,
        "reason": reason.strip(),
        "refund_amount": order["amount_paid"],
        "currency": "USD",
        "request_saved": False,
        "refund_status": "not_issued",
    }
```

The eligibility check lives in code, so an ineligible order is rejected even
if the model calls the tool. The result is a preview: `status: "prepared"`,
`request_saved: False`, and `refund_status: "not_issued"` tell the model that
nothing was saved and no refund was issued, so it can describe the return
honestly.

## Step 4: Set the instructions and build the agent

`SYSTEM_PROMPT` in `main.py` gives our assistant its role, basic
communication boundaries, and a few directions for return requests. The
application provides its tools separately.

```python
SYSTEM_PROMPT = """You are shopping-assistant, a helpful shopping assistant.
Be clear and concise.
Do not request sensitive personal or payment information.
Do not claim to save a return or issue a refund.
For a return request with an order number, ask the customer to confirm it
in a separate reply before looking it up. If they do not have an order
number, help them locate it.
For a wrong-item report, ask what item arrived.
"""
```

The prompt guides the model, while the Python tools provide order details and
check return eligibility. The return tool prepares only a preview; it does
not save a request or issue a refund. A tool that saves a request or moves
money needs a check in code or an approval step;
[Lab 03.4](../../03-tools-toolbox/04-toolbox/) adds one.

LangChain's `create_agent` puts the model, tools, and prompt together into a
LangGraph graph:

```python
def build_agent(model: BaseChatModel) -> CompiledStateGraph:
    return create_agent(
        model=model,
        tools=[lookup_order, create_return],
        system_prompt=SYSTEM_PROMPT,
        name="shopping-assistant",
        checkpointer=MemorySaver(),
    )
```

The graph runs a loop. The model reads the conversation and either replies or
asks for a tool call. If it asks for a tool, the graph runs the Python function,
adds the result to the conversation, and calls the model again. The loop ends
when the model replies to the customer.

`MemorySaver` is LangGraph's checkpointer: it saves the graph's state, including
the messages and tool results, under a thread ID. The chat loop uses the same
thread ID for each message, so the agent can continue the conversation while
the app is running. This saver keeps checkpoints only in memory; stopping the
app clears them.

In [Lab 01.2](../02-deploy-to-foundry-agents/), we'll switch to
`FoundryCheckpointSaver`. It stores hosted-agent checkpoints in Foundry State
Store so the graph can resume across turns even if the agent process restarts.

For a quick experiment, first ask the backpack question in Step 5 and notice
the assistant's tone. Then stop the chat, add `Use a friendly, conversational
tone.` to `SYSTEM_PROMPT`, restart the chat, and ask the same question again.
The exact wording may vary; compare the tone.

## Step 5: Chat with a customer

Start a chat with the agent. This command works on both Windows and macOS:

```sh
uv run python "$app/main.py"
```

On an Azure VM, follow [Use your Azure CLI sign-in for a local run](#use-your-azure-cli-sign-in-for-a-local-run)
if you want the script to use your learner account.

### Help someone choose

Start with a shopping question:

> I'm looking for a backpack for commuting with a laptop. What should I consider when choosing one?

**Before we send it:** Does the agent need either of its tools to answer?

**Check:** The assistant offers advice about fit, comfort, and laptop
protection, or asks about our needs. It shouldn't need an order lookup or
a return request to answer this question.

### Answer a question about a purchase

Now ask:

> What did I buy in order ORD-1001, and how much did I pay?

**Before we send it:** Where will the agent get those details?

The chat prints tool calls and results alongside the assistant's replies:

```text
Tool call: lookup_order({"order_id": "ORD-1001"})
Tool result (lookup_order): {"status": "found", "order_id": "ORD-1001", "item": "Trail Daypack", ...}

Assistant: ...
```

**Check:** Look for a `lookup_order` call and compare its result with the
answer. If the assistant answers without a lookup, check whether its claims
are supported by the order record. It doesn't need `create_return` for this
question.

### Help with a return

Continue the conversation:

> That daypack is too small for my laptop. I'd like to return it. It's unused and still has its tags.

**Before we send it:** Does the agent already have the order details?
What do we expect it to do next?

**Check:** Notice whether it asks you to confirm the order number again.
Inspect any tool calls and results: a prepared return is only a preview, not
a submitted request.

If the assistant asks you to confirm the order number, reply:

> Yes, ORD-1001.

Continue the conversation based on its follow-up.

**Check:** If `create_return` is called, its result is a preview and does not
save a request or issue a refund.

## Step 6: Try a few more requests

Try a shopping follow-up:

> Would a padded laptop sleeve help protect my laptop inside a backpack?

**Check:** The assistant answers the question without creating another return
request.

Then try a few problems with orders and returns:

- **A late return:** "I want to return the hiking boots from ORD-1002." They were
  delivered 45 days ago.
- **An unknown order:** "Can I return order ORD-9999?"
- **A used item:** Restart the chat with ORD-1001, but say you've used the
  daypack and removed the tags.

The model may explain why a return isn't eligible without calling a tool. If it
does call `lookup_order`, look at that result before its reply. To check the
eligibility rule without relying on the model, exit the chat and run `uv run
python` from the app folder. This works in PowerShell and Terminal.

At the Python prompt, call `create_return` directly:

```python
from store_tools import create_return

create_return.invoke({
    "order_id": "ORD-1002",
    "reason": "Arrived too late",
    "unused_with_tags": True,
})
```

The result has `"status": "not_eligible"`. This call goes straight to the
tool, without asking the model to decide whether to use it. Try `ORD-9999` or
set `unused_with_tags` to `False` and compare the results. Type `exit()` to
leave the Python prompt.

## What's next

We've reviewed and tested the shopping assistant on our computer. In
[Lab 01.2](../02-deploy-to-foundry-agents/), we'll deploy it to Foundry and
try it in the Foundry Playground. Foundry provides an endpoint so other
applications can call the agent.

## If something fails

| Symptom | Check |
| --- | --- |
| Missing setting | Run the step 1 commands that copy settings into `.env` again, or edit `.env` beside `main.py`; don't paste its contents into chat. |
| Authentication or access error | First [select the intended credential](#use-your-azure-cli-sign-in-for-a-local-run). If token acquisition fails with Azure CLI selected, check your CLI sign-in. If Foundry rejects the request with `403`, check Foundry User access for the identity the script actually used. |
| Deployment not found | Check the project endpoint and model deployment name in `.env`. |
| On Intel macOS, `uv` reports no compatible wheel for `cryptography` | See [macOS on Intel](../../../getting-started/01-prerequisites/#macos-on-intel) and use a Linux or Windows environment. |
| On Windows on Arm, `uv` reports no compatible wheel for `cryptography` or `tiktoken` | Follow the [Windows on Arm setup](../../../getting-started/01-prerequisites/#windows-on-arm), including the steps for an existing virtual environment, then install the requirements again. |

### Use your Azure CLI sign-in for a local run

Complete `az login` with the intended learner account and the tenant that hosts
the Foundry project. Signing in again or selecting a different CLI subscription
doesn't change the credential order. A token can be acquired successfully and
still get a `403` from the service. That response doesn't make
`DefaultAzureCredential` fall back to another identity.

To select **only** Azure CLI, use `AZURE_TOKEN_CREDENTIALS=AzureCliCredential`
with the local Python command. The `dev` setting still allows other developer
credentials. For another lab, replace the `uv run python` line with that lab's
local command, including its arguments.

=== "macOS / Linux (bash)"

    ```bash
    AZURE_TOKEN_CREDENTIALS=AzureCliCredential uv run python "$app/main.py"
    ```

    The prefix only applies to this command and its child processes.

=== "Windows (PowerShell)"

    In a dedicated local-run terminal, after completing step 1:

    ```powershell
    $previousCredential = $env:AZURE_TOKEN_CREDENTIALS
    try {
        $env:AZURE_TOKEN_CREDENTIALS = 'AzureCliCredential'
        uv run python "$app/main.py"
    } finally {
        if ($null -eq $previousCredential) {
            Remove-Item Env:AZURE_TOKEN_CREDENTIALS
        } else {
            $env:AZURE_TOKEN_CREDENTIALS = $previousCredential
        }
    }
    ```

    The `finally` block removes this override or restores the previous value.
    Closing the dedicated terminal also discards its process-local changes.

Keep the override out of `.env`, `.env.example`, azd environment settings,
`azure.yaml`, Dockerfiles, and machine- or user-wide settings. Before deploying
from the same shell, make sure the local override is no longer active. The
deployed agent uses its own managed identity and doesn't need a CLI sign-in
inside the container. Selecting the CLI credential locally doesn't grant any
roles; don't grant roles to the VM as a workaround.

**Check:** On a VM with managed identity enabled, ask the backpack question with
the override active. Azure CLI is the only credential allowed for this run.
Record only `AzureCliCredential` and pass/fail (and, if needed, whether token
acquisition or service authorization failed). Don't share tokens, account
identifiers, or raw Azure Identity logs.

## References

- [Host LangGraph agents as Foundry hosted agents](https://learn.microsoft.com/en-us/azure/foundry/how-to/develop/langchain-hosted-agents)
- [Hosted-agent permissions](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agent-permissions)

[Next: Deploy to Foundry Agents](../02-deploy-to-foundry-agents/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 01.1. Show me the code for
each step and explain it, then let me run the commands and chat with the
agent myself. Ask before you create or change Azure resources.
```

</details>
