# Lab 05 - Web chat experience

**Prerequisites:** [Setting up Foundry](../../getting-started/03-setting-up-foundry/)
and the prompt agent from [Lab 01](../01-prompt-agent/). Tools from
[Lab 02](../02-tools-and-skills/) make the conversation more interesting but
aren't required.

**About 30 minutes** · **Portal and your computer** · **No new Azure resources**

Your customers won't open the Foundry playground. They'll use a chat page. In
this lab, you'll put the same prompt agent in front of a browser two ways:

1. **Without code.** Foundry gives every agent a preview web app you can open
   and share with people in your organization.
2. **With the workshop web chat.** A small local app signs you in with Microsoft
   Entra ID, streams answers and tool calls, lets you pick an agent version,
   links each answer to its trace, and saves your feedback on that trace.

The web chat is the same app the hosted track uses in its Lab 06. It works
with prompt agents too; you only point it at a different agent name.

## What you'll build

The browser signs in with MSAL and requests a delegated Foundry access token.
It sends that token to a small local FastAPI service, which forwards it to your
agent's endpoint. Foundry checks that the signed-in user may call the agent.
The app has no service identity, client secret, or `az login` dependency at
runtime.

![Local web chat request flow: The learner signs in with Microsoft Entra ID and the browser obtains a delegated token. The browser sends the message and token to the local FastAPI service, which forwards them to Foundry. Foundry authorizes the user and streams the assistant's response and tool activity. The browser displays a trace ID and links to the agent's traces in the Foundry portal.](../../hosted-agent-labs/06-user-interface/images/web-chat-flow.svg)

A prompt agent talks to the app a little differently from a hosted agent:

| | Hosted agent | Prompt agent |
| --- | --- | --- |
| Conversation state | A Foundry session per conversation | No session. Each turn sends the previous response ID. |
| Version selection | Chosen when the session starts | Pinned on every request with an agent reference |
| Agent span in the trace | `invoke_agent` request | `invoke_agent <name>:<version>` dependency |

You don't need to change any code for this. The app reads each version's kind
from Foundry and picks the right request shape.

## Before you start

- Complete [Setting up Foundry](../../getting-started/03-setting-up-foundry/)
  with the normal setup. It creates the web chat's app registration.
