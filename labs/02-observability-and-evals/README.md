# Lab 02 - Observability and evaluation

**Prerequisite:** [Lab 01](../01-hosted-agent/). This lab is required.

**About 45 minutes** · **Two parts** · **Deploys a new agent version**

## What you'll build

In Lab 01, you deployed a shopping assistant to Microsoft Foundry. In this lab,
you make its behavior visible, establish a quality baseline, and evaluate an
improved version with fixed judging criteria before adding tools or knowledge.

<!-- Keep this image in sync with website/overrides/diagrams/observability-evals.html. -->
![Tracing and evaluation overview: The learner sends a return question to the hosted assistant and follows its trace. Foundry runs a fixed set of questions against the assistant and evaluates the resulting responses and available trace evidence. The learner reviews the results and compares an improved agent version using the same judging configuration.](images/observability-evals.svg)

This lab has two parts:

| Sub-lab | Focus |
| --- | --- |
| [02.1 - Observability](01-observability/) | Trace and annotate a request, then monitor agent usage |
| [02.2 - Evaluations](02-evals/) | Review a baseline, establish return-workflow criteria, and compare an improved assistant |

When you finish, you will be able to distinguish three questions:

- **Traces:** What happened during this request?
- **Monitoring:** How often is the assistant used, and what resources does it consume?
- **Evaluations:** Was the assistant's response good enough?

## Before you start

Complete [Lab 01](../01-hosted-agent/) and have your deployed assistant available
in the [Foundry portal](https://ai.azure.com/).


## Exercises

1. [Trace and annotate a response, then monitor the assistant](01-observability/).
2. [Evaluate the assistant, review the results, and try a return-specific rubric](02-evals/).

Keep the same traces and evaluation baseline as you add capabilities in later labs.

[Start: Observability](01-observability/)
