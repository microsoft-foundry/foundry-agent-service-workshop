# Coding agent setup

Want some help as you build? Set up a coding agent to read the instructions,
explain the code, and help you work through the labs. You stay in control of what
runs and what changes.

This page is **optional**. The coding agent is your development helper, not the
**shopping assistant** you're building. You can follow the labs yourself instead.

**About 10 minutes to read** · **Setup time varies** · **Entirely optional**

> [!IMPORTANT]
> Setup from a fresh machine has not yet been verified end to end. The repository
> includes configuration files; the checks below confirm what actually works in
> your session.

<div class="next-actions" markdown="1">

## Before you begin

1. **Check your prerequisites.** Have a local copy of the workshop and the tools
   listed in [Prerequisites](../01-prerequisites/).
2. **Choose one client.** Follow only the
   [setup path for your client](#choose-your-client).
3. **Check what works.** Use the [four capability checks](#check-your-capabilities)
   before asking the agent to help with a lab.

</div>

**Already have a setup?** Start with the capability checks. Install or change
only what is missing; don't reinstall working plugins or add duplicate tool
connections just to match a server name in this guide.

> [!CAUTION]
> Azure tools act with the identity they authenticate as. Use your Microsoft Entra
> sign-in, not API keys, and review actions before allowing them. Never paste
> secrets into chat or ask the agent to print `.env` contents. Setup checks do not
> authorize resource creation, model or agent calls, permission changes, or
> deletion.

## Prepare your workspace

Open the whole workshop folder and check your local tools and sign-ins.

- **Use the repository root.** Open the main workshop folder, not just one lab.
  VS Code is the recommended editor, as described in
  [Prerequisites](../01-prerequisites/#use-vs-code-recommended); the CLI clients
  below also work from a terminal.
- **Check Node.js.** Use [Node.js](https://nodejs.org/en/download) 22 or later for
  the CLI clients installed with npm and the
  [Azure Skills Plugin](https://github.com/microsoft/azure-skills#prerequisites).
  Check `node --version` and `npx --version` in your chosen shell.
- **Sign in to Azure.** Use `az login`. Use `azd auth login` as well for the
  later deployment exercises. Both commands work in Bash and PowerShell; you
  don't need to install both shells.
- **Review trust and connection prompts.** Your organization may restrict
  plugins, extensions, or MCP servers. Use its approved setup, and approve only
  the workspace and connections you trust.

Signing in to Copilot, Claude Code, or Codex does **not** sign you in to Azure.
MCP servers may also request their own connection approval or sign-in.

## Choose your client

Open only the path you use. A **client** is the app or command-line tool where
you talk to your coding agent. Follow its official installation and sign-in
instructions, then check the workshop connections below.

The **Azure Skills Plugin** supplies Azure guidance and tools. **MCP servers**
are the connections that let your agent use tools, such as a documentation
lookup. If your client's installation flow differs, follow the current
[Azure Skills installation guide](https://github.com/microsoft/azure-skills#install-in-60-seconds).

<details>
<summary>GitHub Copilot in VS Code</summary>

1. Follow [VS Code's Copilot setup](https://code.visualstudio.com/docs/copilot/setup)
   and open an agent-enabled chat in the repository.
2. Review the [recommended extensions](../../../.vscode/extensions.json).
   Install Azure MCP Server, which also installs its companion Azure skills
   extension. Foundry Toolkit is also recommended for Foundry tools and views.
3. Use **MCP: List Servers** in the Command Palette to review available servers.
   The repository's [VS Code MCP configuration](../../../.vscode/mcp.json) provides
   `microsoft-learn` and `foundry-mcp-remote`. Start the needed servers and approve
   connections or sign in when prompted. If an extension already provides working
   Foundry tools, do not add another copy.
4. Start a fresh chat and complete the capability checks. Discovery and MCP
   forwarding can depend on the VS Code version and selected agent harness;
   verify tools in the session you will actually use.

</details>

<details>
<summary>GitHub Copilot CLI</summary>

1. Install and sign in to [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli),
   then start it from the repository root.
2. The repository's [Copilot settings](../../../.github/copilot/settings.json)
   declare the Azure marketplace and enable `azure@azure-skills`. Review any
   installation or trust prompts, then run `/plugin list` inside Copilot.
3. If the plugin is missing, use `/plugin marketplace add microsoft/azure-skills`,
   then `/plugin install azure@azure-skills`. If installed but disabled, run
   `copilot plugin enable azure@azure-skills` in either Bash or PowerShell.
   Start a new session after enabling it. If policy blocks it, ask your
   administrator rather than bypassing the policy.
4. Use `/mcp list` to inspect servers. The Azure plugin supplies Azure MCP;
   the repository's [`.mcp.json`](../../../.mcp.json) supplies Microsoft Learn.
   Copilot CLI does not read `.vscode/mcp.json`.
5. Complete the capability checks. The repository's plugin declaration alone
   does not establish that the plugin is installed, enabled, and usable.

</details>

<details>
<summary>Claude Code</summary>

1. Install and sign in to [Claude Code](https://code.claude.com/docs/en/overview),
   then open the repository root and review its trust prompts.
2. Review the Azure plugin requested by
   [`.claude/settings.json`](../../../.claude/settings.json). If it is not installed,
   run `/plugin install azure@claude-plugins-official` inside Claude Code, review
   the plugin, and choose an installation scope. Follow any reload instructions.
3. Use `/plugin` to check the plugin's status and `/mcp` to inspect its Azure
   server and the Microsoft Learn server from [`.mcp.json`](../../../.mcp.json).
   Approve connections or sign in when prompted.
4. Start a fresh session and complete the capability checks.

</details>

<details>
<summary>Codex CLI</summary>

1. Install and sign in to [Codex CLI](https://developers.openai.com/codex/cli),
   then open the repository root and review its trust prompts.
2. Follow the [Azure plugin's Codex CLI instructions](https://github.com/microsoft/azure-skills#codex-cli):
   run `codex plugin marketplace add microsoft/azure-skills` in either Bash or
   PowerShell, then use `/plugins` inside Codex to find and install `azure`.
   Review its enabled state and follow any restart instructions.
3. The repository's [Codex configuration](../../../.codex/config.toml) provides
   Microsoft Learn. Verify that both documentation and Azure tools are available
   in the session, and approve connections or sign in when prompted.
4. Complete the capability checks. If workshop skills are not automatically
   discovered, use the [explicit-read fallback](#2-find-the-skills).

This path covers **Codex CLI**, not the Codex IDE extension. Do not assume CLI
plugin installation enables the same integration in the IDE. Check the current
[Codex plugin support](https://developers.openai.com/codex/plugins) before choosing
another surface; its workshop setup has not been verified here.

</details>

## Check your capabilities

Use a fresh chat or session from the repository root. Ask for each check
separately and inspect the tool activity, not just the final answer. These checks
do not create resources, call a model deployment, or require a Foundry project.
**Complete all four checks**, even if your client is already installed.

<details id="1-read-the-workshop-instructions" open>
<summary>Read the workshop instructions</summary>

Ask:

> Read the root AGENTS.md and labs/04-memory/AGENTS.md. Summarize the Memory
> lesson, list its human steps, and list the setting names it needs. Cite the files you read.
> Do not read .env files, run lab scripts, or call Azure.

**Check:** The agent reads the repository files and identifies the human steps
and setting names without printing values. Reading files is allowed; running the
lab is not part of this check.

</details>

<details id="2-find-the-skills">
<summary>Find the skills</summary>

Ask:

> Identify run-lab, workshop-env, cleanup-lab, and microsoft-foundry. Report where
> each comes from and what it is for, without running any workflow. If a workshop
> skill is not in your skill inventory, follow AGENTS.md and read its SKILL.md
> under .claude/skills instead. Tell me which skills were discovered automatically
> and which required that fallback.

**Check:** The agent can locate and explain all four. The three workshop skills
are in this repository; `microsoft-foundry` comes from the Azure plugin or skills
extension. Reading a workshop skill explicitly is a fallback, not proof of native
skill discovery. If the Azure skill is missing, return to your client's setup.
Do not copy the workshop skills into a second directory to resolve discovery.

</details>

<details id="3-use-microsoft-learn">
<summary>Look up Microsoft documentation</summary>

Ask:

> Use the Microsoft Learn MCP server to find current documentation about Foundry
> hosted agents. Give one documentation link and a short summary. Do not inspect
> Azure resources or run deployment commands.

**Check:** A documentation-tool call succeeds and its result supports the answer.
A link supplied from memory alone does not pass this check.

</details>

<details id="4-use-azure-tools-read-only">
<summary>Connect to Azure without making changes</summary>

Ask:

> Use Azure MCP to list the subscriptions available to my signed-in identity.
> Report only their display names and whether the tool call succeeded. Do not
> print account emails, IDs, credentials, or environment-variable values.
> Do not change the selected subscription, create resources, invoke a model or
> agent, assign roles, or delete anything.

**Check:** A live Azure tool call succeeds. An empty list is different from an
authentication error: if no workshop subscription is available, record that
access blocker and return to [Prerequisites](../01-prerequisites/).

This checks Azure connectivity, not Foundry project roles or model readiness;
the hands-on labs check those when the resources are available. Foundry tools
may be exposed through Azure MCP or a dedicated Foundry server, depending on
the client and installed version.

</details>

**You're ready when** all four checks pass and you know which Azure subscription
you can use. If a check fails, fix that specific gap rather than reinstalling
everything. Passing these checks does not guarantee that the agent will always
follow instructions or that every later lab will run.

<details>
<summary>If a setup check fails</summary>

- **A plugin, skill, or server is missing or disabled.** Check the repository
  folder, workspace trust, client version, and installation and enabled state.
  Restart if requested. Use the workshop skills' explicit-read fallback where
  needed. Repository settings do not override organizational policy.
- **The answer looks right, but no tool ran.** Repeat the relevant capability
  check and inspect the tool activity. An answer from memory alone doesn't prove
  that a server is disconnected.
- **Sign-in fails.** Check the client or MCP connection that reported the error.
  Azure CLI-backed tools use `az login`; deployment workflows also need
  `azd auth login`.
- **Access is denied or no workshop subscription is available.** Confirm the
  intended identity and subscription access with your administrator. Do not
  assign roles as a setup check.
- **The first Azure tool call is slow.** `npx` may be downloading the server.
  Check its status and errors before retrying or reinstalling.

**Windows: Git reports a path-too-long error**

If Git reports a path-too-long error while downloading the Azure plugin, run
`git config --global core.longpaths true` in either Bash or PowerShell, then retry
that installation.

This enables Git for Windows' long-path handling **for your user across
repositories**, not just this workshop. Review your organization's policy before
changing it. Other Windows applications can still have their own path limits.

</details>

<details>
<summary>Reference: Instructions, skills, and connections</summary>

- **Your client** is Copilot, Claude Code, or Codex: the tool you interact with.
- **Repository instructions** in `AGENTS.md` explain the lesson steps, human
  checkpoints, and safety rules.
- **Workshop skills** are reusable guides: `run-lab`, `workshop-env`, and
  `cleanup-lab` help with recurring workshop tasks.
- **Azure skills** come from the Azure Skills Plugin or extension, including
  `microsoft-foundry`.
- **MCP servers** connect the agent to documentation, Azure, and Foundry tools.

Skills give guidance; MCP servers give access to tools. Installing one does not
prove that the other is available or signed in. Configuration files alone do not
prove that the agent follows their instructions.

</details>

<details>
<summary>Reference: what the repository provides</summary>

These files are already in place. Do not recreate them.

| File | Purpose |
| --- | --- |
| [`AGENTS.md`](../../../AGENTS.md) and each available lab `AGENTS.md` | Shared workshop guidance and lab-specific run instructions |
| [`CLAUDE.md`](../../../CLAUDE.md) | Imports `AGENTS.md` for Claude Code |
| [`.github/copilot-instructions.md`](../../../.github/copilot-instructions.md) | Directs Copilot to the shared instructions |
| [`.claude/skills/`](../../../.claude/skills/) | The single source for the three workshop skills; discovery depends on the client |
| [`.github/copilot/settings.json`](../../../.github/copilot/settings.json) | Declares the Azure marketplace and plugin for Copilot CLI |
| [`.vscode/extensions.json`](../../../.vscode/extensions.json) | Recommended VS Code extensions |
| [`.vscode/mcp.json`](../../../.vscode/mcp.json), [`.mcp.json`](../../../.mcp.json), [`.codex/config.toml`](../../../.codex/config.toml) | Client-specific documentation/tool connections; these are not interchangeable formats |
| [`.claude/settings.json`](../../../.claude/settings.json) | Claude's Azure plugin setting and selected read/command denials |
| [`.vscode/settings.json`](../../../.vscode/settings.json) | Requires approval for selected secret-printing terminal commands in the VS Code workflow that honors these settings |
| [`.codex/rules/`](../../../.codex/rules/) | Codex rules denying selected secret-printing command prefixes |

These safeguards differ by client and are not comprehensive secret filters.
Copilot CLI does not inherit Claude's `permissions.deny` rules; its repository
settings currently configure the plugin, not equivalent command-denial rules.
The shared secret-handling instructions still apply to every path.

</details>

## Next steps

Once the checks pass, use this first prompt:

> Read AGENTS.md and labs/01-hosted-agent/README.md, plus any applicable lab
> instructions. Explain what I will build, what is already implemented, and the
> prerequisites and choices I need to resolve. Do not install anything, run
> terminal commands, or create or change Azure resources. Wait for me to confirm
> before starting the lab.

Then continue to **[Setting up Foundry](../03-setting-up-foundry/)** to prepare
the resources for the workshop. After setup, start
**[Your first agent](../../01-hosted-agent/)**. You'll use the same explain,
predict, run, and verify approach, with the coding agent there to help you learn,
not skip ahead.