- Know your prompt agent's name, for example `shopping-prompt-standard-1234`.
  You'll find it in **Build** > **Agents** in the
  [Foundry portal](https://ai.azure.com/nextgen).
- Use Python 3.14, `uv`, Node.js 22+, and npm from
  [Prerequisites](../../getting-started/01-prerequisites/).
- Sign in with an Entra account that can call the agent. Setup gives
  workshop learners the Foundry User role, which includes that permission.

## Part 1: Try the preview web app

Start with the version that needs no code at all.

1. Open your project in the [Foundry portal](https://ai.azure.com/nextgen) and go
   to **Build** > **Agents**. Select your prompt agent.
2. Note the version the agent uses by default. Unless you changed it, that's
   the latest version you saved.
3. Open **Publish** or the **Channels** tab, depending on your portal version,
   and find the **Preview web app** card. Select **Open web app**.
4. In the new tab, sign in if prompted and ask:

   ```text
   I want to return the hiking boots from order ORD-1002. They don't fit.
   ```

**Predict:** Will the preview use the version you're editing in the
playground, or the version the agent serves by default?

**Check:** The preview answers with a draft email to `return@test-store.com`,
the same way the playground did. It uses the agent's default version, so
unsaved playground changes don't appear.

Anyone you share the link with still needs permission to call the agent; the
link isn't a pass. If the preview shows `403`, your project may block public
network access, or your account may be missing the Foundry User role. Ask your
organizer before changing either.

The preview is the quickest way to put an agent in front of a colleague. It
doesn't let you choose a version, show tool calls, or link to traces. The
workshop web chat adds those.

## Part 2: Run the workshop web chat

### 1. Check the local app registration

The normal setup creates a single-tenant SPA registration with no client
secret. It saves its client ID, tenant ID, and origin in the `setup-foundry`
azd environment.

**Check:** From the repository root, confirm the client ID is set:

=== "macOS / Linux (bash)"

    ```bash
    client_id=$(azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry 2>/dev/null)
    if [ -n "$client_id" ]; then
      echo "WEBCHAT_CLIENT_ID: set"
    else
      echo "WEBCHAT_CLIENT_ID: missing"
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $clientId = azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry 2>$null
    if ($LASTEXITCODE -eq 0 -and $clientId) {
        'WEBCHAT_CLIENT_ID: set'
    } else {
        'WEBCHAT_CLIENT_ID: missing'
    }
    ```

If it's missing, follow
[Check the local app registration](../../hosted-agent-labs/06-user-interface/#1-check-the-local-app-registration)
in the hosted track. It covers the setup switch and administrator consent.

### 2. Point the app at your prompt agent

Write the app's `.env` file with your agent name. Replace
`shopping-prompt-standard-1234` with your own agent name. The commands write
non-secret settings to the ignored file and don't display them.

The hosted and prompt labs share this app and its `.env` file. If you go back to
the hosted track later, rerun hosted Lab 06 step 2 to switch the app back.

=== "macOS / Linux (bash)"

    ```bash
    agent_name=shopping-prompt-standard-1234
    webchat_origin=$(azd env get-value WEBCHAT_ORIGIN --cwd setup-foundry 2>/dev/null || true)
    webchat_origin=${webchat_origin:-http://localhost:5173}
    api_base_url='http://localhost:8000'
    case "$webchat_origin" in
      https://*) api_base_url='' ;;
    esac
    {
      printf 'FOUNDRY_PROJECT_ENDPOINT=%s\n' "$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry)"
      printf 'FOUNDRY_AGENT_NAME=%s\n' "$agent_name"
      printf 'WEBCHAT_ORIGIN=%s\n' "$webchat_origin"
      printf 'VITE_ENTRA_CLIENT_ID=%s\n' "$(azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry)"
      printf 'VITE_ENTRA_TENANT_ID=%s\n' "$(azd env get-value WEBCHAT_TENANT_ID --cwd setup-foundry)"
      printf 'VITE_FOUNDRY_SCOPE=https://ai.azure.com/.default\n'
      printf 'VITE_API_BASE_URL=%s\n' "$api_base_url"
      printf 'VITE_FOUNDRY_PORTAL_URL=https://ai.azure.com\n'
      printf 'VITE_FOUNDRY_PROJECT_ID=%s\n' "$(azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry)"
      printf 'VITE_FOUNDRY_AGENT_NAME=%s\n' "$agent_name"
    } > hosted-agent-labs/06-user-interface/.env
    printf 'Wrote web chat settings to .env; values were not displayed.\n'
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentName = 'shopping-prompt-standard-1234'
    $endpoint = azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry
    $clientId = azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry
    $tenantId = azd env get-value WEBCHAT_TENANT_ID --cwd setup-foundry
    $projectId = azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry
    $webchatOrigin = azd env get-value WEBCHAT_ORIGIN --cwd setup-foundry 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $webchatOrigin) { $webchatOrigin = 'http://localhost:5173' }
    $apiBaseUrl = if ($webchatOrigin -like 'https://*') { '' } else { 'http://localhost:8000' }
    @(
        "FOUNDRY_PROJECT_ENDPOINT=$endpoint"
        "FOUNDRY_AGENT_NAME=$agentName"
        "WEBCHAT_ORIGIN=$webchatOrigin"
        "VITE_ENTRA_CLIENT_ID=$clientId"
        "VITE_ENTRA_TENANT_ID=$tenantId"
        'VITE_FOUNDRY_SCOPE=https://ai.azure.com/.default'
        "VITE_API_BASE_URL=$apiBaseUrl"
        'VITE_FOUNDRY_PORTAL_URL=https://ai.azure.com'
        "VITE_FOUNDRY_PROJECT_ID=$projectId"
        "VITE_FOUNDRY_AGENT_NAME=$agentName"
    ) | Set-Content hosted-agent-labs/06-user-interface/.env
    'Wrote web chat settings to .env; values were not displayed.'
    ```

**Check:** The final message says the file was written. Don't print or commit
`.env`.

### 3. Install and start the app

Use two terminals from the repository root. If either install fails, see
[Package installation troubleshooting](../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/06-user-interface/backend/requirements.txt
    npm --prefix hosted-agent-labs/06-user-interface/frontend ci --ignore-scripts
    ```

    Terminal 1:

    ```bash
    cd hosted-agent-labs/06-user-interface/backend
    uv run uvicorn app:app --host 127.0.0.1 --port 8000
    ```

    Terminal 2:

    ```bash
    npm --prefix hosted-agent-labs/06-user-interface/frontend run dev
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv venv --python 3.14 --allow-existing
    uv pip install -r hosted-agent-labs/06-user-interface/backend/requirements.txt
    npm --prefix hosted-agent-labs/06-user-interface/frontend ci --ignore-scripts
    ```

    Terminal 1:

    ```powershell
    Set-Location hosted-agent-labs/06-user-interface/backend
    uv run uvicorn app:app --host 127.0.0.1 --port 8000
    ```

    Terminal 2:

    ```powershell
    npm --prefix hosted-agent-labs/06-user-interface/frontend run dev
    ```

Open `http://localhost:5173/` and sign in. Approve the consent prompt if one
appears. If your tenant requires HTTPS redirect URIs, follow
[Optional: Use HTTPS locally](../../hosted-agent-labs/06-user-interface/#optional-use-https-locally)
in the hosted lab, then come back.

**Check:** The **Agent version** list shows your prompt agent's versions.

### 4. Explore a conversation

Start a chat on the latest version and ask the return question from Part 1.

**Predict:** After the first answer, the hosted lab shows a session ID. What do
you expect to see here instead?

**Check:** The conversation details show a **Previous response ID** instead of
a session ID. Send a follow-up such as `Make the reason more polite.` The agent
remembers the order number because the app sends that ID with your next
message.

If you added tools in Lab 02, try these. Start a new chat for each so the tool
cards and trace IDs are easy to tell apart.

| Question | What to look for |
| --- | --- |
| How do I care for waterproof leather boots? | A **Web search** card. Expand it to see the query the agent sent. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | The January 31, 2027 deadline with a policy citation. If the agent uses the Toolbox, look for the **MCP · shopping-assistant-toolbox** badge. |
| Do you have the Archive Cotton Crew Tee in Ink, size M? | Inventory cards with an **MCP · inventory** or **OpenAPI** badge. With the Toolbox from Lab 02.5, an approval card appears first. |

When an approval card appears, read which tool the agent wants to call. Choose
**Decline** once and see how the agent responds, then ask again and choose
**Approve**. The app never approves for you.

Now pick an older version from **Agent version**. The app starts a new
conversation instead of switching the current one.

**Check:** Ask the same question on two versions. A version without tools
answers from instructions alone; a version with tools shows tool cards. Every
request names its version, so a prompt agent conversation stays on the version
you picked.

### 5. Find the trace

Select **Open Foundry portal traces** beside a trace ID. The link opens your
agent's traces for that day. Search for the trace ID to find this response.
Traces can take a few minutes to appear.

**Check:** In the trace, find the `invoke_agent <agent-name>:<version>` span and
confirm its version matches the one you picked. Under it, find the model call
and any tool spans, such as web search.

### 6. Annotate the response

Under a response with a trace ID, open **Annotate this response**. Choose
**Good** or **Bad**, add a tag such as **Task outcome**, write a short comment,
and select **Save annotation**.

The local API finds the agent span for that trace ID and writes your rating on
it as the signed-in user. Setup gave you the two monitoring roles this needs.
If the app says the trace isn't there yet, wait a minute and save again.

**Check:** Open the trace in the Foundry portal and select **Annotate**. Your
rating, tag, and comment appear in the annotation history after a few minutes.

### 7. Verify locally

In another terminal, confirm the local API responds and run its tests:

=== "macOS / Linux (bash)"

    ```bash
    curl --fail http://localhost:8000/api/health
    npm --prefix hosted-agent-labs/06-user-interface/frontend test
    cd hosted-agent-labs/06-user-interface/backend
    uv run python -m unittest discover -s tests
    ```

=== "Windows (PowerShell)"

    ```powershell
    Invoke-RestMethod http://localhost:8000/api/health
    npm --prefix hosted-agent-labs/06-user-interface/frontend test
    Set-Location hosted-agent-labs/06-user-interface/backend
    uv run python -m unittest discover -s tests
    ```

The tests include prompt-agent cases: a chat that pins its version without a
session, and an approval that needs no session.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| The version list shows hosted agent versions | The `.env` file still points at your hosted agent. Rerun step 2 with your prompt agent's name and restart both terminals. |
| `404` when listing versions | Check the agent name in **Build** > **Agents** and rerun step 2. Names are case-sensitive. |
| `403` when sending a message | Your account needs permission to call the agent. Ask your organizer to confirm your Foundry role. Don't add a key or client secret. |
| Sign-in fails with a redirect URI error | See the hosted lab's [troubleshooting table](../../hosted-agent-labs/06-user-interface/#troubleshooting). |

## What you learned

You shared your prompt agent two ways: a preview web app with no code, and a
local web chat that signs in as you. A prompt agent has no session, so the app
chains turns with the previous response ID and names the version on every
request. Each answer links to a trace where you can check that version and
leave your feedback.

## Teach-back

1. What does a person need, besides the preview link, to chat with your agent?
2. How does the web chat keep a prompt agent conversation going without a
   session?
3. Why does a prompt agent conversation stay on the version you picked, and
   where do you confirm that in the trace?

## Cost and cleanup

The preview web app and local app have no hosting charge. Each message calls
your agent and any tools it uses, as in earlier labs. Stop both terminals when
you finish. Keep the app registration; it's part of shared setup.

## References

- [Hosted track web chat lab](../../hosted-agent-labs/06-user-interface/) for
  HTTPS setup, consent, and more on annotations
- [Security in this workshop](../04-security-and-governance/01-security-in-this-workshop/)
  for who can call the agent

[Next: Lab 06 - Clean up](../06-clean-up/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through prompt-agent-labs/05-user-interface.
Ask me for my prompt agent name. Let me open the preview web app, sign in,
consent, approve tools, and annotate a trace myself. Stop if an administrator
is needed. Never display .env values or tokens.
```

</details>
