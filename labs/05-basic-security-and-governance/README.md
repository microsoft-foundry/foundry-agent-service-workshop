# Lab 05 - Basic security and governance

**Prerequisite:** [Lab 04](../04-memory/).

**About 15 minutes** · **Reading and review** · **Nothing to deploy**

You haven't written any security code yet, but the shopping assistant is already
well protected. Each lab used the platform the way Foundry intends: sign in with
Microsoft Entra ID instead of keys, give every identity only the role it needs,
keep tools read-only, and split memory by signed-in user. Follow those practices,
and security comes along as a bonus.

This lab is a short review. You'll look back at what each lab gave you, see who
can reach what, and list the few things you'd add before real customers use the
assistant.

<!-- Keep this image in sync with website/overrides/diagrams/security-overview.html. -->
![Security practices in the workshop: The learner signs in with Microsoft Entra ID. Foundry checks access to the hosted assistant, whose identity gets the roles it needs. Tools mainly read information and memory is scoped to the signed-in user. The outdoor API uses a shared key, a gap to address before production.](images/security-overview.svg)

## What you'll learn

- Which security features you've been using since setup, and where each one lives.
- How the agent's own identity limits what it can reach, one role at a time.
- What could still go wrong, and which Foundry features close each gap.

## Review your security baseline

Read [Security in this workshop](01-security-in-this-workshop/). It walks through
each lab, the identities and roles involved, the main risks, and a checklist for
going to production.

**Check:** Can you name the one tool that uses a shared key instead of Microsoft
Entra ID, and what you'd do about it?

## Go further

For the full identity flow, role scopes, and threat model, see the
[security reference](../../docs/security.md).

[Next: Web chat experience](../06-user-interface/)
