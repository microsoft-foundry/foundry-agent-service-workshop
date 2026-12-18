# Lab 02.1 - Add Web Search

**Prerequisite:** [Lab 01 - Create your first prompt agent](../../01-prompt-agent/).

**About 25 minutes** · **Publishes a new agent version**

Your assistant can draft a return email, but it doesn't know Street Archive's
policies. Tell it where to get policy facts and add Web Search for public
product-care questions. You'll connect the store's policies in Part 2.

## 1. Extend the agent instructions

Keep the Lab 01 instructions and append this text. It describes what to do,
without hard-coding any return windows.

```text
For Street Archive policy questions, don't ask for an order number. Ask
about the purchase channel (website, full-price store, outlet, or partner),
purchase or delivery date, and item condition only when needed.

Use only the Street Archive refund-policy knowledge base for store policy.
Retrieve policy evidence from the attached Foundry IQ knowledge base or use
refund_policies___knowledge_base_retrieve if the Toolbox is attached. Name
the policy document you used. If neither integration is available or the
documents don't answer the question, say you can't confirm the policy. Don't
guess a deadline or assume that direct-store rules apply to a partner purchase.

Use Web Search only for public product-care questions. Cite your sources,
and never include order numbers or customer details in search queries.
```

## 2. Add Web Search in the portal

1. Open the Lab 01 agent under **Build** > **Agents** and append the text above
   to **Instructions**.
2. Under **Tools**, select **Add** > **Add tools**, then select **Web search**.
   Review the terms before adding the tool. Web Search is billed separately
   and sends search queries outside the Azure compliance boundary.
3. Select **Save and start new chat**.

**Check:** The new version has the updated instructions and Web Search.

## 2. Alternative: Add Web Search with azd

From your generated agent directory, open `azure.yaml` and append the text
from step 1 to the `instructions` block. Under the same agent service, add:

```yaml
tools:
  - type: web_search
```

Before deploying, review the [Web Search terms and billing](#references).
No separate search connection is needed.

=== "macOS / Linux (bash)"

    ```bash
    azd deploy --no-prompt
    azd ai agent show --output json
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy --no-prompt
    azd ai agent show --output json
    ```

**Check:** The active definition contains `web_search` and the updated instructions.

## 3. Compare a store-policy question with a public question

Before each question, predict whether the agent should call Web Search.
Start a fresh playground chat for each question, or run the corresponding
command from the agent directory.

1. **Store policy:** `I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?`

    === "macOS / Linux (bash)"

        ```bash
        azd ai agent invoke --new-conversation --no-prompt \
          "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
        ```

    === "Windows (PowerShell)"

        ```powershell
        azd ai agent invoke --new-conversation --no-prompt `
          "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
        ```

   **Check:** The agent says it can't confirm the deadline. It doesn't guess,
   search the web for the policy, or ask for an order number. Keep this reply
   so you can compare it with the answer in Part 2.

2. **Public information:** `Look up Patagonia's public advice on washing a down jacket. Give me two tips and cite the source.`

    === "macOS / Linux (bash)"

        ```bash
        azd ai agent invoke --new-conversation --no-prompt \
          "Look up Patagonia's public advice on washing a down jacket. Give me two tips and cite the source."
        ```

    === "Windows (PowerShell)"

        ```powershell
        azd ai agent invoke --new-conversation --no-prompt `
          "Look up Patagonia's public advice on washing a down jacket. Give me two tips and cite the source."
        ```

   **Check:** The reply gives two tips with a citation. Open the source and
   check that it supports the advice.

In **Traces**, find both responses by timestamp. The policy response should
have no Web Search call; the public response should have at least one. The
agent may make multiple Web Search calls for a single question. If you can't
find the traces, use the tracing checks in [Lab 01](../../01-prompt-agent/#3-inspect-the-trace).

## What you learned

The instructions tell the agent when it needs a source. Web Search can ground
public advice, but it can't substitute for the store's policy documents.

## References

- [Web Search in Microsoft Foundry: terms, billing, and tool behavior](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/web-search)

[Next: Lab 02.2 - Foundry IQ](../02-foundry-iq/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Use the run-lab skill to guide me through `prompt-agent-labs/02-tools-and-skills/01-web-search`.
> Continue with my Lab 01 path and ask me to predict whether each question needs Web Search.

</details>
