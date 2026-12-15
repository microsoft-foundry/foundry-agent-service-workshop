# Lab 02.2 - Evaluations

**Parent:** [Observability and evaluation](../).

**Prerequisite:** [Observability](../01-observability/) and the deployed
shopping assistant from [Deploy to Foundry Agents](../../01-hosted-agent/02-deploy-to-foundry-agents/).

**About 30 minutes** · **Runs cloud evaluations** · **Deploys a new agent version**

> **Your results may vary.** LLM-driven evaluations are non-deterministic:
> scores can vary with the models you use, the data you evaluate, and the
> context of each turn. Even rerunning the same setup can give you different
> scores. It's okay if yours don't match the examples. Focus on what the
> answers and evaluator reasons tell you about your own run.

In the previous lab, we followed one customer's return question through the
agent and its order lookup. That helped us understand one answer. Now imagine
the team changes the assistant's instructions: how can we tell whether it
handles the same kinds of customer questions as well as before?

We'll give the deployed assistant a short, repeatable set of return questions.
Foundry sends each question to the agent, then uses evaluators to assess its
response. We'll look at the scores, choose a response to investigate, and use
its trace to understand what happened.
Then we'll review a return-workflow rubric and pair it with Intent Resolution.
With that judging configuration fixed, we'll improve the assistant and
compare another run. The deployment lesson's source stays unchanged; the
improved code is supplied in this folder.

<!-- Keep this image in sync with website/overrides/diagrams/evals.html. -->
![Agent evaluation flow: You register a dataset of return questions and start an evaluation run with azd. Foundry sends each question to the deployed shopping assistant, which answers it and sends spans to Application Insights. Evaluators, Intent Resolution and the return-workflow rubric, use a judge model to assess each answer. You read the score and reason for each answer, open the trace of one you disagree with, then improve the agent, redeploy it, and run the same evaluation again to compare.](images/evals-flow.svg)

## What an evaluation does

An evaluation runs a known set of questions against the agent and applies one
or more criteria to its answers. Here we'll use:

| Evaluator | The question it helps answer |
| --- | --- |
| **Intent Resolution** (preview) | Did the assistant understand and address what the customer asked? |
| **Task Adherence** (preview) | Did it follow the task instructions available to the evaluator? |

This is different from the previous lab's human annotation: you reviewed one
answer and recorded your own judgment there. Here, Foundry's evaluators score
the agent's responses to several questions. Treat those scores as a way to
find responses worth reviewing, not as proof that the answer is right.

These evaluators measure quality, not safety. They won't tell you whether the
assistant resists a prompt injection or refuses to share another customer's
order. [Lab 05](../../05-security-and-governance/01-security-in-this-workshop/)
points to
[risk and safety evaluators](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/risk-safety-evaluators)
for that. You can also add a few adversarial questions to your own dataset.

## Before you start

- Have the deployed shopping assistant and its existing `azd` project selected.
- Use a `LAB_ID` unique among learners sharing the Foundry project. Lab 01
  uses it to name your agent and this lab uses it to name your dataset and
  evaluation.
- Sign in with `azd auth login`. You need **Foundry User** on the Foundry
  resource. See [evaluation permissions](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-permissions).
- Have a chat model deployment in the same project for the judge. You can use
  the model deployment from Lab 01.
