# Lab 06 - Web chat experience

**Prerequisites:** [Setting up Foundry](../../getting-started/03-setting-up-foundry/)
and a deployed shopping assistant from [Lab 01](../01-hosted-agent/) or later.

**About 30 minutes** · **Runs on your computer** · **No new Azure resources**

So far, you've talked to the shopping assistant from the terminal and the
Foundry portal. Customers won't. In this lab, you'll give the same assistant a
local web chat: sign in with Microsoft Entra ID, watch answers and tool calls
stream in, pick which agent version to talk to, jump from any answer to its
trace in Foundry, and annotate the answer with the same feedback you'd give in
the portal.

This lab stands on its own. It works with any deployed version of
`shopping-assistant-<LAB_ID>`, so you can do it right after Lab 01 or at the
end. The more labs you've done, the more tools you'll see the assistant use.

The same app also works with prompt agents. The prompt track's
[Lab 05](../../prompt-agent-labs/05-user-interface/) points it at a prompt agent
instead.

## What you'll build

The browser signs in with MSAL and requests a delegated Foundry access token.
It sends that token to a small local FastAPI service, which forwards it to the
Foundry endpoint. Foundry authorizes the signed-in user. The app has no service
identity, client secret, or `az login` dependency at runtime.

<!-- Keep this image in sync with website/overrides/diagrams/web-chat.html. -->
![Local web chat request flow: The learner signs in with Microsoft Entra ID and the browser obtains a delegated token. The browser sends the message and token to the local FastAPI service, which forwards them to Foundry. Foundry authorizes the user and streams the assistant's response and tool activity. The browser displays a trace ID and links to the agent's traces in the Foundry portal.](images/web-chat-flow.svg)

The browser keeps the access token in the MSAL session cache, not in `.env`;
the local API neither logs nor persists tokens. A signed-in user still needs
permission to invoke the agent, and the Entra application needs consent for
its delegated permissions: Foundry's `user_impersonation` to call the agent,
plus Log Analytics `Data.Read` and Azure Monitor `AMA.Ingest` to annotate
traces. Tenant policy may require an administrator to grant consent.

## Before you start

- Complete [Setting up Foundry](../../getting-started/03-setting-up-foundry/)
  and deploy the shopping assistant in [Lab 01](../01-hosted-agent/) or later.
  Keep the same root azd environment and learner-unique `LAB_ID`.
- Use Python 3.14, `uv`, Node.js 22+, and npm from
  [Prerequisites](../../getting-started/01-prerequisites/).
- Sign in to the web chat with an Entra account that can invoke the agent.
  The normal setup creates the app registration; your tenant may require
  an administrator to approve its delegated permission.

## 1. Check the local app registration

The normal setup in [Setting up Foundry](../../getting-started/03-setting-up-foundry/)
creates a single-tenant SPA registration with the
`http://localhost:5173/` redirect URI by default (or `https://localhost:5173/`
if you set `WORKSHOP_WEBCHAT_ORIGIN=https://localhost:5173`), Foundry's
delegated `user_impersonation` permission, delegated Log Analytics and Azure
Monitor permissions for trace annotations, and no client secret. It does not
create a web-hosting resource. Its non-secret client ID, tenant ID, and origin
are saved in the `setup-foundry` azd environment as `WEBCHAT_CLIENT_ID`,
`WEBCHAT_TENANT_ID`, and `WEBCHAT_ORIGIN`.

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

If the value is missing in the normal setup, run
`azd -C setup-foundry env set WORKSHOP_DEPLOY_WEBCHAT_AUTH true`, then
`azd -C setup-foundry up`, and review the setup plan before you approve it. If
you cannot register applications in the tenant, ask an administrator to run
the approved setup or grant the required registration permission. The advanced
setup path does not create this registration; use the normal setup for this lab.

### Configure Foundry access

Setup configures the permission but doesn't grant consent. When you sign in,
approve the consent prompt if your tenant allows it. Your signed-in user also
needs the Foundry role that permits invoking this agent; app consent does not
grant that role. Do not create a client secret.

If the registration from the normal setup is missing any of these delegated
permissions, rerun `azd -C setup-foundry up` in the same environment, review and
approve the plan, then try signing in again.

