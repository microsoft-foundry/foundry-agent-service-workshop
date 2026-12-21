---
title: Choose an agent type
template: home.html
eyebrow: Foundry Agent Service decision guide
heading: Choose an agent type
intro: "Decide what the agent needs to do, who should control its steps, and how people will interact with it."
primary_label: Compare the options
primary_href: "#compare-options"
primary_icon: compare
secondary_label: See the workshop labs
secondary_href: "#workshop-paths"
---

<section class="landing-section agent-guide" id="compare-options">

<h2>Who should control the agent's steps?</h2>

<p>Start with the work. If a form or fixed rules do the job reliably, use those.
When the next step depends on what the agent finds, decide who controls which
tools it calls, what inputs it sends, and when a person needs to step in.</p>

<div class="agent-guide-grid">
<article class="agent-guide-card" data-tone="accent">
  <div class="agent-guide-card-header">
    <span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#configure"/></svg></span>
    <div><p class="agent-guide-label">Foundry manages the loop</p><h3>Prompt agents</h3><p>You configure the agent</p></div>
  </div>
  <p>Choose this when you don't need to own the orchestration and the built-in controls fit your process. Nobody on the team has to pick, learn, or maintain an agent framework.</p>
  <div class="agent-guide-review">
    <p class="agent-guide-label">How you build it</p>
    <p class="agent-guide-flow"><strong>Foundry portal</strong><strong>SDK or REST API</strong><strong>azd</strong></p>
    <p>Define the model, instructions, and tools. No framework or container.</p>
  </div>
  <h4>What you get without writing the loop</h4>
  <ul>
    <li>Saved versions, managed conversations, identity, scaling, and traces</li>
    <li>Connections to web search, Foundry IQ, Code Interpreter, MCP, and OpenAPI</li>
    <li>Toolboxes to share governed tools across agents, and approval before supported MCP calls</li>
    <li>Guardrails, evaluations, and a Playground for testing</li>
  </ul>
  <div class="agent-guide-example"><p class="agent-guide-label">Example: employee onboarding</p><p>HR chooses which policies the agent can use. An app developer connects them in the portal, tests answers in the Playground, and saves a new version when a policy changes.</p></div>
</article>

<article class="agent-guide-card" data-tone="info">
  <div class="agent-guide-card-header">
    <span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#code"/></svg></span>
    <div><p class="agent-guide-label">Your code manages the loop</p><h3>Hosted agents</h3><p>You write the agent code</p></div>
  </div>
  <p>Choose this when your team already picked an agent framework and has a working application, or when you need more control over the orchestration and what runs around it.</p>
  <div class="agent-guide-review">
    <p class="agent-guide-label">How you build it</p>
    <p class="agent-guide-flow"><strong>Microsoft Agent Framework</strong><strong>LangGraph</strong><strong>OpenAI Agents SDK</strong><strong>Claude Agent SDK</strong><strong>Your own code</strong></p>
    <p>Keep your framework and code. Package it as a container.</p>
  </div>
  <h4>What your application can control</h4>
  <ul>
    <li>Step order, business-rule branches, and handoffs between agents</li>
    <li>Custom review steps, such as editing a tool's inputs before it runs</li>
    <li>Middleware, protocols such as webhooks, and your own dependencies</li>
    <li>Compute size and how state is stored</li>
  </ul>
  <p>Foundry still runs the container and provides a managed endpoint, scaling, and identity.</p>
  <div class="agent-guide-example"><p class="agent-guide-label">Example: procurement</p><p>The engineering team already built a purchasing agent in LangGraph. They deploy it unchanged, keep their routing rules for exceptions, and let a buyer correct a purchase order before it's submitted.</p></div>
</article>
</div>

<aside class="agent-guide-voice" data-tone="positive">
  <span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#mic"/></svg></span>
  <div><h3>When speaking works better</h3><p>For real-time conversations, Foundry offers voice-based prompt agents. In field operations, for example, a technician could ask for a checklist hands-free.</p></div>
  <a href="../voice-agents/">Explore voice experiences <span aria-hidden="true">&rarr;</span></a>
</aside>

</section>

<section class="landing-section agent-guide" id="who-builds-agents" markdown="1">

## Who makes the decision?

<ul class="challenge-grid">
<li data-tone="caution"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#flag"/></svg></span><h3>Business experts and process owners</h3><p>Define what a good result looks like, which sources are approved, and which actions need a person.</p></li>
<li data-tone="info"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#tools"/></svg></span><h3>Application and AI developers</h3><p>Check whether configuration meets those needs, connect systems, test behavior, and write custom logic if required.</p></li>
<li data-tone="positive"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#shield"/></svg></span><h3>Platform, security, and operations teams</h3><p>Set access limits, manage cost, and decide how to investigate problems before the agent reaches users.</p></li>
</ul>

</section>

<section class="landing-section getting-ready" id="workshop-paths" markdown="1">

## Try the same use case two ways

The labs use a Shopping Assistant for a fictional retailer so you can compare
the build paths without changing the business problem.

<div class="agent-guide-actions" markdown="0">
  <a class="primary-action" data-tone="accent" href="../prompt-agents/">Explore the prompt agent labs <span aria-hidden="true">&rarr;</span></a>
  <a class="primary-action" data-tone="info" href="../hosted-agents/">Explore the hosted agent labs <span aria-hidden="true">&rarr;</span></a>
</div>

[Read the Foundry Agent Service product guide](https://learn.microsoft.com/en-us/azure/foundry/agents/overview)

</section>
