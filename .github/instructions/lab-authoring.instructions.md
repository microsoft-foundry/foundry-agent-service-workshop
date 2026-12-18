---
applyTo: "getting-started/**,hosted-agent-labs/**,prompt-agent-labs/**"
description: "Rules for writing and editing workshop labs so they work for both step-by-step learners and learners using coding agents."
---

# Writing workshop labs

Every lab must work for two kinds of learners: people who follow the steps by hand,
and people who run the lab with a coding agent such as GitHub Copilot, Claude Code, or
Codex.

- Each runnable lab folder has a `README.md` (the lesson), an `AGENTS.md` (how to run
  it), and a `CLAUDE.md` containing only `@AGENTS.md`.
- `AGENTS.md` uses these headings, in order: Goal, Prerequisites and state, Settings,
  Steps, Human steps, Verify, Teach-back, Cost, Cleanup, Known issues, Don't. Keep it
  under about 80 lines. Copy the structure from `hosted-agent-labs/04-memory/AGENTS.md`.
- In the README, state portal-only actions as direct instructions to the learner;
  don't use internal labels such as `**HUMAN STEP:**`. Mark outcomes the learner
  checks with `**Check:**`.
- Put optional coding-agent guidance at the very end of the README, inside a
  collapsed `<details>` block with an "Optional: Do this lab with a coding agent"
  summary and one prompt the learner can paste. Keep the step-by-step lesson as
  the primary experience; the prompt should guide learning, not bypass it.
- Don't use literal placeholders such as `<your-agent-name>` without saying which
  command or portal page provides the value.
- Give every shell snippet a bash version and a PowerShell version, either in the
  README or in `AGENTS.md`.
- In `AGENTS.md`, mark every setting as secret or non-secret. Scripts load settings
  with `load_dotenv` and report a missing setting by name, never by value. Never add a
  step that prints a key, token, or connection string.
- Verify scripts print a final `RESULT:` line, and exit non-zero when a required check
  fails. Separate deterministic checks from model-dependent ones.
- Scope shared resources by `LAB_ID`, make labs safe to run again, and provide cleanup.
- Check preview SDK and CLI usage against Microsoft Learn before you publish.
- Follow `docs/supply-chain.md` when a lab adds or changes a package. Lessons install
  only from the lab's own files, with `uv pip install -r` for Python and `npm ci` for
  npm. They never ask learners to add a package by name, and they don't use
  `uv run --with-requirements`, which skips the hash checks.
- The Code checks workflow lints every Python file with ruff, including its security
  rules, and runs the unit tests of the locked lab folders. Keep unit tests runnable
  without Azure or a model. When you lock a folder that has tests, add it to
  `.github/workflows/code-checks.yml`.
