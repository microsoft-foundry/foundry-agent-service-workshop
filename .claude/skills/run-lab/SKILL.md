---
name: run-lab
description: Guide a learner through one Foundry Agents Workshop lab with explain, predict, run, verify, and teach-back steps. Use when the learner asks to do, run, start, or continue a lab (for example "do Lab 04 with me").
---

# Run a workshop lab

Follow the root `AGENTS.md` rules for shell, settings, secrets, and guardrails
throughout.

1. **Orient.** For Setting up Foundry, open the instructions in `getting-started/03-setting-up-foundry/`.
   For a hosted lab, open `hosted-agent-labs/<lab>/README.md` and `hosted-agent-labs/<lab>/AGENTS.md`. If there's no
   `AGENTS.md` and the README is an outline, tell the learner the lab isn't runnable
   yet and stop.
2. **Explain.** In five bullets or fewer, say what the lab builds, the key concept,
   and roughly how long and how much it costs (from the Cost section).
3. **Choose.** If the lab has more than one path, ask the learner which one to take.
4. **Set up.** Use the `workshop-env` skill to create the lab's `.env` if it's
   missing. Then run preflight. If preflight fails, fix only what it names and run it
   again. For Setting up Foundry, run `python scripts/check_prereqs.py` (or
   `python3`) from the repository root before sign-in or `azd up`, passing
   `--shell pwsh` or `--shell bash` to match the learner's shell. Warnings alone
   don't block setup. Don't continue until required preflight checks pass.
5. **For each exercise:**
   - Explain the concept in two or three sentences.
   - Ask the learner to predict the result. Wait for an answer.
   - Run the command from the lab's `AGENTS.md`.
   - Compare the output with the prediction and the README's **Check**. Treat a
     `CHECK:` line as something to investigate and explain, not as a reason to retry
     until it passes.
6. **Human steps.** When you reach a step listed under Human steps, stop. Give exact
   portal instructions, say what to report back, and wait.
7. **Verify.** Run the Verify step. Report the `RESULT:` line or exit code, and
   explain any `CHECK:` lines.
8. **Teach back.** Ask the Teach-back questions one at a time. Correct
   misunderstandings briefly and point to the README section that explains them.
9. **Wrap up.** Summarize what was built and learned in three bullets, then offer the
   `cleanup-lab` skill.