If sign-in says administrator approval is required, ask an authorized
administrator to open **Microsoft Entra ID > App registrations**, find the
web chat app, review its **API permissions**, and select **Grant admin
consent**. To identify the app, the learner can obtain its non-secret client ID
with `azd -C setup-foundry env get-value WEBCHAT_CLIENT_ID`; don't paste it into
chat.

## 2. Configure local settings

Create `hosted-agent-labs/06-user-interface/.env` from the existing setup values. The commands
write non-secret settings directly to the ignored file and do not display them.
They use the existing Lab 01 `LAB_ID`; do not generate a different one.

=== "macOS / Linux (bash)"

    ```bash
    webchat_origin=$(azd env get-value WEBCHAT_ORIGIN --cwd setup-foundry 2>/dev/null || true)
    webchat_origin=${webchat_origin:-http://localhost:5173}
    api_base_url='http://localhost:8000'
    case "$webchat_origin" in
      https://*) api_base_url='' ;;
    esac
    {
      printf 'FOUNDRY_PROJECT_ENDPOINT=%s\n' "$(azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry)"
      printf 'FOUNDRY_AGENT_NAME=shopping-assistant-%s\n' "$(azd env get-value LAB_ID)"
      printf 'WEBCHAT_ORIGIN=%s\n' "$webchat_origin"
      printf 'VITE_ENTRA_CLIENT_ID=%s\n' "$(azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry)"
      printf 'VITE_ENTRA_TENANT_ID=%s\n' "$(azd env get-value WEBCHAT_TENANT_ID --cwd setup-foundry)"
      printf 'VITE_FOUNDRY_SCOPE=https://ai.azure.com/.default\n'
      printf 'VITE_API_BASE_URL=%s\n' "$api_base_url"
      printf 'VITE_FOUNDRY_PORTAL_URL=https://ai.azure.com\n'
      printf 'VITE_FOUNDRY_PROJECT_ID=%s\n' "$(azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry)"
      printf 'VITE_FOUNDRY_AGENT_NAME=shopping-assistant-%s\n' "$(azd env get-value LAB_ID)"
    } > hosted-agent-labs/06-user-interface/.env
    printf 'Wrote Lab 06 settings to .env; values were not displayed.\n'
    ```

=== "Windows (PowerShell)"

    ```powershell
    $endpoint = azd env get-value FOUNDRY_PROJECT_ENDPOINT --cwd setup-foundry
    $labId = azd env get-value LAB_ID
    $clientId = azd env get-value WEBCHAT_CLIENT_ID --cwd setup-foundry
    $tenantId = azd env get-value WEBCHAT_TENANT_ID --cwd setup-foundry
    $projectId = azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry
    $webchatOrigin = azd env get-value WEBCHAT_ORIGIN --cwd setup-foundry 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $webchatOrigin) { $webchatOrigin = 'http://localhost:5173' }
    $apiBaseUrl = if ($webchatOrigin -like 'https://*') { '' } else { 'http://localhost:8000' }
    @(
        "FOUNDRY_PROJECT_ENDPOINT=$endpoint"
        "FOUNDRY_AGENT_NAME=shopping-assistant-$labId"
        "WEBCHAT_ORIGIN=$webchatOrigin"
        "VITE_ENTRA_CLIENT_ID=$clientId"
        "VITE_ENTRA_TENANT_ID=$tenantId"
        'VITE_FOUNDRY_SCOPE=https://ai.azure.com/.default'
        "VITE_API_BASE_URL=$apiBaseUrl"
        'VITE_FOUNDRY_PORTAL_URL=https://ai.azure.com'
        "VITE_FOUNDRY_PROJECT_ID=$projectId"
        "VITE_FOUNDRY_AGENT_NAME=shopping-assistant-$labId"
    ) | Set-Content hosted-agent-labs/06-user-interface/.env
    'Wrote Lab 06 settings to .env; values were not displayed.'
    ```

**Check:** The final message says the file was written. Do not print or commit
`.env`; all values in it are configuration, not credentials.

## 3. Install and start the app

Use two terminals from the repository root. These commands install the API
packages into the same Python 3.14 environment as the earlier labs and install
the frontend packages.

If either install fails, see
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

Open `http://localhost:5173/` (or `https://localhost:5173/` if you enabled
HTTPS below) and sign in with the Entra account that has Foundry access.

### Optional: Use HTTPS locally

