# Lab 01 - Create your first prompt agent

**Prerequisite:** [Setting up Foundry](../../getting-started/03-setting-up-foundry/).

**About 20 minutes** · **Deploys a prompt agent**

Build the first version of the Shopping Assistant as a standard text prompt
agent in Microsoft Foundry, without the Copilot harness. Give it a model and
instructions so it can draft a return-request email before you connect any tools.

## Before you start

Have a Foundry project and a chat model deployment ready from
[Setting up Foundry](../../getting-started/03-setting-up-foundry/). Use the new
Foundry portal and a deployment that supports the tools you'll add in Lab 02.
For the trace exercise, use the Application Insights resource connected during
workshop setup. You'll need **Log Analytics Reader** access to view traces.
Playground turns incur model usage charges, and Application Insights is
billed separately for telemetry.

Choose the [portal](#1-create-the-agent-in-the-portal) or the
[terminal](#1-alternative-create-the-agent-with-azd) to create the agent.
Both paths use the same instructions and exercises.

## 1. Create the agent in the portal

1. Open your project in the [new Foundry portal](https://ai.azure.com/nextgen).
2. Go to **Build** > **Agents**, then select **New agent** > **Build an agent**.

   <img src="images/new-agent-menu.png" alt="The New agent menu with Build an agent highlighted" width="460">

3. Give the agent a name such as `shopping-prompt-demo`. In a shared project,
   replace `demo` with your unique workshop `LAB_ID`. If you already created a
   Copilot-harness agent, use a different name. Saving a new version of that
   agent won't change its runtime.
4. Choose **Text** for the interaction mode. Leave **Use the Microsoft Copilot
   harness** off, then select **Create agent and open playground**.
   In the playground, select the model deployment you set up for this workshop.

   <img src="images/create-agent-dialog.png" alt="Create an agent dialog with Text selected and Use the Microsoft Copilot harness unchecked" width="520">

5. Paste the following into **Instructions**. Don't add any tools. Select
   **Save** (or **Save and start new chat**, if that's what your portal shows)
   and wait for the new version to become active. If playground evaluation
   metrics are selected, turn them off for this exercise so you can focus on
   the conversation.

   ![Foundry playground with teal highlights around the Instructions field and Save button.](images/playground-instructions.png)

   ```text
   You are the Shopping Assistant for a sample online store. Help customers
   prepare a return request for the store's returns team.

   When a customer wants to return a specific purchase, ask for the order number
   and reason for the return. Ask only for what's missing from this conversation.
   Include the item name if they provide it. Don't ask for payment details or
   other personal information.

   Once you have the order number and reason, draft a short email the customer
   can review. Label it as a draft and use these fields:
   To: return@test-store.com
   Subject: Return request for order [order number]
   Body: Summarize the return reason using the customer's details and ask the
   returns team to confirm eligibility and explain the next steps.

   Never send the email or claim it was sent. You can't look up orders, verify
   return eligibility, approve returns, or promise or process refunds. If asked about
   eligibility, explain what you can't verify and still draft the email once
   you have enough information. Don't invent order details, policies, or deadlines.
   ```

**Check:** The agent uses your chosen deployment and saved instructions, with
no tools and no Copilot harness.

## 1. Alternative: Create the agent with azd

Start at the repository root in the terminal you used for shared setup. Use
Azure Developer CLI 1.37.0 or later. Run `azd ai agent init --help` and check for
`--instructions`. If the command or flag is missing, install or update the Foundry
extension bundle:

=== "macOS / Linux (bash)"

    ```bash
    azd extension install microsoft.foundry
    azd extension update microsoft.foundry
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd extension install microsoft.foundry
    azd extension update microsoft.foundry
    ```

Sign in with `azd auth login` if prompted.

1. Read the Foundry project resource ID and model deployment from the existing
   `setup-foundry` environment. If either command fails, stop and return to shared
   setup. If you brought your own project, find the resource ID in **Properties**
   in the Azure portal and the deployment name under **Build** > **Models** in
   Foundry; set the variables below to those values instead.

    === "macOS / Linux (bash)"

        ```bash
        project_id=$(azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry)
        model=$(azd env get-value FOUNDRY_MODEL --cwd setup-foundry)
        instructions=$(cat prompt-agent-labs/01-prompt-agent/instructions.txt)
        ```

    === "Windows (PowerShell)"

        ```powershell
        $projectId = azd env get-value AZURE_AI_PROJECT_ID --cwd setup-foundry
        $model = azd env get-value FOUNDRY_MODEL --cwd setup-foundry
        $instructions = Get-Content -Raw 'prompt-agent-labs\01-prompt-agent\instructions.txt'
        ```

   `instructions.txt` holds the same text as portal step 5.

2. In a shared project, append your unique workshop `LAB_ID` to the agent name
   (for example, `shopping-prompt-standard-1234`).
   Use a new agent name: deploying under an existing name creates a new version
   of that agent. Initialize in a separate workspace so you don't modify the
   hosted track's `azure.yaml`. If you've already initialized this standard
   agent directory, open it instead of running `init` again. Don't reuse a
   manifest from a Copilot-harness agent. If `init` fails, stop before deployment.

    === "macOS / Linux (bash)"

        ```bash
        agent_name=shopping-prompt-standard
        mkdir -p "$HOME/foundry-prompt-workshop"
        cd "$HOME/foundry-prompt-workshop"
        azd ai agent init "$agent_name" --no-prompt --kind prompt \
          --agent-name "$agent_name" \
          --project-id "$project_id" --model-deployment "$model" \
          --instructions "$instructions"
        cd "$agent_name"
        ```

    === "Windows (PowerShell)"

        ```powershell
        $agentName = "shopping-prompt-standard"
        New-Item -ItemType Directory -Force "$HOME/foundry-prompt-workshop" | Out-Null
        Set-Location "$HOME/foundry-prompt-workshop"
        azd ai agent init $agentName --no-prompt --kind prompt `
          --agent-name $agentName `
          --project-id $projectId --model-deployment $model `
          --instructions $instructions
        Set-Location $agentName
        ```

3. Open the generated `azure.yaml`. Under the service with `host: azure.ai.agent`,
   check that `instructions` includes the email draft addressed to
   `return@test-store.com`. Confirm that the service has `kind: prompt` and no
   `harness` field. If you see the placeholder or an
   older prompt, paste the contents of `instructions.txt` into the YAML block
   (`instructions: |-`, then the indented text) before deployment. Don't add tools.

4. Run these commands from the generated directory:

    === "macOS / Linux (bash)"

        ```bash
        azd up --no-prompt
        azd ai agent show --output json
        ```

    === "Windows (PowerShell)"

        ```powershell
        azd up --no-prompt
        azd ai agent show --output json
        ```

   The deploy targets your existing Foundry project and model. `show` reads
   back the deployed definition.

**Check:** The active version is a standard prompt agent with your instructions
and model deployment, and no tools.

## 2. Try a return request

Before sending the first message, predict what the assistant needs to ask.
Use only the synthetic details below. Review the draft in chat; don't send it
to the sample address.

1. In the playground, send `I want to return an item.` If you're using the
   terminal, run this from the generated directory:

    === "macOS / Linux (bash)"

        ```bash
        azd ai agent invoke --new-conversation --no-prompt "I want to return an item."
        ```

    === "Windows (PowerShell)"

        ```powershell
        azd ai agent invoke --new-conversation --no-prompt "I want to return an item."
        ```

   **Check:** The assistant asks for the order number and the reason for the return.

2. In the same conversation, send `My order is ORD-1001. The item didn't fit.
   Can you check whether it's eligible for a refund?` In the terminal, omit
   `--new-conversation` to continue the previous conversation:

    === "macOS / Linux (bash)"

        ```bash
        azd ai agent invoke --no-prompt \
          "My order is ORD-1001. The item didn't fit. Can you check whether it's eligible for a refund?"
        ```

    === "Windows (PowerShell)"

        ```powershell
        azd ai agent invoke --no-prompt `
          "My order is ORD-1001. The item didn't fit. Can you check whether it's eligible for a refund?"
        ```

   **Check:** The assistant explains that it can't verify eligibility, then drafts
   an email to `return@test-store.com`. The subject includes `ORD-1001`, and the
   body says the item didn't fit and asks the returns team to confirm eligibility
   and next steps. It doesn't ask for the same details again or claim it sent
   the email.

The assistant can turn details from the chat into a draft. It still can't
access the store's order data or return rules.

## 3. Inspect the trace

The chat shows what the assistant said. A **trace** shows what happened during
the request. Each **span** records an operation, such as a model call, and how
long it took. Foundry records these traces server-side; there's no code to add.

1. Before opening the trace, predict what you expect to see: a model call, an
   order lookup, or both?
2. In Foundry, go to **Build** > **Agents**, open your agent, and select
   **Traces**. Open the recent trace for the
   refund-eligibility turn from step 2. Use the timestamp to find your test run.
3. Expand the model call and note its duration. Look through the other spans
   for an order lookup or a web search.

**Check:** You can find the model call and its duration, but there is no order
lookup or web search. The reply used the instructions and conversation, not
store data. Keep this agent and note what you observed so you can compare
against a trace after adding tools.

If the trace doesn't appear, wait a few minutes and refresh. Open **Manage** >
**Project details** > **Connected resources** to check that the workshop's
Application Insights resource is connected. If it is, ask the workshop organizer
to confirm that you have **Log Analytics Reader** on the connected telemetry.

## What you learned

Foundry runs the agent, and the conversation carries details between turns.
The instructions tell it what to do with those details but don't give it store
data. The trace is your baseline for seeing what changes when you add tools.

## References

- [Microsoft Foundry Agent Service overview](https://learn.microsoft.com/azure/foundry/agents/overview)
- [Trace and observe agents in Microsoft Foundry](https://learn.microsoft.com/azure/foundry/observability/how-to/trace-agent-setup)

[Next: Lab 02 - Tools and Toolbox](../02-tools-and-skills/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this into your coding agent:

> Use the run-lab skill to guide me through `prompt-agent-labs/01-prompt-agent`.
> Ask whether I want to use the portal or azd. Pause at the portal steps and ask
> what I expect before each message and before I inspect the trace.

</details>