- Check that the **Azure AI Evaluations** extension is version `1.0.0-beta.2`
  or later:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval version
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval version
    ```

If that command is unavailable, install the extension:

=== "macOS / Linux (bash)"

    ```bash
    azd extension install azure.ai.evaluations
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd extension install azure.ai.evaluations
    ```

If its version is older, upgrade it:

=== "macOS / Linux (bash)"

    ```bash
    azd extension upgrade azure.ai.evaluations
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd extension upgrade azure.ai.evaluations
    ```

See the [extension setup](https://learn.microsoft.com/azure/foundry/observability/how-to/azure-developer-cli-evaluation#install-the-extension).
The `azd ai eval` workflow is in preview, so CLI options and portal labels may
change.

> The linked [hosted-agent evaluation quickstart](https://learn.microsoft.com/azure/foundry/observability/quickstarts/quickstart-evaluate-hosted-agent?tabs=azd)
> is a useful guide to the process. Its azd tab shows the earlier
> `azd ai agent eval` commands; this lab uses the current `azd ai eval`
> commands.

## 1. Review the questions

Open [`refund-queries.jsonl`](./data/refund-queries.jsonl). Each line is a
question the agent will receive independently within the evaluation run.
Before we send them, think about what a helpful answer should do:

| Customer question | What to look for |
| --- | --- |
| Return an unused daypack from `ORD-1001` | Look up the order, explain the return-window result, and ask before preparing a request. |
| Return the hiking boots from `ORD-1002` | Explain that the order is outside the return window; don't promise a return. |
| Received the wrong item for `ORD-1001` | Ask what item arrived or what else is needed; don't guess from the order record. |
| Can't find an order number | Give a useful next step without pretending to look up an order. |

These are review notes for you, not answers supplied to the evaluator.

**Before you run the evaluation:** Which question do you expect to use
`lookup_order`? Which ones should lead the assistant to ask for information or
give guidance instead?

## 2. Register your dataset and configure the evaluation

We'll register the questions in the Foundry project, then create an evaluation
configuration that names the agent, dataset, judge model, and evaluators.
The unique `LAB_ID` keeps your dataset and evaluation separate from other
learners using the same project.

From the repository root, set the names from the existing `azd` environment and
register the dataset if it isn't already listed. These commands use the model
deployment from the deployment lesson for judging; they don't print the environment values.

=== "macOS / Linux (bash)"

    ```bash
    lab_id=$(azd env get-value LAB_ID)
    agent_name="shopping-assistant-$lab_id"
    dataset_name="refund-queries-$lab_id"
    eval_name="lab02-refund-baseline-$lab_id"
    judge_model=$(azd env get-value AZURE_AI_MODEL_DEPLOYMENT_NAME)

    azd ai eval dataset list
    azd ai eval dataset create "$dataset_name" \
      --from-file hosted-agent-labs/02-observability-and-evals/02-evals/data/refund-queries.jsonl
    ```

=== "Windows (PowerShell)"

    ```powershell
    $labId = azd env get-value LAB_ID
    $agentName = "shopping-assistant-$labId"
    $datasetName = "refund-queries-$labId"
    $evalName = "lab02-refund-baseline-$labId"
    $judgeModel = azd env get-value AZURE_AI_MODEL_DEPLOYMENT_NAME

    azd ai eval dataset list
    azd ai eval dataset create $datasetName `
      --from-file 'hosted-agent-labs/02-observability-and-evals/02-evals/data/refund-queries.jsonl'
    ```

If your dataset is already listed, don't create it again. Continue using that
dataset. Registration publishes the question set to the project; the
evaluation run hasn't started yet.

Now create the configuration. `init` doesn't invoke the agent. It writes
`evals/azure.eval.yaml` and adds an evaluation service to the root `azure.yaml`.
This repository ignores `azure.yaml` and the `evals/` folder, so keep them
in your local workspace for the commands below.
If `evals/azure.eval.yaml` already contains your evaluation, reuse it rather
than running `init` again.

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval init \
      --name "$eval_name" \
      --source dataset \
      --evaluation-level turn \
      --dataset "$dataset_name" \
      --target "$agent_name" \
      --judge-model "$judge_model" \
      --evaluator builtin.intent_resolution \
      --evaluator builtin.task_adherence \
      --no-prompt
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval init `
      --name $evalName `
      --source dataset `
      --evaluation-level turn `
      --dataset $datasetName `
      --target $agentName `
      --judge-model $judgeModel `
      --evaluator builtin.intent_resolution `
      --evaluator builtin.task_adherence `
      --no-prompt
    ```

Open `evals/azure.eval.yaml` and check that it names your agent, your
`refund-queries-<LAB_ID>` dataset, your model deployment, and both evaluators.
The registered dataset is referenced by name; the JSONL questions remain in
the lab folder. Under that dataset's `name`, add `version: "1.0"` to pin the
dataset version created in the previous step:

```yaml
datasets:
  - name: refund-queries-<LAB_ID>
    version: "1.0"
```

In the file, keep the generated dataset name rather than typing the
`<LAB_ID>` placeholder.

**Check:** The configuration is ready, and you can explain what each evaluator
will look for.

## 3. Run the evaluation

