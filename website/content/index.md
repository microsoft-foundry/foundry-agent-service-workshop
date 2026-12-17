---
title: Home
template: home.html
heading: Build your agent<br><span>on Microsoft Foundry</span>
intro: "Build a Shopping Assistant on Foundry Agent Service, from first conversation to production."
primary_label: Choose your agent type
primary_href: "#choose-agent-type"
secondary_label: Get ready
secondary_href: labs/00-getting-ready/
---

<section class="landing-section agent-types" id="choose-agent-type" markdown="1">

## Choose your agent type

Each track builds the same Shopping Assistant. Pick the one that fits how you
want to build.

<ul class="agent-type-grid">
<li data-state="available" data-tone="accent"><a href="prompt-agents/"><div class="agent-type-top"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#spark"/></svg></span><h3>Prompt agents</h3><span class="content-badge">Available</span></div><p>You define the agent in Foundry with a model, instructions, and tools. Foundry runs the agent for you, so there's no code to host.</p><p class="agent-type-fit">Best when you want to start quickly with configuration instead of code.</p><span class="agent-type-link">Explore prompt agents <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></span></a></li>
<li data-state="available" data-tone="info"><a href="hosted-agents/"><div class="agent-type-top"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#cloud"/></svg></span><h3>Hosted agents</h3><span class="content-badge">Available</span></div><p>You bring agent code built with LangGraph or another framework, packaged as a container. Foundry hosts and scales it.</p><p class="agent-type-fit">Best when you already have agent code or need full control over its logic.</p><span class="agent-type-link">Explore hosted agents <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></span></a></li>
<li data-state="coming-soon"><a href="voice-agents/"><div class="agent-type-top"><span class="challenge-icon"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#mic"/></svg></span><h3>Voice agents</h3><span class="content-badge">Coming soon</span></div><p>Customers talk with the agent instead of typing. Foundry handles real-time speech in and out of the conversation.</p><p class="agent-type-fit">Best when customers need hands-free or phone-style conversations.</p><span class="agent-type-link">Explore voice agents <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="assets/icons.svg#arrow-right"/></svg></span></a></li>
</ul>

</section>

<section class="landing-section getting-ready" id="before-you-begin" markdown="1">

## Before you start

Every track starts with the same setup. You'll need an Azure subscription and
Python to run the exercises. Getting ready walks you through the tools, Foundry
project, and model deployment. You can read the lessons before setting anything up.

[Check the prerequisites →](labs/00-getting-ready/01-prerequisites/index.md)
</section>
