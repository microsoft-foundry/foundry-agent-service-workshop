---
title: Home
template: home.html
heading: Bringing your agent<br><span>to production</span>
intro: "Get started with Microsoft Foundry Agent Service by taking a LangGraph application from your laptop to a hosted endpoint, then building out the tools, checks, and user experience around it."
---

# Bring your agent to production

<section class="landing-section production-gap" id="production-gap" markdown="1">

## From prototype to production, without the plumbing

Getting an agent working on your laptop is the fun part. Running it for customers
usually means building a lot around it. Foundry Agent Service gives you those
pieces, so you can keep the framework you already use and focus on the agent:

<ul class="challenge-grid">
<li data-tone="info"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#cloud"/></svg></span><h3>Hosting</h3><p>Deploy your container and Foundry runs it, scales it, and keeps it available.</p><p class="challenge-answer">No cluster to provision or manage. <a href="labs/01-hosted-agent/">Lab 01</a></p></li>
<li data-tone="accent"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#layers"/></svg></span><h3>Sessions</h3><p>Each conversation keeps its own state and picks up where it left off, even after a restart.</p><p class="challenge-answer">No state store to build. <a href="labs/01-hosted-agent/">Lab 01</a></p></li>
<li data-tone="positive"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#memory"/></svg></span><h3>Memory</h3><p>Foundry Memory remembers what matters about each customer and recalls it next time.</p><p class="challenge-answer">No memory pipeline to design. <a href="labs/04-memory/">Lab 04</a></p></li>
<li data-tone="caution"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#shield"/></svg></span><h3>Identity</h3><p>The agent gets its own Microsoft Entra identity, and Foundry checks every caller's access.</p><p class="challenge-answer">No keys in your code. <a href="labs/05-basic-security-and-governance/">Lab 05</a></p></li>
<li data-tone="info"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#tools"/></svg></span><h3>Tools</h3><p>A Toolbox puts APIs, MCP servers, and search indexes behind one governed endpoint.</p><p class="challenge-answer">No per-tool sign-in plumbing. <a href="labs/03-tools-toolbox/">Lab 03</a></p></li>
<li data-tone="accent"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#activity"/></svg></span><h3>Evaluation</h3><p>Tracing, evaluations, and insights show how answers change and where time goes.</p><p class="challenge-answer">No telemetry stack to stitch together. <a href="labs/02-observability-and-evals/">Lab 02</a></p></li>
</ul>

You keep your agent code. Foundry takes care of what surrounds it, so your time
goes into what makes the agent useful.

</section>

<section class="landing-section workshop-context" id="about-workshop" markdown="1">

<div class="context-copy" markdown="1">

## What this workshop is for

This is a hands-on introduction to Foundry Agent Service. You'll take one agent
from your laptop to a hosted endpoint and add each of the pieces above, seeing
what Foundry handles and what's still up to you.

We use hosted agents because that's where many developers start: the agent
already exists in LangGraph or another agentic framework, and the hard part is
running it, not writing it. Hosted agents run that code without switching
frameworks, so what you learn here carries over to your own agent and helps you
scale your application later.

</div>

<aside class="audience-note" id="who-its-for" markdown="1">

## For developers

The core labs follow a developer responsible for one agent application.
You don't need an existing agent to join; we'll build the example together.

Platform teams also use Foundry to standardize and scale multiple use cases
across an organization. That's outside this workshop's scope. Here, we stay
with the developer's day-to-day work on one app.

</aside>

</section>

<section class="landing-section build-section" id="what-youll-build" markdown="1">

## What you'll build

A Shopping Assistant for an online store. Customers ask it about returns; it
checks the store's return policy, looks up stock, remembers earlier conversations,
and answers in a web chat. You'll trace and evaluate it along the way, and each lab
deploys a new version of the same agent.

<!-- solution-architecture -->

Shopping is just the example. The same Foundry building blocks are useful for
customer support, internal knowledge assistants, and other agentic applications.
You don't need a retail use case to take this workshop.

</section>

<section class="landing-section getting-ready" id="before-you-begin" markdown="1">

## Before you start

You'll need an Azure subscription and Python to run the exercises. Getting ready
walks you through the tools, Foundry project, and model deployment. You can read
the lessons before setting anything up.

[Check the prerequisites →](labs/00-getting-ready/01-prerequisites/index.md)
</section>

<section class="landing-section journey-section" id="core-journey" markdown="1">

<div class="journey-intro" markdown="1">

## The labs

Start with setup and deployment. Labs 02–05 build on the same assistant.
You can run web chat and latency diagnostics once your agent is deployed.
Clean up is optional.

</div>

<div class="journey-flow" markdown="1">

<ol class="journey-rail">
<li data-tone="info"><a href="labs/00-getting-ready/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#compass"/></svg></span><span class="journey-body"><h3>Getting ready</h3><p>Scenario, lab sequence, and prerequisites.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="positive"><a href="labs/01-hosted-agent/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#bot"/></svg></span><span class="journey-body"><h3>Your first hosted agent</h3><p>First conversation, LangGraph, and hosting.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="caution"><a href="labs/02-observability-and-evals/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#activity"/></svg></span><span class="journey-body"><h3>Observability and evaluation</h3><p>Tracing, evaluations, and insights.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="info"><a href="labs/03-tools-toolbox/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#tools"/></svg></span><span class="journey-body"><h3>Tools and integrations</h3><p>Foundry IQ, MCP, existing APIs, and Toolbox.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="positive"><a href="labs/04-memory/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#memory"/></svg></span><span class="journey-body"><h3>Memory</h3><p>Remember customers across conversations.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="caution"><a href="labs/05-basic-security-and-governance/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#shield"/></svg></span><span class="journey-body"><h3>Basic security and governance</h3><p>The security you get by following best practices.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="accent"><a href="labs/06-user-interface/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#chat"/></svg></span><span class="journey-body"><h3>Web chat experience</h3><p>Bring the assistant's capabilities into a customer experience.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="info"><a href="labs/07-latency/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#tune"/></svg></span><span class="journey-body"><h3>Latency diagnostics</h3><p>Diagnose slow requests in the memory-enabled shopping assistant.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
<li data-tone="positive"><a href="labs/08-clean-up/"><span class="journey-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#flag"/></svg></span><span class="journey-body"><h3>Clean up</h3><p>Optional: remove your agent and its access.</p></span><svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></a></li>
</ol>

Observability and evaluations are required from Lab 02 onward.

</div>
</section>