HTTP is the default. Use this section only if your Microsoft Entra tenant
requires HTTPS redirect URIs (for example, setup failed with
`RedirectUriSchemeNotAllowed`) or blocks sign-in from `http://` origins.

One setting (`WORKSHOP_WEBCHAT_ORIGIN` in `setup-foundry`, written to
`WEBCHAT_ORIGIN` in `.env`) drives the app registration redirect URI, the Vite
dev server, and the FastAPI CORS allowlist. When `WEBCHAT_ORIGIN` uses
`https://`, Vite proxies `/api` requests to `http://127.0.0.1:8000` so the
browser makes no mixed-content requests.

1. Enable HTTPS on the app registration and update `.env`:

   ```text
   azd -C setup-foundry env set WORKSHOP_WEBCHAT_ORIGIN https://localhost:5173
   azd -C setup-foundry up
   ```

   Review and approve the setup plan, then rerun [Step 2](#2-configure-local-settings)
   so `hosted-agent-labs/06-user-interface/.env` picks up `WEBCHAT_ORIGIN=https://localhost:5173`.

2. Create a local development certificate in `hosted-agent-labs/06-user-interface/.certs/`
   (ignored by `.gitignore`; never commit certificates or private keys):

   === "macOS / Linux (bash)"

       ```bash
       mkdir -p hosted-agent-labs/06-user-interface/.certs
       openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 30 \
         -subj "/CN=localhost" \
         -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
         -keyout hosted-agent-labs/06-user-interface/.certs/localhost-key.pem \
         -out hosted-agent-labs/06-user-interface/.certs/localhost.pem
       ```

   === "Windows (PowerShell)"

       ```powershell
       New-Item -ItemType Directory -Force hosted-agent-labs\06-user-interface\.certs | Out-Null
       openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 30 `
         -subj "/CN=localhost" `
         -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" `
         -keyout hosted-agent-labs\06-user-interface\.certs\localhost-key.pem `
         -out hosted-agent-labs\06-user-interface\.certs\localhost.pem
       ```

   On Windows, `openssl` is included with Git for Windows (`C:\Program Files\Git\usr\bin\openssl.exe`).

3. Trust the local certificate on your machine so your browser accepts
   `https://localhost:5173/`:

   === "macOS (bash)"

       ```bash
       security add-trusted-cert -r trustRoot \
         -k ~/Library/Keychains/login.keychain-db \
         hosted-agent-labs/06-user-interface/.certs/localhost.pem
       ```

   === "Linux (Debian / Ubuntu)"

       ```bash
       sudo cp hosted-agent-labs/06-user-interface/.certs/localhost.pem \
         /usr/local/share/ca-certificates/foundry-workshop-localhost.crt
       sudo update-ca-certificates
       ```

   === "Windows (PowerShell)"

       ```powershell
       certutil -user -addstore Root hosted-agent-labs\06-user-interface\.certs\localhost.pem
       ```

   Restart your browser after trusting the certificate. Start both terminals
   with the same commands above and open `https://localhost:5173/`. You can
   also point `WEBCHAT_TLS_CERT` and `WEBCHAT_TLS_KEY` in `.env` at existing
   local PEM files if you prefer.

![Shopping Assistant sign-in page with a Sign in with Microsoft button.](images/web-chat-sign-in.png)

Approve the consent prompt if one appears. If the browser
reports a consent or access error, follow [Foundry access](#configure-foundry-access)
or check the user's Foundry role; do not add a client secret or switch to a
shared identity.

## 4. Explore a conversation

The latest active version is selected by default. Before sending a message,
predict which agent version will receive it and what you expect to see if the
agent calls a tool.

Choose a version, start a chat, and ask a question about a workshop order or
return. The first message creates a Foundry session for the selected version.
The UI shows the version, session ID, streamed answer, tool calls, and
trace ID. Press **Enter** to send, or **Shift+Enter** to add a new line.

![Shopping Assistant conversation showing the selected agent version, session ID, a return-deadline answer with its sources, a Foundry IQ tool card with a Toolbox · Foundry IQ badge, and a trace ID with a link to Foundry portal traces.](images/web-chat-conversation.png)

Each tool card marks its source: Toolbox tools identify their registered
namespace and integration type, while direct MCP, Foundry IQ, API, and local
function tools use their own labels. The app uses the workshop's registered
tool names for this attribution; update its source registry when adding or
renaming tools. Tools it cannot identify say **Unknown source** rather than
being guessed. Expand a tool card to inspect its arguments and result.

![Expanded inventory search tool card with a Toolbox · MCP badge, showing its arguments and result, followed by three more inventory tool cards and the response's trace ID.](images/web-chat-tool-details.png)

Function
results arrive separately from their calls and are matched using the call ID.
If the response stream does not include an output, the UI says so; inspect the
trace rather than assuming the tool returned nothing. If the agent requests
tool approval, review the request and choose **Approve** or **Decline**; the app
does not automatically approve it.

### Try these questions

Each question exercises a different tool path. Before sending one, predict
which tool card and source badge you'll see. Start a new chat for each so the
tool cards and trace IDs are easy to tell apart.

| Question | What to look for |
| --- | --- |
| What did I buy in order ORD-1001, and how much did I pay? | `lookup_order` with a **Local function** badge. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | `refund_policies___knowledge_base_retrieve` with a **Toolbox · Foundry IQ** badge; the reply gives the January 31, 2027 deadline and names its sources. |
| Do you have the Archive Cotton Crew Tee in Ink, size M? Which locations have it? | `inventory___` tools with a **Toolbox · MCP** badge. |
| Do you have the Summit Waterproof Hiking Boot in brown, size 9, women's version? How much does it cost and how many are available? | `inventory_api___findProducts` and `inventory_api___getProduct` with a **Toolbox · API** badge. |
| I bought the boots in ORD-1002 but they're outside the return window. Do you have them in size 10? | A **Local function** order lookup followed by **Toolbox · API** stock checks in the same answer. |
| How do I care for waterproof leather boots? | `web_search` pauses for your approval (only if you added web search to the Toolbox in Lab 03.4). Try **Decline** once, then ask again and **Approve**. |
| I want to return the daypack from order ORD-1001. It is too small for my laptop, unused, and still has its tags. | The assistant checks the order and asks for confirmation before calling `create_return`. |

The exact tools depend on the version you selected. An earlier version that
calls tools directly shows **Direct** badges instead of **Toolbox** ones; try
the same question on two versions and compare.

**Check:** The session ID is shown after the first request. The tool activity
matches the action described by the response. No real personal data or payment
information is entered.

Change the agent version. The UI starts a new conversation rather than
silently switching the current conversation. Foundry may resume an idle session
using the endpoint's currently selected version, so the version shown is the
version requested when the session was created, not a guarantee of permanent
pinning.

## 5. Find the trace

Use **Open Foundry portal traces** beside a trace ID. The link opens your
agent's traces in the configured project and tenant, with a date range covering
the response's local calendar day. Search for the displayed trace ID to find
the exact trace; the link does not select an individual trace. Traces can take
a few minutes to appear.

The local API creates a W3C trace context for each agent request and sends it in
the `traceparent` header so Foundry and the hosted agent can correlate their
spans. The trace ID is separate from the response ID used internally to continue
the conversation. Sending a tool approval creates another request and updates
the displayed trace ID.

**Check:** Find the trace for your response and identify the agent and tool
activity that corresponds to the chat. When comparing versions, inspect
`gen_ai.agent.version` on the hosted agent's span (for example,
`invoke_agent shopping-assistant`), not just the portal's summary row. The
platform's outer `invoke_agent` span can report the endpoint's selected version
even when the session and hosted-agent spans report your requested version.

## 6. Annotate the response

A thumbs up or down in the chat is useful; the same feedback on the trace is
what lets you build an evaluation dataset from real conversations. Under a
response with a trace ID, open **Annotate this response**:

1. Choose **Good** or **Bad**.

2. Select **Add tag** and pick a category and value. The categories match the
   Foundry portal's annotation panel: **Task outcome**, **Failure category**,
   **Outcome quality**, and **Operational impact**. Choose **Custom** to type
   your own category and value.

3. Add a comment that says what went well or what the agent should have done,
   then select **Save annotation**.

![Annotate this response panel under an order-lookup answer, with Good selected, a Task outcome tag set to Partial success, and a comment noting that the answer added unrequested return-policy details.](images/web-chat-annotation.png)

The local API does what `annotate_trace.py` does in
[Lab 02](../02-observability-and-evals/01-observability/), but as the
signed-in user instead of your `az login` identity. MSAL gets two more tokens
from the same sign-in, one per API:

| Step | API | Token audience |
| --- | --- | --- |
| Find the project's Application Insights connection | Foundry | `https://ai.azure.com` |
| Find the agent's `invoke_agent` span for the trace ID | Log Analytics | `https://api.loganalytics.io` |
| Write a `gen_ai.evaluation.result` event on that span | Azure Monitor ingestion | `https://monitor.azure.com` |

The event uses the `task_completion` score with source `builder`. Tags are
saved the way the portal saves them: one `microsoft.gen_ai.human_evaluation.tags`
list of `Category:Value` entries, such as `Task outcome:Partial success`. Setup
granted you Log Analytics Reader and Monitoring Metrics Publisher on
Application Insights; consent alone wouldn't let you read or write telemetry.
If the app says the trace isn't there yet, wait a minute and save again.

**Predict:** Which identity will the portal show for your annotation: you, the
local API, or the agent?

**Check:** Open the trace in the Foundry portal and select **Annotate**. Your
rating, tags, and comment appear under the annotation history. It can take a
few minutes to show.

## 7. Verify locally

In another terminal, confirm the local API is responding, then run its focused
tests and build the frontend:

=== "macOS / Linux (bash)"

    ```bash
    curl --fail http://localhost:8000/api/health
    npm --prefix hosted-agent-labs/06-user-interface/frontend test
    npm --prefix hosted-agent-labs/06-user-interface/frontend run build
    cd hosted-agent-labs/06-user-interface/backend
    uv run python -m unittest discover -s tests
    ```

=== "Windows (PowerShell)"

    ```powershell
    Invoke-RestMethod http://localhost:8000/api/health
    npm --prefix hosted-agent-labs/06-user-interface/frontend test
    npm --prefix hosted-agent-labs/06-user-interface/frontend run build
    Set-Location hosted-agent-labs/06-user-interface/backend
    uv run python -m unittest discover -s tests
    ```

The health endpoint and automated tests are deterministic. Sign-in, Foundry
access, tool approvals, and trace inspection require your tenant and deployed
agent.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| `AADSTS50011` or redirect URI mismatch during sign-in | Confirm the origin you opened in the browser matches `WEBCHAT_ORIGIN` in `hosted-agent-labs/06-user-interface/.env` and the SPA redirect URI in the Entra app registration. If you switched between HTTP and HTTPS, set `WORKSHOP_WEBCHAT_ORIGIN` in `setup-foundry`, rerun `azd -C setup-foundry up`, regenerate `.env`, and restart both servers. |
| Browser warns that `https://localhost:5173/` is not secure | Trust `hosted-agent-labs/06-user-interface/.certs/localhost.pem` using the OS command in [Optional: Use HTTPS locally](#optional-use-https-locally) and restart your browser. |
| API requests fail with CORS or mixed-content errors | Confirm `WEBCHAT_ORIGIN` in `.env` matches the browser origin, leave `VITE_API_BASE_URL` empty in HTTPS mode so Vite proxies `/api` to the local backend, and restart both servers after editing `.env`. |

## What you learned

The local chat sends a signed-in user's delegated token to Foundry, which
checks that user's access to the agent. You compared agent versions, followed
tool activity in the conversation, found the corresponding trace, and annotated
it with your own feedback. The app doesn't need its own service identity or a
client secret.

## Teach-back

1. Which component obtains the Foundry token, and which component forwards it?
2. Why does signing in to the app not automatically grant the user access to the
   Foundry agent?
3. What changes when you select another agent version, and why is session
   version pinning not guaranteed after the session is idle?
4. Why does saving an annotation need three tokens, and what would break if you
   had Foundry access but not the Monitoring Metrics Publisher role?

## Cost and cleanup

The SPA registration and local app have no Azure hosting charge. Requests use
the existing Foundry agent and its tools, which may incur the costs described in
earlier labs. Stop both local processes when you finish. Keep the app
registration for later practice, or ask before deleting it; do not run
`azd down` or remove shared workshop resources.

## Next step

Continue to **[Lab 07 - Hosted agent latency](../07-latency/)** to measure
your agent across fresh and reused sessions, prompt pressure,
and startup behavior before you remove the workshop resources.

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 06. Use my deployed Shopping
Assistant. Explain the delegated-token flow, and let me sign in, consent,
and annotate a trace myself. Stop if an administrator is needed. Never
display .env values or tokens.
```

</details>
