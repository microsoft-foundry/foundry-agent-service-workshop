# Lab 01.2 - Host the agent in Foundry

**Parent:** [Lab 01 - Build and host your first agent](../).

**Prerequisite:** [Build a LangGraph agent](../01-create-langgraph-agent/).

**About 30 minutes** · **Deploys a hosted agent** · **Uses billable hosting and model usage**

In Lab 01.1, we ran the shopping assistant and tested it on our own computer.
That was enough to show the agent can handle a return conversation. It isn't
enough to put it in front of customers. The agent runs only while our terminal
is open, it talks to one person at a time, and it forgets the conversation as
soon as we close it.

Customers need an assistant that's always available, handles many of them at
once, and keeps each customer's conversation and orders away from everyone
else's.

The usual next step is to pick somewhere to run the code: Azure Kubernetes
Service, Azure Container Apps, Azure Functions or any other hosting solution. 
Any of them can run a Python app, but an agent brings requirements of its own. 
Our assistant holds multi-turn conversations. Two customers asking about returns 
at the same time must never see each other's orders. 

Once we start planning for production, the questions pile up:

- Where do we store conversation history and the state of an unfinished return?
- How does the agent authenticate an user, and who controls its
  access to the order system?
- How do we screen harmful content, and confirm the assistant still follows the
  return policy after we change a prompt or a model?
- When a customer gets a wrong answer, can we see the model and tool calls that
  produced it?
- How do we scale for a busy weekend and ship a new version without cutting off
  conversations in progress?
- If another team wants to reuse our return tools, how do we share them and
  control who calls them?

None of this means LangGraph was the wrong choice. The graph does what we built
it to do. The real question is how much of the platform around it our team
wants to build and run ourselves.

[Microsoft Foundry hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)
give us an option purpose built for agentic workloads. We keep our LangGraph code and Foundry runs it in a
managed agent runtime, with conversation state, identity, and versioning built
in. In this lab we take the first step: we'll use the Lab 01.1 app with a small
hosting adapter, run it locally with `azd`, and deploy it to our Foundry
project. The rest of the workshop picks up the other questions: tracing and
evaluations in [Lab 02](../../02-observability-and-evals/), shared tools in
[Lab 03](../../03-tools-toolbox/), memory in
[Lab 04](../../04-memory/), and security and governance in
[Lab 05](../../05-security-and-governance/).

## Architecture

After deployment, we'll call the assistant from the Foundry Playground or the
`azd` CLI. The caller signs in with Microsoft Entra ID and sends a request to
the Responses endpoint. The agent runs in a VM-isolated session, with the
conversation history available for follow-up messages.

Foundry also creates an Entra identity for the agent when we deploy it. The
agent uses that identity to call the model.