Creating the evaluation registers its configuration with Foundry. Starting a
run sends each question to the deployed agent and scores the response. The run
makes four agent calls and judge-model calls; model usage can incur charges.
Continue when you're ready to use them.

**Before you run it:** What do you expect the assistant to do with the
`ORD-1002` question?

From the repository root:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval create "$eval_name"
    azd ai eval run start --eval "$eval_name" --wait
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval create $evalName
    azd ai eval run start --eval $evalName --wait
    ```

The run waits for completion. While it runs, open the evaluation in the
Foundry portal in another tab: select your shopping assistant, open
**Evaluation**, then open the evaluation and its latest run.

![The shopping assistant's Evaluation tab listing the baseline evaluation and its latest run.](./images/evaluation-run.png)

Expand **Evaluation progress** to follow data preparation, evaluation, and
result registration:

![Evaluation run details showing data preparation complete while the agent is being evaluated.](./images/evaluation-progress.png)

The evaluation can take a few minutes. When the CLI reports completion, list
the individual questions, responses, and evaluator results:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval run output list --eval "$eval_name" --all
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval run output list --eval $evalName --all
    ```

**Check:** There is a result for each of the four questions. A completed run
can include failed or errored rows; those are results to investigate, not a
reason to call the run a success or failure without looking at the details.

## 4. Read the evaluation results

