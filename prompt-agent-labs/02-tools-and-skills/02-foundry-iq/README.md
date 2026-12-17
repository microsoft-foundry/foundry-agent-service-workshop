# Lab 02.2 - Answer policy questions with Foundry IQ

**Prerequisite:** [Part 1 - Web Search](../01-web-search/).

**About 20 minutes** · **Foundry portal** · **Saves a new agent version**

At the end of Part 1, the agent refused to give the scarf's return deadline.
That was correct: the instructions say to take policy facts only from the
refund-policy knowledge base, and the agent didn't have it. In this part, you
connect that knowledge base and ask the same question again.

The workshop setup created a Foundry IQ knowledge base named
`refund-policies` in Azure AI Search. It holds five synthetic customer policy
PDFs. When the agent asks it a question, the knowledge base plans the search,
reads the matching passages, and writes a short answer with references to
the documents it used.

You'll add it under the agent's **Knowledge** section. The connection uses
the project's managed identity, which setup already gave read access to the
index. You don't need an endpoint URL, an API key, or a custom tool.

## 1. Explore the knowledge base

Before the agent uses the knowledge base, ask it questions yourself.

1. In the [Azure portal](https://portal.azure.com), open the Azure AI Search
   service from your workshop resource group.
2. Select **Agentic retrieval** > **Knowledge bases** > **refund-policies**.
3. Use its chat playground. Start a new chat for each question below, and
   check the references below each answer.

**Before you run the questions:** The outlet window is in the main policy. Do
you expect the holiday question to need more than one section? What should
happen when the documents don't cover a question?

| Question | What to look for |
| --- | --- |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | The outlet rule **and** the holiday extension, giving January 31, 2027. |
| Does Florida law give me extra rights to return an online order? | The state supplement covers California, New York, and Texas only. The answer should say Florida isn't covered. |

**Check:** You can point to the passage behind the holiday deadline, and the
Florida answer says the documents don't cover it.

## 2. Check the project's Search connection

In the [Foundry portal](https://ai.azure.com/nextgen), open your workshop
project and go to **Build** > **Knowledge** > **Knowledge bases**.

Setup connected the project to the Search service from step 1 with a keyless
connection named `workshop-search`. It authenticates as the project's managed
identity, so there's no key to manage.

If Foundry asks you to connect to an AI Search resource instead, the project
was set up before setup created this connection. Ask the workshop organizer
to rerun `azd -C setup-foundry up`; it adds `workshop-search` without
changing the existing service or knowledge base.

**Check:** `refund-policies` is listed in the project. The setup connection
`refund-policies-kb` is used by the Toolbox in Part 5. It isn't the Azure
AI Search connection that the **Knowledge** picker needs.

## 3. Add the knowledge base to the agent in the portal

1. Open **Build** > **Agents**, then select your agent from Lab 01.
2. In the playground settings, expand **Knowledge** and select **Add** >
   **Connect to Foundry IQ**.

    ![The agent playground's Knowledge section, with the Add menu button highlighted.](images/knowledge-add.png)

3. In **Connection**, select `workshop-search`.
   Under **Knowledge base**, select `refund-policies`, then select **Connect**.
   If the dialog shows **No connections available**, go back to step 2.
4. Select **Save**, then **Save and start new chat** if prompted. Leave the
   instructions and Web Search unchanged.

**Check:** The saved version lists `refund-policies` under **Knowledge**
and still lists **Web search** under **Tools**.

If you used the terminal earlier, make later Lab 02 agent edits in the
portal. Deploying an older `azure.yaml` can replace the saved configuration
and drop the knowledge base.

## 4. Ask the scarf question again

**Before you ask:** You asked this in Part 1 and the agent couldn't answer.
The instructions didn't change. What's different now, and which
calls do you expect in the trace?

Start a fresh playground chat on the saved version and ask the scarf
question from step 1.

**Check:** The reply gives January 31, 2027 and names a policy document. It
doesn't approve the return or promise a refund.

Then start another fresh chat and ask the Florida question from step 1.

**Check:** The reply says the policy documents don't cover Florida. It doesn't
fill the gap with a Web Search result or a guess.

## 5. Find the knowledge base call in the trace

Open your agent's **Traces** and find the scarf response by timestamp.
Look for the Foundry IQ retrieval call, which can appear as
`knowledge_base_retrieve`. Check the policy references in the response
if the trace doesn't expose the returned passages.

Compare it with the Part 1 trace for the same question. The model and
instructions are the same. The new tool call shows where the agent got the
facts it was missing before.

**Check:** The trace shows Foundry IQ retrieval and no Web Search call.
The response names the policy document it used. If retrieval returns
`Forbidden`, see [Known issues](AGENTS.md#known-issues).

## What you learned

Foundry IQ supplies the policy facts; the instructions tell the agent how to
use them. The trace lets you distinguish a grounded answer from a guess.

## References

- [What is Foundry IQ?](https://learn.microsoft.com/azure/foundry/agents/concepts/what-is-foundry-iq)
- [Agentic retrieval in Azure AI Search](https://learn.microsoft.com/azure/search/agentic-retrieval-overview)

[Next: Lab 02.3 - MCP](../03-mcp/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Use the run-lab skill to guide me through `prompt-agent-labs/02-tools-and-skills/02-foundry-iq`.
> Pause for portal actions and ask me to predict what Foundry IQ adds to the
> answer and trace.

</details>
