# Lab 06 - Clean up

**Prerequisite:** You're done with the prompt-agent labs you intended to run.

**About 10 minutes** · **Deletes only your prompt-track resources**

Remove your prompt agent and its learner-owned Toolbox connection, if you
created one. If you want to compare future runs against your Lab 03 baseline,
do that before deleting the agent.

## Before you start

Find your agent name and, if you completed Lab 02.5, the exact Toolbox
connection name you used. In a shared project, check that each carries
your unique `LAB_ID`. Confirm no other learner uses them. Don't delete the
shared project or model deployment, the policy knowledge base or its Search
connection, the Toolbox itself, or any of the three setup connections.

## 1. Delete the agent

In the [Foundry portal](https://ai.azure.com/nextgen), open **Build** >
**Agents**. In the row for your prompt agent, choose **Delete** and review
the confirmation before proceeding. This removes the agent you used for the
lab, including its versions.

**Check:** Your agent no longer appears in the list. Leave other agents in
place, including any you created for the hosted track.

## 2. Delete your Toolbox connection

If you created a Toolbox connection in Lab 02.5, open the project's
**Connected resources** and delete only your `shopping-toolbox-<LAB_ID>`
connection. If you reused someone else's connection, leave it in place.

**Check:** Your resources no longer appear in their lists. The shared
Toolbox and `workshop-search`, `refund-policies-kb`, `inventory-mcp`, and
`inventory-api` connections are still there.

## What cleanup leaves behind

These steps don't delete the Lab 03 dataset or evaluation results, historical
telemetry, your local azd files, or the Lab 05 web chat settings in
`hosted-agent-labs/06-user-interface/.env`. That file still names your deleted
agent; rerun hosted Lab 06 step 2 if you use the web chat again. If you ran shared setup in an environment
that only you use and are done with every track there, review the
[setup teardown steps](../../hosted-agent-labs/08-clean-up/#5-delete-the-setup-resources-your-own-environment-only)
separately. Never tear down a workshop environment that others still use.

## References

- [Workshop setup and shared resources](../../getting-started/03-setting-up-foundry/)
- [Hosted track cleanup](../../hosted-agent-labs/08-clean-up/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

> Guide me through `prompt-agent-labs/06-clean-up` using the cleanup-lab skill.
> Confirm ownership and wait for my permission before each deletion.

</details>