<!-- Keep this image in sync with website/overrides/diagrams/hosted-agent.html. -->
![Hosted agent request flow: The customer signs in with Microsoft Entra ID, then sends a message and token to the Responses endpoint. The LangGraph graph calls the chat model using the agent's identity and runs lookup_order or create_return when needed. FoundryCheckpointSaver saves and restores graph state in Foundry State Store. The customer receives the reply.](../images/hosted-agent-flow.svg)

Before deploying, we'll run the same Responses server locally and test it
with the CLI.

## Pick a protocol

In Lab 01.1 we talked to the agent by typing into a terminal. Customers won't
have our terminal. They'll use the chat box on the store's website, and later
maybe Teams. Each of those sends an HTTP request to the agent, and both sides
have to agree on its shape: where the customer's message goes, how the answer
comes back, and how the agent knows a message continues yesterday's return.
That agreement is the protocol.

The protocol decides more than the URL. It decides who does the work:

- **Who keeps the conversation.** With one protocol, Foundry stores the
  conversation. With another, we build that store ourselves.
- **Who can call the agent.** If the agent speaks a standard API, the web team
  can call it with an OpenAI SDK they already use. If it speaks a custom
  format, we write and document a client for every caller.
- **Where the agent can show up.** Teams and Microsoft 365 send messages in
  their own format.

Hosted agents support these protocols:

| Protocol | What the caller sends | Who keeps conversation history | Typical use |
| --- | --- | --- | --- |
| Responses | An OpenAI Responses API request to `POST /responses` | Foundry stores the transcript. A graph with a checkpointer can use its saved state instead. | Chat assistants, multi-turn Q&A with tools, long-running background work |
| Invocations | Any JSON we define, to `POST /invocations` | Our code | Webhooks from systems like GitHub or Stripe, classification or extraction on structured data, custom UI streams such as AG-UI, voice over WebSocket |
| Activity | Teams and Microsoft 365 messages | Foundry, through Responses | Publishing to Teams or Microsoft 365. We don't implement it: Foundry translates between Activity and our Responses endpoint. |

Our shopping assistant is a chat. A customer writes "I want to return the
daypack from order ORD-1001", the assistant checks the order and the return
policy, and the customer answers, sometimes a day later. That's the
**Responses** protocol, and it's the only one we use in this lab:

- The first message starts a conversation. Follow-ups carry its ID, so the
  graph can pick up where it left off.
- Any OpenAI-compatible client can talk to the agent, including `azd ai agent
  invoke`, which we use to test it.
- If the store later wants the assistant in Teams, Foundry bridges Responses to
  Activity. The agent code stays the same.

A hosted agent can serve more than one protocol, so this choice isn't
permanent. If we later need to receive webhooks from the order system, we can
add an Invocations endpoint next to Responses.

## Working with azd

Now that we know how clients will talk to the agent, we need a way to run it,
send it requests, and deploy it to Foundry. The
[Azure Developer CLI (`azd`)](https://learn.microsoft.com/azure/developer/azure-developer-cli/overview)
is a command-line tool for developing and deploying applications to Azure.
Its [`azure.ai.agents` extension](https://learn.microsoft.com/azure/foundry/agents/how-to/install-cli-foundry-extensions)
adds the `azd ai agent` commands we'll use with Foundry.

First, `azd ai agent init` creates an `azure.yaml` configuration for our
existing code and connects it to our Foundry project. Then `azd ai agent run`
starts the Responses server locally, and `azd ai agent invoke --local` sends
it a customer message. Once we're happy with the result, `azd deploy` packages
the source and deploys the agent to Foundry.

We can use the same agent code and project configuration throughout, without
writing a client or preparing the deployment package ourselves. The agent
runs on our computer during the local test, but it still calls the model in
Foundry, so model usage charges may apply.

## Before you start

- Complete [Lab 01.1](../01-create-langgraph-agent/) and keep its Foundry
  project and chat model deployment.
- Sign in with `az login` and `azd auth login`. Install the
  [`azure.ai.agents` azd extension](https://learn.microsoft.com/azure/foundry/agents/how-to/install-cli-foundry-extensions)
  if it isn't already installed.
- You need **Foundry User** access to call the model and **Foundry Project
  Manager** access on the project to deploy hosted agent code. The workshop
  setup grants both on a project it creates. Ask an administrator to grant a
  missing role. Don't assign it yourself.

From the repository root, sign in to azd if needed. This command works on
both Windows and macOS:

```sh
azd auth login
```

## 1. Host your agent in Foundry Hosted Agents

The [`shopping-assistant`](shopping-assistant/) app in this lab uses the same
prompt, tools, and model client as Lab 01.1.
[`store_tools.py`](shopping-assistant/store_tools.py) hasn't changed.

To run the LangGraph app as a Foundry hosted agent without rewriting its graph
logic, [`requirements.txt`](shopping-assistant/requirements.txt) adds
[`langchain-azure-ai`](https://pypi.org/project/langchain-azure-ai/), the
LangChain integration package for Azure AI and Microsoft Foundry, with its
`[hosting]` extra:

```text
langchain-azure-ai[hosting]>=1.3.0,<2
```

The `[hosting]` extra installs the Foundry hosted-agent adapter dependencies
and provides the two classes from `langchain_azure_ai.agents.hosting` that
adapt the Lab 01.1 app for hosting:

- **`ResponsesHostServer`** replaces the terminal chat loop with a web server
  that speaks the Responses protocol and exposes Foundry's health check.
- **`FoundryCheckpointSaver`** replaces `MemorySaver` so graph state is saved
  in durable storage instead of disappearing when the process stops.

Here is how [`main.py`](shopping-assistant/main.py) changes from Lab 01.1:

```diff
- from dotenv import load_dotenv
- from langgraph.checkpoint.memory import MemorySaver
+ from langchain_azure_ai.agents.hosting import ResponsesHostServer, FoundryCheckpointSaver
  ...
+     checkpointer = FoundryCheckpointSaver()
      return create_agent(
          ...
-         checkpointer=MemorySaver(),
+         checkpointer=checkpointer,
      )
  ...
-     model_name = os.environ["MODEL_DEPLOYMENT_NAME"].strip()
+     model_name = os.environ["AZURE_AI_MODEL_DEPLOYMENT_NAME"].strip()
  ...
      graph = build_agent(model)
-     run_local_chat(graph)
+     ResponsesHostServer(graph).run()
```

In Lab 01.1, `MemorySaver` kept the conversation in memory, so it was lost
when you stopped the app. Here,
[`FoundryCheckpointSaver`](https://pypi.org/project/langchain-azure-ai/#user-content-persisting-graph-state)
saves the graph's checkpoints in Foundry State Store when the agent is hosted.
State Store is durable storage managed by Foundry, so the saved state isn't
lost when the agent process stops or restarts. Think of a checkpoint as a save
point: it records the graph's state so the next turn can continue the
conversation. When you run the app locally, the saver stores checkpoints in
files on your computer instead.

The checkpoint is the graph's state, not the chat transcript or long-term
memory. The Responses protocol handles the transcript; [Lab 04](../../04-memory/)
covers long-term memory.

`ResponsesHostServer` wraps your graph in a web server. It exposes the
`/responses` endpoint and the health check that Foundry uses to know the
agent is ready. When a request arrives, it turns the input into graph
messages, runs the graph, and sends back the reply. The same server runs on
your machine in step 3 and in Foundry in step 4, so what you test locally is
what gets deployed.

The two settings changes come from `azd`. It supplies
`FOUNDRY_PROJECT_ENDPOINT` and `AZURE_AI_MODEL_DEPLOYMENT_NAME` when it runs
or deploys the app, so `main.py` removes `.env`
loading.

## 2. Create the project configuration with azd

Run this from the **repository root**. The command reads the Foundry project
ID and model deployment created in Lab 00.3 from the `setup-foundry` azd
environment. It generates a random four-digit ID, uses it to name your agent,
and stores it in the root azd environment for later labs. If two learners
happen to get the same ID, run the command again to generate another one.

`LAB_ID` starts as a shell variable. The final `azd env set` command saves it
in the azd environment so later steps can read the same ID in a new terminal.

**Resuming this lab?** If the root `azure.yaml` already contains your agent,
keep that configuration and its existing `LAB_ID`. You don't need to rerun
`init` or create another environment to retry local startup or deployment.
Continue with the configuration check below.

=== "macOS / Linux (bash)"

    ```bash
    LAB_ID=$(python3 -c 'import secrets; print(secrets.randbelow(9000) + 1000)')
    project_id=$(azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry)
    model=$(azd env get-value FOUNDRY_MODEL --cwd setup-foundry)
    azd ai agent init \
      --src hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant \
      --deploy-mode code --runtime python_3_14 --entry-point main.py \
      --agent-name "shopping-assistant-$LAB_ID" --protocol responses \
      --project-id "$project_id" --model-deployment "$model"
    azd env set LAB_ID "$LAB_ID"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $LAB_ID = Get-Random -Minimum 1000 -Maximum 10000
    $projectId = azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry
    $model = azd env get-value FOUNDRY_MODEL --cwd setup-foundry
    azd ai agent init `
        --src hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant `
        --deploy-mode code --runtime python_3_14 --entry-point main.py `
        --agent-name "shopping-assistant-$LAB_ID" --protocol responses `
        --project-id $projectId --model-deployment $model
    azd env set LAB_ID "$LAB_ID"
    ```

The command passes the existing Foundry project and model deployment directly,
so you don't need to select them again. If azd asks for a project name, that's
the local azd project label for the root `azure.yaml`, not the Foundry project;
the Foundry project is selected by `--project-id`. Don't create a new Foundry
project or model deployment for this lab. We don't need to run `azd provision`.
The wizard writes `azure.yaml` at the repository root and creates an
`.agentignore` for source packaging.

Here's an example of the initialization experience. Choose **Remote build**
for dependency resolution and **Use an existing model deployment** if prompted.
Your agent name will use your own `LAB_ID`, and prompts may vary with the CLI
release.

![Example azd ai agent init terminal session showing the local project name, remote build dependency resolution, existing model deployment, and confirmation that the agent was added to azure.yaml.](images/agent-init.png)

Open the generated root `azure.yaml`. In the agent service, confirm that
`codeConfiguration` uses Python and `main.py`, and that `protocols`
contains only `responses`. This root file is the azd project configuration;
later labs can add services to it.

Check the local configuration from the repository root. This command works
in both PowerShell and Bash:

```sh
azd ai agent doctor --local-only
```

**Check:** There are no failed local checks. Remote checks are skipped here;
the agent doesn't need to be deployed yet.

## 3. Run and test the hosted app locally

On the store's website, a customer might ask, "What did I buy in order
ORD-1001?" The website sends the question to the agent's Responses endpoint.
The agent looks up the order and returns an answer for the website to display.

We'll try that exchange on our computer before deploying. We'll use
`azd ai agent run` to start the Responses server locally, then
`azd ai agent invoke` to send the question as the website would. The
`--no-client` option keeps Agent Inspector from opening; we'll send the
request from another terminal instead.

Open a terminal at the repository root and start the agent. `azd ai agent run`
creates and uses an app-specific virtual environment at
`hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant/.venv`,
separate from the repository-root `.venv` used in Lab 01.1.

> **Windows on Arm:** Before starting the local server, prepare and verify
> `shopping-assistant\.venv` with x64 Python 3.14 using
> [Windows on Arm local startup](#windows-on-arm-local-startup). Checking only
> the repository-root `.venv` doesn't verify the interpreter `azd ai agent run`
> uses.

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent run "$agent_name" --no-client
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent run $agentName --no-client
    ```

**Check:** Wait for the server's `Running on` message on port 8088, and leave
this terminal running.

> The local server doesn't require sign-in. Anyone who can reach port 8088
> can call the agent, and it uses your Azure credentials. Run it only on a
> trusted machine and network, and stop it with Ctrl+C when you're done.

In a second terminal at the repository root, send a Responses request:

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent invoke "$agent_name" --local --protocol responses "What did I buy in order ORD-1001, and how much did I pay?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent invoke $agentName --local --protocol responses "What did I buy in order ORD-1001, and how much did I pay?"
    ```

**Before you send it:** What should the local server return, and which tool
should the graph call?

**Check:** The response names the Trail Daypack and its $69 price. The
agent calls `lookup_order`; it doesn't create a return.

Stop the server with Ctrl+C.

## 4. Deploy to Foundry

The local test showed the website flow works, but only while your terminal is
open and only for you. Customers shop at any hour, many at once, and each one
expects their own conversation. Deploying moves the same code into Azure:
Foundry builds the container, runs it on managed compute, scales it with
demand, and gives the website a Responses endpoint protected by Microsoft
Entra ID. Each customer gets an isolated session, and you didn't write any
infrastructure code to get there.

Like any Azure service, the hosted agent and its model calls are billed while
they run. Keep the agent for the later labs; [Lab 08](../../08-clean-up/) covers cleanup at the end of the workshop.

From the repository root, deploy the agent:

The first source deployment can take several minutes while Foundry builds
the runtime and activates the version. `Agent version created; waiting for
activation` and repeated status polls are normal. Wait for deployment to
finish successfully before continuing; don't reinitialize the environment
while it is still running.

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    azd deploy "$agent_name"
    azd ai agent show "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    azd deploy $agentName
    azd ai agent show $agentName
    ```

`azd ai agent show` displays the agent's ID, name, version, status, and other
identifiers.

**Check:** Before you continue, confirm that the status is `active`.

In the [Foundry portal](https://ai.azure.com), open the project, select this
agent, and open its **Playground**.

**Before you send it:** Should the assistant create the return immediately, or
look up the order and ask you first?

Ask:

> I want to return the daypack from order ORD-1001. It is too small for my laptop, unused, and still has its tags.

The agent should look up the order, explain that it's eligible, and ask for
confirmation.

**Before you confirm:** Which tool should run after you say yes?

Reply:

> Yes, please create the return.

**Check:** It returns `RET-1001` and describes the return as prepared. The
tool returns a preview, so no return is submitted and no refund is issued.

![Shopping assistant looking up an order and creating return RET-1001 in the Foundry Playground](images/source-playground.png)

## 5. Call the deployed agent from the CLI

The Playground lets us try the assistant in Foundry. A store's website needs
to send requests to it instead. We can make those requests from the terminal
with `azd ai agent invoke`, just as we did in the local test. This time,
leave out `--local`: the requests go to the agent running in Azure, even
with our local server stopped.

From the repository root, ask about an order, then ask a follow-up. The first
command uses `--new-session --new-conversation` to start a fresh session
with empty conversation history. `--new-session` alone can reuse an earlier
Responses conversation. The second command uses neither flag: `azd` keeps
the session and conversation IDs so the follow-up retains context.

**Before you run it:** The second question doesn't include an order number.
How should the assistant know which item we're asking about?

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent invoke "$agent_name" --new-session --new-conversation "What did I buy in order ORD-1001?"
    azd ai agent invoke "$agent_name" "How much did I pay for it?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    azd ai agent invoke $agentName --new-session --new-conversation "What did I buy in order ORD-1001?"
    azd ai agent invoke $agentName "How much did I pay for it?"
    ```

**Check:** The first response names the Trail Daypack. The follow-up
returns its $69 price without asking for the order number again.

You call the agent with Foundry User, which can also change agents. People
and apps that only call the agent need just **Foundry Agent Consumer**, the
least-privilege role for invoking agent endpoints.

### Optional: Call the agent from Python (Responses API)

Real applications call the deployed agent through the OpenAI Responses API
rather than the CLI. `AIProjectClient.get_openai_client(agent_name=...)`
returns a standard OpenAI Python client pointed at the agent's dedicated
Responses endpoint and authenticated with Microsoft Entra ID through
`DefaultAzureCredential` — no API keys required:

```python
with (
    DefaultAzureCredential() as credential,
    AIProjectClient(endpoint=endpoint, credential=credential) as project,
    project.get_openai_client(agent_name=agent_name) as client,
):
    first = client.responses.create(
        input="What did I buy in order ORD-1001?",
    )
    print(f"Turn 1> {first.output_text}")

    session_id = (first.model_extra or {}).get("agent_session_id")
    extra_body = {"agent_session_id": session_id} if session_id else None
    follow_up = client.responses.create(
        input="How much did I pay for it?",
        previous_response_id=first.id,
        extra_body=extra_body,
    )
    print(f"Turn 2> {follow_up.output_text}")
```

Pass `previous_response_id` on follow-up turns to continue the conversation,
and pass `agent_session_id` in `extra_body` to stay on the same hosted
session. The supplied [`invoke_agent.py`](invoke_agent.py) runs this two-turn
exchange using the Python environment created in Lab 01.1 (no extra packages
needed):

=== "macOS / Linux (bash)"

    ```bash
    agent_name="shopping-assistant-$(azd env get-value LAB_ID)"
    FOUNDRY_PROJECT_ENDPOINT="$(azd env get-value FOUNDRY_PROJECT_ENDPOINT)" \
      uv run python hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/invoke_agent.py "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = "shopping-assistant-$(azd env get-value LAB_ID)"
    $env:FOUNDRY_PROJECT_ENDPOINT = azd env get-value FOUNDRY_PROJECT_ENDPOINT
    uv run python hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\invoke_agent.py $agentName
    ```

**Check:** Turn 1 names the Trail Daypack, and Turn 2 returns its $69 price
without repeating the order number. Later in the workshop,
[Lab 03.4](../../03-tools-toolbox/04-toolbox/) extends this same pattern in
[`approve.py`](../../03-tools-toolbox/04-toolbox/approve.py) to handle
human-in-the-loop tool approvals.

## Troubleshooting

### Windows on Arm local startup

`azd ai agent run` uses the app virtual environment at
`hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant\.venv`,
not the repository-root `.venv` from Lab 01.1. On Windows on Arm, if that app
environment uses Arm64 Python, installing `requirements.txt` can fail because
packages such as `tiktoken` and `cryptography` don't publish compatible Windows
Arm64 wheels.

Create (or replace an existing Arm64) app environment with x64 Python 3.14 from
the repository root in PowerShell, then verify its architecture before running
`azd ai agent run`. This leaves the repository-root `.venv` unchanged and keeps
wheel-only installs intact:

```powershell
$env:UV_PYTHON_ARCH = 'x86_64'
$venv = 'hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant\.venv'
uv venv --clear --python cpython-3.14-windows-x86_64 $venv
& "$venv\Scripts\python.exe" -c "import sys, sysconfig; print(sys.version, sysconfig.get_platform())"
```

With `$env:UV_PYTHON_ARCH = 'x86_64'` set in the same terminal,
`uv venv --clear --python 3.14 $venv` also selects x64 Python 3.14. Passing
`cpython-3.14-windows-x86_64` explicitly works even if the user-level
`UV_PYTHON_ARCH` variable from
[Prerequisites](../../../getting-started/01-prerequisites/#windows-on-arm) isn't
active in this terminal yet.

**Check:** The final command prints Python `3.14` and `win-amd64`.

Leave `$env:UV_PYTHON_ARCH = 'x86_64'` set in that terminal, then return to
[step 3](#3-run-and-test-the-hosted-app-locally) and run
`azd ai agent run $agentName --no-client`. To persist `UV_PYTHON_ARCH` for new
terminals, see [Windows on Arm](../../../getting-started/01-prerequisites/#windows-on-arm)
in Prerequisites.

### No deployed agent is recorded

If `azd ai agent show` reports that the agent name could not be resolved from
the azd environment before your first successful deployment, finish step 4
first. Likewise, the full `azd ai agent doctor` check reports an undeployed
agent until deployment succeeds. Keep the existing configuration rather
than generating a new `LAB_ID`.

## What you learned

You saw how a Responses host makes the shopping assistant available to
clients, then ran it locally, deployed it to Foundry, and continued a
conversation through the CLI. `azd` created the root project configuration,
which later labs can extend.

## References

- [Host LangGraph agents as Foundry hosted agents](https://learn.microsoft.com/azure/foundry/how-to/develop/langchain-hosted-agents)
- [Initialize a hosted agent project with azd](https://learn.microsoft.com/azure/foundry/agents/how-to/init-agent-project)
- [Hosted-agent runtime contract and protocols](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-contract)
- [Hosted-agent permissions](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agent-permissions)
- [Manage hosted agent sessions](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions?pivots=python)
- [Foundry Agent Service runtime components](https://learn.microsoft.com/azure/foundry/agents/concepts/runtime-components)

[Next: Observability and evaluation](../../02-observability-and-evals/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 01.2. Show me how the Lab 01.1
app was adapted to the Responses host, and let me run the azd commands from
the repository root. Don't change Lab 01.1, and ask before deploying.
```

</details>
