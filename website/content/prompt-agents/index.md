---
title: Configured agents
template: home.html
icon: configure
pillars: prompt
eyebrow: Configured agent labs
heading: Build an assistant<br><span>with configuration</span>
intro: "With Foundry Agent Service, define what an agent should do, connect approved information and tools, and test its answers without writing custom agent logic. Practice with a Shopping Assistant you can adapt to other work."
secondary_label: See what you'll build
secondary_href: "#what-youll-build"
---

<section class="landing-section production-gap" id="production-gap" markdown="1">

## From a draft reply to a useful assistant

**In Microsoft Foundry, this path uses prompt agents.** We call it the
configured-agent path because you build the agent by defining its instructions,
model, and connections rather than writing the code that directs its steps.

A first draft can sound helpful without knowing your store's rules or what's
in stock. Your job is to connect the right information, decide what the assistant
is allowed to do, and check its answers. The labs introduce the technical names
as you use each capability.

<ul class="challenge-grid">
<li data-tone="info"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#bot"/></svg></span><h3>Agent definition</h3><p>Save a model and instructions as a version. Foundry runs it without a container or custom agent code.</p><p class="challenge-answer">Draft a return email and inspect the first trace. <a href="01-prompt-agent/">Lab 01</a></p></li>
<li data-tone="accent"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#search"/></svg></span><h3>Grounding</h3><p>Use Foundry IQ for store policy and Web Search for public questions. Each has a different source of truth.</p><p class="challenge-answer">Check citations and confirm which source the agent called. <a href="02-tools-and-skills/02-foundry-iq/">Lab 02</a></p></li>
<li data-tone="positive"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#tools"/></svg></span><h3>Tools and Toolbox</h3><p>Connect inventory through MCP and OpenAPI, then route policy and stock calls through a versioned Toolbox.</p><p class="challenge-answer">Compare the direct and Toolbox call paths. <a href="02-tools-and-skills/">Lab 02</a></p></li>
<li data-tone="caution"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#activity"/></svg></span><h3>Evaluations</h3><p>A good answer in the Playground doesn't tell you how the agent handles a missing order or a request to send email.</p><p class="challenge-answer">Run repeatable cases and inspect the scored answers. <a href="03-evaluations/">Lab 03</a></p></li>
<li data-tone="info"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#shield"/></svg></span><h3>Security and governance</h3><p>Caller permissions and tool credentials are separate. Guardrails shape behavior, but can't replace backend permissions.</p><p class="challenge-answer">Review the baseline and identify what you'd change for customers. <a href="04-security-and-governance/">Lab 04</a></p></li>
<li data-tone="accent"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#chat"/></svg></span><h3>Web chat</h3><p>Move from the Playground to a signed-in chat that streams replies and displays tool activity.</p><p class="challenge-answer">Compare the preview web app with the local workshop chat. <a href="05-user-interface/">Lab 05</a></p></li>
</ul>

Foundry manages the agent runtime. You still own the instructions, data sources,
access controls, and checks that tell you whether the assistant is ready to use.

</section>

<section class="landing-section workshop-context" id="about-workshop" markdown="1">

<div class="context-copy" markdown="1">

## What this workshop is for

Follow one Shopping Assistant from its first return email draft through
grounded policy answers, read-only stock checks, evaluation, and web chat.
Each lab gives you a way to verify what changed, whether that's a citation,
a tool span, or an evaluation result.

Choose this track when you don't need to own the orchestration loop and the
standard controls, such as a yes-or-no approval before a tool runs, fit your
process. If you already have an agent application in a framework, or need to
control the loop yourself, explore the [custom-code agent track](../hosted-agents/index.md).

</div>

<aside class="audience-note" id="who-its-for" markdown="1">

## For business and application teams

Business experts define policies and good answers; application builders configure
and test the assistant. You don't need existing agent code. You start in the
Foundry portal, with a technical partner for Azure setup and integrations.
The optional local web chat involves application code.

</aside>

</section>

<section class="landing-section build-section" id="what-youll-build" markdown="1">

## What you'll build

Start with a standard prompt agent that drafts a return email. Add Web Search
for public questions, Foundry IQ for store policy, and read-only inventory tools.
Then check answers with traces and evaluations before trying the agent in a web chat.
The assistant uses synthetic data and never sends emails or issues refunds.

<!-- solution-architecture -->

The assistant never sends email or moves money. Use the same approach when
you want an agent to answer from approved sources and leave customer actions
to another system.

</section>

<section class="landing-section getting-ready" id="before-you-begin" markdown="1">

## Before you start

You'll need an Azure subscription and the shared workshop setup, which prepares
the Foundry project, model deployment, and services. You don't need to complete
the custom-code track first.

[Check the prerequisites →](../labs/00-getting-ready/01-prerequisites/index.md)

</section>

<section class="landing-section journey-section" id="core-journey" markdown="1">

<div class="journey-intro" markdown="1">

## The labs

Start with Getting ready, then follow the labs in order. The first lab gives
you a model-only baseline; the next labs show how the same agent changes when
you connect tools, evaluate answers, and put it behind a chat interface.
Clean up when you're done.

</div>

<div class="journey-flow" markdown="1">

<ol class="journey-rail">
<li data-tone="info"><a href="../labs/00-getting-ready/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#compass"/></svg></span><span class="journey-body"><h3>Getting ready</h3><p>Scenario, lab sequence, and prerequisites.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="positive"><a href="01-prompt-agent/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#bot"/></svg></span><span class="journey-body"><h3>Your first prompt agent</h3><p>Draft a return email and inspect a model-only trace.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="info"><a href="02-tools-and-skills/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#tools"/></svg></span><span class="journey-body"><h3>Tools and Toolbox</h3><p>Connect Web Search, Foundry IQ, MCP, and OpenAPI. Compare direct tools with Toolbox.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="caution"><a href="03-evaluations/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#activity"/></svg></span><span class="journey-body"><h3>Evaluations</h3><p>Score synthetic return cases and investigate individual answers.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="caution"><a href="04-security-and-governance/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#shield"/></svg></span><span class="journey-body"><h3>Security and governance</h3><p>Review caller permissions, tool access, and guardrails.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="accent"><a href="05-user-interface/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#chat"/></svg></span><span class="journey-body"><h3>Web chat experience</h3><p>Use the preview web app or run the local, signed-in chat.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="positive"><a href="06-clean-up/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#flag"/></svg></span><span class="journey-body"><h3>Clean up</h3><p>Remove your agent and Toolbox connection without deleting shared setup.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="../assets/icons.svg#arrow-right"/></svg></a></li>
</ol>

</div>

</section>

