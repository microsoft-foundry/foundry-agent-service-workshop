# Lab 04 - Security and governance

**Prerequisite:** [Lab 03](../03-evaluations/).

**About 15 minutes** · **Reading and review** · **Nothing to deploy**

You haven't written any security code, and with a prompt agent you never will.
Foundry runs the agent, so your security decisions live in three places: who
can call or change the agent, what its tools can reach, and what its
instructions tell it to do. The labs already made careful choices in each:
you signed in with Microsoft Entra ID, every tool only reads data, and the one
API key stays inside a project connection.

This lab is a short review. You'll look back at what each lab gave you, see who
can reach what, and list the few things you'd add before real customers use the
assistant.

![Security practices in the prompt track: The learner signs in with Microsoft Entra ID to reach the prompt agent. Tool connections use the project identity or a key stored in the connection. Tools only read information, and the model deployment guardrail applies until you assign an agent guardrail. The outdoor API key and web search are gaps to address before production.](images/security-overview.svg)

## What you'll learn

- Which security features you've been using since setup, and where each one lives.
- The difference between what the agent *can't* do, because it has no tool for
  it, and what it *shouldn't* do, because its instructions say so.
- What could still go wrong, and which Foundry features close each gap.

## Review your security baseline

Read [Security in this workshop](01-security-in-this-workshop/). It walks through
each lab, the identities and roles involved, the main risks, and a checklist for
going to production.

**Check:** Your instructions say never to issue a refund. What actually stops
the agent from issuing one, and would that still hold if someone talked the
model out of its instructions?

## Go further

For the full identity flow, role scopes, and threat model, see the
[security reference](../../docs/security.md). It's written for the hosted track,
but the setup roles and shared tools are the same.

[Next: Lab 05 - Web chat experience](../05-user-interface/)