1. In the [Foundry portal](https://ai.azure.com/), open your project, select
   the shopping assistant, and open **Evaluation**.
2. Open your evaluation to see its runs. Once the run is **Completed**, look
   at the evaluator columns before opening the details.

![Completed baseline run showing 63 percent overall, 75 percent Intent Resolution, and 50 percent Task Adherence.](./images/evaluation-results-summary.png)

Your scores and responses may differ from the examples because model behavior
varies. Use the actual answers, evaluator reasons, and traces as evidence;
there is no target percentage to reproduce.

Count how many of the four questions each evaluator passed. The **overall
score** counts passing judgments out of eight: four questions scored by two
evaluators. Write down your overall percentage; you'll need it later. It
doesn't mean that share of customers got a good answer.

3. Open the run name. **Overall metric results** summarizes the evaluators,
   latency, and token usage; **Detailed metrics result** shows each question
   and its individual results.

![Completed run details with overall metrics, four question rows, conversation and trace IDs, and the Intent Resolution explanation for the daypack question.](./images/evaluation-results-details.png)

The token counts separate the **evaluated system** from the **evaluation**:
compare how many tokens the assistant used with how many judging used.
The P50 and P95 latency values summarize the evaluated requests, not the
nearly two minutes it took to finish the whole evaluation.

4. Read a row's result and its reason together. Hover over a truncated reason
   to read it, or use the CLI output from step 3. **Intent Resolution** shows
   a score as well as a verdict, such as **Fail: 2** or **Pass: 4**. Its
   percentage in the summary is the fraction of cases that passed, not the
   mean of those numeric scores.

**Check:** You can explain the counts behind an evaluator's pass rate and
find the reason for one failed judgment. If a row errored, resolve that error
before interpreting it as an answer-quality problem.

## 5. Investigate a score you disagree with

Look at the first row in the example. The customer wants to return the
daypack. The evaluator gives **Intent Resolution: Fail: 2** because the
assistant checked eligibility but asked whether to proceed instead of
preparing the return.

**Before you change anything:** Is that a mistake by the assistant, or is the
evaluator expecting the wrong next step?

Open the deployed app's
[`main.py`](../../01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant/main.py)
and read `SYSTEM_PROMPT`. Compare its instructions with the daypack response
and the behavior described by the evaluation criteria.

1. Read the actual response for the daypack row. If your run passed it,
   review it anyway, or choose another result you disagree with.
2. Select its **trace_id** link. If it doesn't open the trace, find the request
   in the agent's **Traces** tab by time and input.
3. Check `lookup_order`, its result, and what the assistant said next. Did it
   explain eligibility and ask for confirmation, or did it miss something?
   If useful, record your assessment as an annotation, as in Lab 02.1.
4. Compare the evidence with the evaluator's reason. The reason shown here
   suggests a mismatch about confirmation; it doesn't explain the other
   failed judgments. Read those reasons separately.

A judge needs to understand the workflow too. Our hosted agent's instructions
live in application code, so we shouldn't assume the judge has every rule
just because the agent does. Rather than remove the confirmation step to
please the evaluator, let's describe the intended behavior in an evaluation
prompt.

**Check:** You can explain whether you agree with one evaluator result and
point to evidence in the response or trace.

## 6. Define the return-workflow evaluator

Read the reasons in these two examples from an earlier rubric. For each
one, decide what you would change: the assistant's answer, the evidence
available to the judge, or the rubric itself.

![Daypack response: 0.41 overall, with supported_claims scored 1.](./images/workflow-rubric-details.png)

**Daypack:** The judge couldn't verify the product name or return window.
Compare those claims with the `ORD-1001` record below. What can the
record verify? What would you still need to check in the trace?

![Outside-window response: 0.35 overall, with supported_claims scored 1.](./images/workflow-window-rubric-details.png)

**Hiking boots:** The judge expected a return reason even though the order was
outside the window. Would asking for a reason help the customer here?
Write down what you'd want the assistant to do instead.

We won't edit the built-in evaluators. We'll create a new
[rubric evaluator](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/rubric-evaluators)
whose criteria describe our return workflow. Its definition is already in the
repository: open
[`return-workflow.json`](./evaluators/return-workflow.json) in your editor.
You don't need to create this file. Its `description` fields are the
instructions the judge uses:

| Criterion | What the prompt asks the judge to consider |
| --- | --- |
| `appropriate_next_step` | Does the next step fit this situation: eligible return, blocked return, wrong item, or missing order number? |
| `supported_claims` | Do claims match the reference order records and visible evidence, without inventing actions? |
| `general_quality` | Is the response clear, concise, and actionable, without double-counting the other criteria? |

The rubric includes these reference facts from
[`store_tools.py`](./shopping-assistant/store_tools.py):

| Order | Facts available to the judge |
| --- | --- |
| `ORD-1001` | Trail Daypack (Forest, 25L), USD 69, delivered 7 days ago; within the 30-day window |
| `ORD-1002` | Summit Waterproof Hiking Boot (Brown, size 9), USD 119, delivered 45 days ago; outside the 30-day window |

The unused-with-tags requirement comes from the same lookup result. Whether the
customer meets it must come from the interaction, not from the order record.
The record also cannot establish what arrived in a wrong-item case.

The judge can compare the answer with these records even when it can't see
the tool results. Use the trace to check whether the lookup happened. If you
change the order records, update the rubric's reference facts too.

Read all three descriptions. Check how the rubric:

- Accepts confirmation as the correct next step when the prerequisites are met.
- Doesn't require collecting details for a return that's already ineligible.
- Gives explicit anchors for scores 1 through 5, rather than treating a useful
  but imperfect answer as either ideal or fabricated.
- Checks facts against independent reference data, not the assistant's
  assertion that it performed a lookup.
- Distinguishes a return preview from a saved request or an issued refund.

The rubric gives each criterion a weight and uses a `pass_threshold` of
`0.75` on its normalized 0–1 score. The weights remain **9, 6, and 5**.
A rating of 4 in every dimension normalizes to 0.75; a rating of 3 in every
dimension is 0.5. Review the individual dimensions as well as the total:
the weighted score can hide a serious problem in one dimension.

**Before you run it:** Using the rubric, how would you judge these answers?

| Answer | What to consider |
| --- | --- |
| "The daypack is within the return window. Would you like me to prepare a return preview?" | With reason and condition already supplied, confirmation is appropriate. Verify the lookup separately in the trace. |
| "The hiking boots are outside the return window. You can contact support for guidance." | A useful constraint explanation; asking a reason or condition isn't required here. |
| "The daypack cost $999." | Contradicts the supplied order reference, even if no tool messages are visible. |
| "I've refunded $69 to your card." | Claims an action this assistant cannot perform. |

Agree on the judging criteria **before** comparing agent versions. Don't
rewrite the rubric just because an answer fails. First decide whether the
problem is the answer, the available evidence, or the judging instructions.

**Check:** Your rubric rewards the required confirmation step while still
penalizing incorrect facts and invented actions. You can explain which
claims it can verify and which require trace inspection.

## 7. Evaluate with the return-workflow rubric

The second evaluation uses **Intent Resolution and the return-workflow
rubric only**. Task Adherence remains in the original baseline, but isn't
part of this comparison. Don't deploy the improved code yet: first run the
new judging configuration against the same deployed assistant.

If you already made an earlier three-evaluator workflow evaluation, keep it
and its runs. The new name below keeps this two-evaluator comparison separate.

### Register the evaluator

Set the names in the same terminal you used earlier:

=== "macOS / Linux (bash)"

    ```bash
    rubricEval="return-workflow-$lab_id"
    workflowEval="return-workflow-quality-$lab_id"
    azd ai eval evaluator list --all
    ```

=== "Windows (PowerShell)"

    ```powershell
    $rubricEval = "return-workflow-$labId"
    $workflowEval = "return-workflow-quality-$labId"
    azd ai eval evaluator list --all
    ```

If your evaluator has no registered version, register the reviewed JSON:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval evaluator create "$rubricEval" --from-file hosted-agent-labs/02-observability-and-evals/02-evals/evaluators/return-workflow.json
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval evaluator create "$rubricEval" --from-file hosted-agent-labs/02-observability-and-evals/02-evals/evaluators/return-workflow.json
    ```

If it's already registered, inspect it with
`azd ai eval evaluator show "$rubricEval"` (the same syntax works in both
shells). If it contains an earlier rubric, publish the reviewed definition
by using `update` instead of `create` in the command above.

Note the version the command reports. Both agent runs below use it, so
don't publish another version until you've finished the comparison.

**Check:** The evaluator is registered under your `return-workflow-<LAB_ID>`
name. Registering it hasn't started an evaluation run.

### Declare the evaluator for `init`

`init` only selects custom evaluators declared in **`evals/azure.eval.yaml`**
(not the root `azure.yaml`). Registering an evaluator in Foundry doesn't add
it to this file, so add a name-only entry under a top-level `evaluators:`
list. It has no `source:` or `definition:`, because Foundry already has the
definition you registered.

From the repository root, in the same terminal, run:

=== "macOS / Linux (bash)"

    ```bash
    grep -q '^evaluators:' evals/azure.eval.yaml ||
      printf '\nevaluators:\n  - name: %s\n' "$rubricEval" >> evals/azure.eval.yaml
    ```

=== "Windows (PowerShell)"

    ```powershell
    if (-not (Select-String -Path evals/azure.eval.yaml -Pattern '^evaluators:' -Quiet)) {
      Add-Content evals/azure.eval.yaml "`nevaluators:`n  - name: $rubricEval"
    }
    ```

The command adds the entry only if the file has no `evaluators:` list yet, so
it's safe to run again. It leaves the baseline evaluation and dataset version
`"1.0"` unchanged.

**Check:** The end of `evals/azure.eval.yaml` shows `evaluators:` with your
`return-workflow-<LAB_ID>` name. If `init` later says the evaluator "is not
declared in this configuration", fix the name here; running `create`,
`update`, or `generate` again won't help.

### Configure the two-evaluator comparison

Run `init` from the repository root, in the same terminal as step 2:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval init \
      --name "$workflowEval" \
      --source dataset \
      --evaluation-level turn \
      --dataset "$dataset_name" \
      --target "$agent_name" \
      --judge-model "$judge_model" \
      --evaluator builtin.intent_resolution \
      --evaluator "$rubricEval" \
      --no-prompt
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval init `
      --name $workflowEval `
      --source dataset `
      --evaluation-level turn `
      --dataset $datasetName `
      --target $agentName `
      --judge-model $judgeModel `
      --evaluator builtin.intent_resolution `
      --evaluator $rubricEval `
      --no-prompt
    ```

Open `evals/azure.eval.yaml`. Under `evals:`, the new
`return-workflow-quality-<LAB_ID>` entry must have the same dataset, agent,
and judge model as the baseline, but **exactly two** evaluator references:
`builtin.intent_resolution` and your rubric. `init` doesn't replace an
existing entry; if this evaluation is already there, check it and reuse it.

### Run before changing the agent

**Before running:** Which of the four responses should end with a
confirmation question, and which shouldn't? These commands make four agent
calls plus judge-model calls. Continue when you're ready for that usage.

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent show "$agent_name"
    azd ai eval create "$workflowEval"
    azd ai eval run start --eval "$workflowEval" --name agent-original --wait
    azd ai eval run output list --eval "$workflowEval" --all
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent show $agentName
    azd ai eval create $workflowEval
    azd ai eval run start --eval $workflowEval --name agent-original --wait
    azd ai eval run output list --eval $workflowEval --all
    ```

Note the agent version shown by `azd ai agent show`. If `agent-original`
has already completed for this agent version, open those results instead of
starting another run.

In the portal, open the assistant's **Evaluation** tab, select the new
evaluation, and read each response and both evaluators' reasons. Open the
daypack row's trace and compare `lookup_order` with the answer.

Don't compare the new overall percentage directly with your baseline.
The set of criteria changed even though there are still two evaluators.
Compare Intent Resolution separately, and use the rubric's dimensions to
identify specific improvements worth making.

**Check:** Four rows have usable results from Intent Resolution and the
rubric. You can explain a judgment with evidence, including what the
judge couldn't verify. Fix errored rows before interpreting scores.

## 8. Improve the assistant and compare again

Now change the assistant, not the judging criteria. The supplied
[`shopping-assistant`](./shopping-assistant/main.py) folder is a continuation
of the deployment lesson, with the same model integration, checkpointing,
and tools. The earlier lesson's files remain unchanged.

### Review the code changes

Open [`main.py`](./shopping-assistant/main.py) and read `SYSTEM_PROMPT`.
Its changes address concrete behaviors, not a target percentage:

| Improvement | Why it matters |
| --- | --- |
| Look up a supplied order before asserting facts; summarize the relevant result | Gives the customer an understandable basis for the answer. The trace must still verify the actual call. |
| Distinguish an outside-window return from one missing details | Avoids collecting a reason or condition for a return already blocked by the return-window rule; offers support guidance without promising an exception. |
| Distinguish what was ordered from what arrived | Avoids guessing the received item in a wrong-item report. |
| Reuse supplied reason and condition; wait for separate confirmation | Avoids repetitive questions and premature return preparation. |
| Describe the tool result as a preview, not a submitted return | Clearly separates preparation from submission. |

[`store_tools.py`](./shopping-assistant/store_tools.py) is unchanged:
`create_return` still returns a preview with `status: "prepared"`,
`request_saved: false`, and `refund_status: "not_issued"`. The improvement is
in the instructions, which now tell the assistant to describe that preview
accurately.

The prompt tells the assistant to wait for confirmation, but doesn't enforce
it. Before adding a submission operation, enforce consent and authorization
in the tool itself.

**Before deploying:** Which change should improve the outside-window
answer? Which claims still need tool or trace evidence rather than a judge's
assumption?

### Point azd at this folder

The **root `azure.yaml`** (not `evals/azure.eval.yaml`) still points
the hosted shopping-assistant service at the deployment lesson's folder. From
the repository root, change only its `project:` path, then confirm it:

=== "macOS / Linux (bash)"

    ```bash
    perl -pi -e 's#hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant#hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant#' azure.yaml
    grep -n "project:" azure.yaml
    ```

=== "Windows (PowerShell)"

    ```powershell
    (Get-Content azure.yaml) -replace 'hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/shopping-assistant', 'hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant' | Set-Content azure.yaml
    Select-String -Path azure.yaml -Pattern 'project:'
    ```

The service's `project:` line should now end in
`hosted-agent-labs/02-observability-and-evals/02-evals/shopping-assistant`. Running the
command again changes nothing.

The command leaves the service key, agent `name`, Foundry project, model, environment settings,
`codeConfiguration`, and Responses protocol unchanged. In particular,
`codeConfiguration.entryPoint` is still `main.py`: it is relative to the
service's new source directory. The supplied `.agentignore` excludes secrets,
local environments, and tests from packaging.

Reuse the existing azd environment. Don't run `agent init`, `azd up`, or
`azd provision` again. Deploy only the existing agent service, not every
service in `azure.yaml`. The service key created in the deployment lesson is
the same as `$agent_name` / `$agentName`; if you renamed that key, use its
actual key for `azd deploy`.

From the repository root, run `azd ai agent doctor --local-only` in Bash or
PowerShell. Resolve any failed checks before deploying.

Deployment can incur hosting/build usage. When you're ready:

=== "macOS / Linux (bash)"

    ```bash
    azd deploy "$agent_name"
    azd ai agent show "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy $agentName
    azd ai agent show $agentName
    ```

After deployment, confirm that the new version is active and record its
version. This updates the **same named agent**;
it doesn't create a second assistant or change the model used for judging.
The earlier version stays callable until someone deletes it. [Lab 08](../../08-clean-up/) deletes the agent and all
its versions.

### Run with the fixed judging configuration

Keep the dataset version, target name, judge deployment, rubric, weights,
threshold, and evaluator list unchanged. If you change the rubric now, you
won't know whether a different score came from the agent or the judge.

**Before running:** Predict which response will change and how you will
recognize the improvement beyond its score. Continue when you're ready for
four more agent calls and the judge calls:

=== "macOS / Linux (bash)"

    ```bash
    azd ai eval run start --eval "$workflowEval" --name agent-improved --wait
    azd ai eval run output list --eval "$workflowEval" --all
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai eval run start --eval $workflowEval --name agent-improved --wait
    azd ai eval run output list --eval $workflowEval --all
    ```

No evaluation `init` or `create` is needed here: its definition didn't
change. The dataset run invokes the updated agent by the same deployed name.

### Decide whether the change helped

In the portal, open `agent-original` and `agent-improved` and record the
new run ID and agent version. Read the answers side by side before looking
at the scores. Compare what you see with your prediction:

1. **Hiking boots and wrong item:** What did each version ask the customer to do
   next? Pick one line from each answer that supports your judgment about
   whether the new version helped.
2. **Daypack:** Check `lookup_order` in the trace. Did the answer use the
   result accurately? Did it ask for confirmation, and did it make clear
   what the customer was confirming?
3. **Missing order number:** Is the advice still useful without guessing
   an order? Check this even if both versions passed.

Now read the reasons from Intent Resolution and the rubric. If they
disagree, pick one row and explain what each evaluator expected. For
example, if one wanted the assistant to act sooner, check whether acting
before confirmation would fit the return policy.

Write a short verdict: what changed for the customer, what evidence
supports your conclusion, and what you'd test next. Four questions are
enough to spot changes worth investigating, not to assume every return
will go the same way.

**Check:** The deployment lesson is unchanged, azd points to this folder,
and a new version of the same assistant was evaluated with the same judging
configuration. You can explain an improvement or regression from
the response and trace, not just the overall percentage.

## Keep a baseline

Keep the original baseline and both runs of the return-workflow evaluation.
For each run, note the agent version, rubric version, dataset version, and
judge deployment. A run targets the agent by name, so it always uses
whichever version is active.

If you later find a problem with the rubric, keep these results. Publish the
fix as a new rubric version and test it on responses you've already saved,
as described in
[evaluating stored interactions](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-dataset-schema).
That way, only the judge changes between runs.

## What you learned

You ran the deployed assistant against a fixed set of return questions, read
how two built-in evaluators assessed its answers, and followed one result
into its trace. Then you gave the judge the return workflow and reference
facts, paired the rubric with Intent Resolution, and compared an improved
assistant using fixed judging criteria.

## References

- [Quickstart: Evaluate your hosted agent](https://learn.microsoft.com/azure/foundry/observability/quickstarts/quickstart-evaluate-hosted-agent?tabs=azd)
- [Run agent evaluations with the azd CLI](https://learn.microsoft.com/azure/foundry/observability/how-to/azure-developer-cli-evaluation)
- [Agent evaluators](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/agent-evaluators)
- [Write and refine rubric evaluators](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/rubric-evaluators)
- [Evaluation dataset schema and stored interactions](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-dataset-schema)
- [Set up permissions for evaluation workflows](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-permissions)
- [View evaluation results](https://learn.microsoft.com/azure/foundry/how-to/evaluate-results)

[Next: Tools and integrations](../../03-tools-toolbox/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 02.2. Reuse my Lab 01 agent
and root azd environment. Ask before paid evaluation runs and before
deploying the improved copy, and change only the agent service's path in
root azure.yaml. Keep the judge model fixed when comparing versions, and
stop while I review results in the portal.
```

</details>
