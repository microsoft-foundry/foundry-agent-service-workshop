# Prerequisites

Let's get you ready to build your shopping assistant. Start by checking your
Azure access and the tools on your computer. You don't need to create any cloud
resources yet; the first-agent instructions will walk you through that.

**About 5 minutes to read** · **Setup time varies** · **No cloud deployment here**

<div class="next-actions" markdown="1">

## Before you begin

1. **Check your Azure access.** Confirm which
   [subscription and resources](#check-your-azure-access) you can use.
2. **Check your permissions.** Review the [roles you need](#check-your-permissions)
   and ask your administrator about anything missing.
3. **Check your local tools.** Choose your editor and shell, then check the
   [tools you'll use](#check-your-local-tools).
4. **Check app-registration requirements.** Ask your tenant administrator
   whether new app registrations need a service management reference or other
   required metadata, and get the value before setting up Foundry.

</div>

Work through all four checks, then use **Check your setup** to confirm your
tools are ready.

## Check your Azure access

The assistant runs in Microsoft Foundry and uses a chat model to answer the
customer. Here's what that needs:

| What you'll use | What it does | What to check now |
| --- | --- | --- |
| Azure subscription | Holds the resources and their costs | Confirm you have an approved subscription for the workshop |
| Foundry project | Provides the workspace for your agent and model access | Find out whether you'll reuse a project or create one |
| Chat model deployment | Generates the assistant's replies | Check whether a model is provided or needs to be created |

You don't need a Foundry project or model deployment in advance.
[Setting up Foundry](../03-setting-up-foundry/) can create them or reuse existing
ones. Its default chat model is `gpt-6-luna`; during setup, you can pick
another chat model that your subscription has quota for. Review the model's
region, quota, and cost requirements there before creating resources.

## Check your permissions

Azure roles control what you and the assistant are allowed to do. The first-agent
setup uses these roles:

| Who needs access | Role | Where it applies |
| --- | --- | --- |
| The person creating new resources with `azd provision` | Contributor | Azure subscription |
| The same person, while setup assigns roles | Role Based Access Control Administrator, User Access Administrator, or Owner | Azure subscription |
| You, when running the assistant | Foundry User | Foundry account |
| The project's managed identity | Foundry User | Foundry account |
| The person deploying the agent from source | Foundry Project Manager | Foundry project |

The project's **managed identity** is its own Azure identity, separate from your
sign-in. It needs access too.

If you're creating resources, Contributor on just a resource group is not enough:
this setup runs at subscription scope. Use a dedicated workshop subscription or
ask an administrator to create the resources for you.

Setup also assigns roles to you and to the services it creates. Of the three
roles that allow that, Role Based Access Control Administrator has the fewest
other rights. An administrator can add a condition that limits which roles it can
assign. If you can't assign roles,
[Setting up Foundry](../03-setting-up-foundry/#role-grants-and-administrator-help)
shows how to let an administrator assign them for you.

For existing resources, check access now. For new resources, check both Foundry
User grants after creation, before you run the assistant. Confirm the
project-level deployment role before following
[Deploy your agent](../../hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/).
Ask an authorized administrator to assign any missing roles. See Microsoft's
[source-deployment permissions](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/deploy-hosted-agent-code#required-permissions)
for the deployment requirement.

Setup also registers Microsoft Entra ID apps for the inventory MCP server and
the local web chat, and makes you their owner. Most tenants let every user
register apps. If yours doesn't, ask an administrator for the
[Application Developer](https://learn.microsoft.com/entra/identity/role-based-access-control/permissions-reference#application-developer)
role, the narrowest Entra role that can register apps, or ask them to run setup
for you. Some tenants also require a service management
reference on new apps.
[Setting up Foundry](../03-setting-up-foundry/#role-grants-and-administrator-help)
shows how to add one. Setting `WORKSHOP_DEPLOY_INVENTORY_APPS` to `false` skips
the inventory registration and services, which the
[tools lessons](../../hosted-agent-labs/03-tools-toolbox/) need. Setting
`WORKSHOP_DEPLOY_WEBCHAT_AUTH` to `false` skips the web chat registration, which
the [web chat lesson](../../hosted-agent-labs/06-user-interface/) needs.

Later steps add a few more roles, and setup assigns most of them.
[Security in this workshop](../../hosted-agent-labs/05-security-and-governance/01-security-in-this-workshop/#the-roles-youll-need)
lists every role and who sets it up.

## Check your local tools

Choose an editor and one shell, then check Git, Python, and the Azure tools.

### Use VS Code (recommended)

We recommend [Visual Studio Code](https://code.visualstudio.com/) as your editor
for the workshop. It gives you one place to edit code, run terminal commands,
and debug the assistant. Another editor is fine, too.

Add Microsoft's [Python extension](https://marketplace.visualstudio.com/items?itemName=ms-python.python)
for Python code suggestions and debugging. You'll still need to install Python
itself, as described below.

### Choose one shell

A **shell** is where you enter commands. We're updating the labs so you can
choose **PowerShell or Bash** and use it throughout the workshop. You won't need
to install both shells.

- **[PowerShell](https://learn.microsoft.com/en-us/powershell/scripting/install/installing-powershell).**
  This is separate from the older Windows PowerShell
  that may already be on your computer.
- **[Bash](https://www.gnu.org/software/bash/).** A shell commonly available on
  macOS and Linux.

### Install the shared tools

These tools are needed whichever editor and shell you choose. Install anything
that's missing; you don't need to reinstall tools that already meet the versions
below.

#### Get the workshop code

- **[Git](https://git-scm.com/downloads).** Downloads a local copy
  of the workshop code so you can work with it on your computer.

#### Run the assistant on your computer

- **[Python](https://www.python.org/downloads/).** Runs the
  assistant. The labs use Python 3.14, matching the assistant's runtime in
  Foundry.
- **[uv](https://docs.astral.sh/uv/getting-started/installation/).**
  Creates Python environments and installs packages. It can install
  Python 3.14 if you don't already have it.
- **pip - a recent version that supports `--group`.** Installs the Python
  packages the assistant needs.
- **[Node.js](https://nodejs.org/en/download), with npm.** Runs the
  local web chat and supports the optional coding-agent tools.

[Create your agent](../../hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/) explains
how to create a separate Python environment for the assistant and install its
packages. You don't need to do that yet.

#### macOS on Intel

The `cryptography` version used by the local agent, human-review script,
latency runner, and memory-deletion script has no Intel macOS wheel. The last
release with one has known security vulnerabilities, so the workshop doesn't
use it. Use a Linux or Windows environment for those steps. Macs with Apple
silicon are unaffected.

For example, you can [create a GitHub Codespace](https://docs.github.com/en/codespaces/developing-in-a-codespace/creating-a-codespace-for-a-repository)
for this repository. Check the tools on this page and sign in to Azure in its
terminal, then do the workshop setup and these steps there so the local `azd`
settings are available when you need them. Codespaces can incur compute and
storage charges.

#### Windows on Arm

The `cryptography` and `tiktoken` versions used by the labs don't publish
Windows Arm64 wheels. The labs install wheels only, so their dependencies
can't be installed with Arm Python. Tell `uv` to use the x64 build of Python
3.14 instead. Windows runs it under x64 emulation.

Set the preference in your current PowerShell terminal and save it for your
Windows user account:

=== "macOS / Linux (bash)"

    This workaround is only needed on Windows on Arm.

=== "Windows (PowerShell)"

    ```powershell
    $env:UV_PYTHON_ARCH = 'x86_64'
    [Environment]::SetEnvironmentVariable('UV_PYTHON_ARCH', 'x86_64', 'User')
    $env:UV_PYTHON_ARCH
    ```

**Check:** The final command prints `x86_64`. The first line updates this
terminal; saving the user setting alone doesn't change terminals that are
already running. If a new terminal doesn't inherit the setting, run the first
line there too. This preference affects Python versions that `uv` selects in
all your projects.

This setting doesn't change an existing virtual environment. If you've already
created the repository-root `.venv` with Arm Python, rename it to
`.venv-arm64-backup` (choose a different name if that one exists). Then return
to [Create your agent](../../hosted-agent-labs/01-hosted-agent/01-create-langgraph-agent/) and
create the environment and install its requirements again. The app's `.env`
file is separate; don't replace it.

After creating the environment, run
`.\.venv\Scripts\python.exe -c "import sysconfig; print(sysconfig.get_platform())"`
from the repository root. **Check:** It prints `win-amd64`.

[Host the agent in Foundry](../../hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/)
uses a separate app virtual environment at
`hosted-agent-labs\01-hosted-agent\02-deploy-to-foundry-agents\shopping-assistant\.venv` for
local `azd ai agent run` startup. On Windows on Arm, follow its
[Windows on Arm local startup](../../hosted-agent-labs/01-hosted-agent/02-deploy-to-foundry-agents/#windows-on-arm-local-startup)
steps to prepare or replace that app environment with x64 Python 3.14 and check
that it reports `win-amd64`.

To undo the setting, remove the `UV_PYTHON_ARCH` user environment variable in
Windows Settings under **Edit environment variables for your account**, then
remove it from any terminal where you set it with
`Remove-Item Env:\UV_PYTHON_ARCH`.

#### Connect to Azure

- **[Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli)
  (`az`).** Lets you sign in and work with Azure resources
  from your terminal.
- **[Azure Developer CLI](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/install-azd)
  (`azd`).** Sets up the Foundry project and deploys the
  assistant.
- **[Projects extension](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/install-cli-foundry-extensions)
  (`azure.ai.projects`).** Adds project and model setup to `azd`.
- **[Agents extension](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/install-cli-foundry-extensions)
  (`azure.ai.agents`).** Adds agent deployment to `azd`.

The two extensions are add-ons for `azd`, not separate applications.

## Package installation troubleshooting

The labs install exact Python versions with hashes and npm packages from a
lockfile with integrity hashes. These checks protect you regardless of which
registry supplies the package. Don't turn them off to get past an install error.

### Identify the failure

| What you see | Likely cause | What to do |
| --- | --- | --- |
| Timeout, connection refused, or name-resolution error | The network can't reach the registry | Check public registry reachability below; use an organization-approved mirror if needed |
| `401` or `403` from an organization mirror | The mirror requires sign-in or access | Follow your organization's sign-in and access instructions |
| Certificate verification error, such as `certificate verify failed` or `UNABLE_TO_GET_ISSUER_CERT` | TLS inspection or a missing trusted certificate | Follow your organization's guidance to trust its root certificate |
| `hash mismatch` or `EINTEGRITY` | The downloaded file differs from the locked package | Stop and ask the registry or mirror administrator to check the package |

These requests show only the HTTP status, not response headers or credentials.
`000` or a request error means the registry could not be reached:

=== "macOS / Linux (bash)"

    ```bash
    curl -sS -o /dev/null -w 'PyPI HTTP %{http_code}\n' --max-time 10 https://pypi.org/simple/
    curl -sS -o /dev/null -w 'npm HTTP %{http_code}\n' --max-time 10 https://registry.npmjs.org/
    if [ -n "${UV_DEFAULT_INDEX:-}" ]; then
      printf 'UV_DEFAULT_INDEX is set (value hidden)\n'
    else
      printf 'UV_DEFAULT_INDEX is not set; uv uses its default\n'
    fi
    node -e 'const {execFileSync}=require("node:child_process"); const {URL}=require("node:url"); const value=execFileSync("npm",["config","get","registry"],{encoding:"utf8"}).trim(); try { console.log("npm registry host:",new URL(value).host) } catch { console.log("npm registry host: unavailable") }'
    ```

=== "Windows (PowerShell)"

    ```powershell
    $registries = @{
      PyPI = 'https://pypi.org/simple/'
      npm = 'https://registry.npmjs.org/'
    }
    foreach ($registry in $registries.GetEnumerator()) {
      try {
        $response = Invoke-WebRequest -Method Head -Uri $registry.Value -TimeoutSec 10 -SkipHttpErrorCheck
        "$($registry.Key) HTTP $([int]$response.StatusCode)"
      } catch {
        "$($registry.Key) request failed ($($_.Exception.GetType().Name))"
      }
    }
    if ($env:UV_DEFAULT_INDEX) {
      'UV_DEFAULT_INDEX is set (value hidden)'
    } else {
      'UV_DEFAULT_INDEX is not set; uv uses its default'
    }
    $npmRegistry = npm config get registry
    try { "npm registry host: $(([uri]$npmRegistry).Host)" } catch { 'npm registry host: unavailable' }
    ```

The npm check prints only the registry host; it doesn't display username,
password, or path components. The uv check tells you whether the
`UV_DEFAULT_INDEX` environment variable is set without displaying its value.
Other uv or npm settings may also configure a registry.

### Use an approved mirror

Use only a mirror approved by your organization. Replace each placeholder with
the mirror address provided by your administrator. Don't include credentials in
the URL; follow your organization's sign-in instructions if the mirror requires
authentication. These commands apply only to your current shell (uv) or your
user-level npm configuration; they don't change project files.

=== "macOS / Linux (bash)"

    ```bash
    export UV_DEFAULT_INDEX='https://<approved-python-mirror>/simple/'
    npm config set registry 'https://<approved-npm-mirror>/' --location=user
    ```

=== "Windows (PowerShell)"

    ```powershell
    $env:UV_DEFAULT_INDEX = 'https://<approved-python-mirror>/simple/'
    npm config set registry 'https://<approved-npm-mirror>/' --location=user
    ```

`UV_DEFAULT_INDEX` applies to the current terminal. Remove it later with
`unset UV_DEFAULT_INDEX` in Bash or `Remove-Item Env:\UV_DEFAULT_INDEX` in
PowerShell. The npm registry setting is saved in your user configuration;
remove it with `npm config delete registry --location=user`.

### Trust your organization's TLS certificate

If your organization inspects TLS traffic, follow its instructions to install
and trust the corporate root certificate. Don't bypass certificate checks.
After the certificate is trusted by your operating system, these settings let
the tools use it:

=== "macOS / Linux (bash)"

    ```bash
    export UV_SYSTEM_CERTS=true
    npm config set cafile '<path-to-approved-root-certificate.pem>' --location=user
    ```

=== "Windows (PowerShell)"

    ```powershell
    $env:UV_SYSTEM_CERTS = 'true'
    npm config set cafile '<path-to-approved-root-certificate.pem>' --location=user
    ```

`UV_SYSTEM_CERTS` applies to the current terminal. The npm certificate path is
saved in your user configuration; remove it with
`npm config delete cafile --location=user`. Ask your organization's IT team
where to obtain and install its certificate.

### If a hash or integrity check fails

A mirror may be serving different package bytes than the version recorded in
the lockfile. Don't regenerate the lockfile or remove its hashes to make the
install pass. Report the package name and version to the mirror administrator,
or retry from a network that can reach the public registry. For TLS errors,
ask your organization how to trust its root certificate.

**Never:**

- Commit an index, mirror URL, registry, trusted host, certificate path, or
  credential to `requirements*.txt`, `uv.lock`, `package-lock.json`, `.npmrc`,
  or `.env`.
- Add `--trusted-host`, set `strict-ssl=false` or
  `NODE_TLS_REJECT_UNAUTHORIZED=0`, or otherwise disable TLS verification.
- Remove `--require-hashes` or `--only-binary :all:` from a Python requirements
  file, remove npm integrity hashes, or replace `npm ci` with `npm install`.

## Check your setup

From the repository root, run this in Bash or PowerShell. Use `python3` if
that's the name of your Python command:

```text
python scripts/check_prereqs.py
```

The checker uses only local commands. It doesn't install tools, sign in, or
check Azure access. It checks PowerShell on Windows and Bash elsewhere by
default; pass `--shell pwsh` or `--shell bash` if you chose the other shell.
Pass `--json` for machine-readable results.

**Check:** `RESULT: ready` means all required tools passed. Warnings don't
prevent you from continuing. Fix any `missing` or `too old` result using its
install link, then run the checker again.

Compare versions with these workshop minimums. For Python, use the 3.14
release series, not a newer minor version.

| Tool | Minimum | Installation |
| --- | --- | --- |
| `git` | 2.39 | [Install](https://git-scm.com/downloads) |
| `az` | 2.91 | [Install](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli) |
| `azd` | 1.40.1 | [Install](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/install-azd) |
| `uv` | 0.13.8 | [Install](https://docs.astral.sh/uv/getting-started/installation/) |
| `node` | 22 | [Install](https://nodejs.org/en/download) |
| `npm` | 10 | [Install](https://nodejs.org/en/download) |
| `bicep` | 0.38.3 | [Install](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/install) |
| `python` | 3.14 | [Install](https://docs.astral.sh/uv/guides/install-python/) |
| `azure.ai.projects` | 1.1.1 | [Install](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/install-cli-foundry-extensions) |
| `azure.ai.agents` | 1.2.0 | [Install](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/install-cli-foundry-extensions) |
| `bash` | 3.2 | [Install](https://www.gnu.org/software/bash/) |
| `pwsh` | 7.4 | [Install](https://learn.microsoft.com/en-us/powershell/scripting/install/installing-powershell) |

If Python isn't installed or you prefer to check manually, run these commands
and compare the installed versions with the table:

```text
git --version
az --version
az bicep version
azd version
azd ext list
python --version
python -m pip --version
uv --version
uv python find 3.14 --show-version
node --version
npm --version
```

Check only the shell you chose: `pwsh --version` for PowerShell or
`bash --version` for Bash.

> [!NOTE]
> Shell support is still being aligned. Some lab instructions and deployment
> hooks still require PowerShell, so a Bash-only setup may not run every lab
> unchanged yet. Check each lab's current requirements during this transition.

In `azd ext list`, check the installed versions for both `azure.ai.projects`
and `azure.ai.agents`.
If a command isn't found, use its installation link in that section, then
reopen your terminal and check again. If your Python command is `python3`, use
that instead of `python` in these checks. If `uv` can't find Python 3.14, run
`uv python install 3.14` and repeat the check.

### Update your tools

The labs use preview features that need recent releases of `azd` and its
extensions. Update them now, and again if a lab check asks you to:

=== "macOS / Linux (bash)"

    ```bash
    # macOS (Homebrew)
    brew upgrade --cask azure/azd/azd
    # Linux, or macOS without Homebrew
    curl -fsSL https://aka.ms/install-azd.sh | bash

    azd extension update --all
    ```

=== "Windows (PowerShell)"

    ```powershell
    winget upgrade --id Microsoft.Azd --exact --source winget
    azd extension update --all
    ```

    If `winget` says no upgrade is available but `azd version` is still older
    than a lab check requires, `azd` was probably installed another way. Reinstall
    it with `winget`:

    ```powershell
    winget install --id Microsoft.Azd --exact --source winget --force
    ```

Reopen your terminal, then run `azd version` and `azd ext list` again.

<details>
<summary>Optional extras</summary>

- **A development container or local Docker.** The source-deployment path builds
  the agent in Foundry. Image deployment is a separate option.
- **A coding agent.** You can follow the same labs yourself.

</details>

## Next steps

Once your access and tools are ready, continue to
**[Your first agent](../../hosted-agent-labs/01-hosted-agent/)**. If you'd like a coding agent to
help, complete the optional [Coding agent setup](../02-coding-agent/) first.
