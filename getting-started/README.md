# Getting ready

Welcome! Let's build a shopping assistant together. Starting with one customer's
return question, you'll add new capabilities one lab at a time and see how each
one makes the assistant more helpful. First, meet your customer, then get ready
to build.

**About 5 minutes to read** · **No prerequisites** · **Nothing to install or deploy**

## Meet your shopping assistant

A customer bought a pair of headphones from an online store. They want to return
them and find out whether they can get their money back. They start a chat, but
haven't given an order number or explained why they want to return the headphones.

You'll build the shopping assistant that helps this customer. Its first job is
to ask for the missing details, not to promise a refund.

<!-- Keep this image in sync with website/overrides/diagrams/first-conversation.html. -->
![First conversation: A customer asks to return an item without giving an order number or reason. The shopping assistant notices the missing details and asks for them. This example does not approve a refund or move money.](images/first-conversation.svg)

**A useful first reply:** "What is your order number, and why would you like to
return the item?"

As you work through the labs, you'll give the same assistant more ways to help.
It will look up order details and the store's return rules, remember useful
details, and let the customer talk to it through a web chat.
**It explains the options; it never approves a refund or sends money.**

All customers, orders, and store policies in this workshop are made up. You'll
use the sample data provided, never real customer data.

**Checkpoint:** What two things should the assistant ask for first? The order
number and the reason for the return. Without them, it should ask questions
rather than guess.

<details>
<summary>Extra learning: Why use one scenario throughout the workshop?</summary>

You keep improving the same assistant instead of starting a different project
in every lab. That makes it easier to see what each new feature adds.

For example, the first agent can ask a question. Later, it can look up the store's
return rules and use them to explain the next step. The customer's problem stays
the same; the assistant gets better at helping.

</details>

<div class="next-actions" markdown="1">

## Before you begin

1. **Check your prerequisites.** Open
   [Prerequisites](./01-prerequisites/), check your Azure access and local
   tools, and resolve any missing requirements before building your first agent.
2. **Choose how you'll work.** To use a coding agent, follow
   [Coding agent setup](./02-coding-agent/). Otherwise, skip it
   and work through the instructions yourself.
3. **Set up Foundry.** Follow [Setting up Foundry](./03-setting-up-foundry/) to
   prepare the project and model you'll use in the labs.
4. **Start the hosted agent track.** Continue to
   [Your first agent](../hosted-agent-labs/01-hosted-agent/). Its linked pages
   show you how to create the agent, try it on your computer, and run it in
   Microsoft Foundry. The [prompt agent track](../prompt-agent-labs/) is coming soon.

</div>

## Map your learning journey

The hosted agent labs build on each other, from your first agent through security.
Follow them in order. Web chat and latency stand on their own: you can do them any
time after your agent is deployed. Clean up is optional.

<div class="lesson-journey" markdown="1">

| Topic | What it adds to the scenario |
| --- | --- |
| [Getting ready](./) | Understand the customer and check what you'll need |
| [Your first agent](../hosted-agent-labs/01-hosted-agent/) | Run the assistant in Foundry and try the first conversation |
| [Tracing and evaluations](../hosted-agent-labs/02-observability-and-evals/) | See what the assistant did and test how well it answers |
| [Tools and knowledge](../hosted-agent-labs/03-tools-toolbox/) | Look up order details and return rules instead of guessing |
| [Memory](../hosted-agent-labs/04-memory/) | Remember useful details so the customer doesn't have to repeat them |
| [Security and governance](../hosted-agent-labs/05-security-and-governance/) | See the security you got by following each lab's practices |
| [Web chat](../hosted-agent-labs/06-user-interface/) | Give the customer a web page where they can chat with the assistant |
| [Latency diagnostics](../hosted-agent-labs/07-latency/) | Measure the memory-enabled agent's sessions, prompts, snapshots, and slow requests |
| [Clean up](../hosted-agent-labs/08-clean-up/) | Optional: remove your agent and its access when you're done |

</div>

From [Tracing and evaluations](../hosted-agent-labs/02-observability-and-evals/) onward, keep the
checks that show what the assistant did and test its answers.

<details>
<summary>Extra learning: Explore the intended architecture</summary>

Read the [architecture overview](../docs/architecture.md) to see how the
agent, tools, memory, and web chat are meant to fit together. It shows the plan,
not a system that is already running.

</details>

## Next steps

Continue to **[Prerequisites](./01-prerequisites/)** to check your access and
tools before building your first agent.
