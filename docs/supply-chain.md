# Supply chain rules

Learners install the listed packages from public registries or their organization's
mirror on a machine signed in to Azure. Package code that runs during a lab runs
with that sign-in. In Foundry, an agent's packages run with the agent's identity.

These rules make sure learners get exactly what we tested. A check in CI reports
where the repo doesn't follow them yet. The
[security guide](security.md#best-practices-beyond-the-labs) covers the same
practice for production agents.

## The rules

| Area | Rule |
|---|---|
| Python | Generate `requirements.txt` from `requirements.in`. It pins exact versions with hashes, and it starts with `--require-hashes` and `--only-binary :all:`. Lessons install it with `uv pip install -r`. |
| npm | Commit `package-lock.json` with an integrity hash for every package, resolved from `registry.npmjs.org`. Lessons install with `npm ci`, and a project `.npmrc` turns off install scripts. |
| Container images | Build from `mcr.microsoft.com` images pinned by digest. |
| GitHub Actions | Pin each action to a full commit SHA, with the version in a comment. |
| Package sources | Don't add package indexes, registries, or trusted hosts. Learners may have to use their company's mirror, and a hash checks a package wherever it comes from. |
| Credentials | Never commit a token, password, or credential URL in a package manager file. |
| New releases | Wait seven days before you adopt a new version. A security fix can skip the wait. |
| Lessons | Learners install only what the lab's files list. A lesson never asks them to add a package by name. |

Hosted agents are an exception: Foundry installs their `requirements.txt` in its
own build, and support for hash and binary-only enforcement is unverified. Lock
the Python folders that run on the learner's machine. See
[Still open](#still-open).

## Before you add a package

- Make sure you need it. The standard library or a package we already use may do
  the job.
- Check the exact name on pypi.org or npmjs.com. Coding agents sometimes suggest
  package names that don't exist, and attackers publish packages under those names.
- Look at the project. A linked source repository and recent releases are good
  signs. A brand-new package with a single maintainer deserves a closer look.
- Check its license. MIT, Apache-2.0, BSD, and ISC are fine. Ask the workshop
  owners about anything else.
- For Python, make sure it has wheels for Linux, macOS, and Windows. We install
  wheels only. Right now `cryptography` has no Intel Mac wheel without known
  vulnerabilities. See
  [macOS on Intel](../labs/00-getting-ready/01-prerequisites/README.md#macos-on-intel).

## Lock Python packages

Locking doesn't add a new kind of file. `requirements.txt` becomes the lock, and a
new `requirements.in` holds the short list you edit:

- `requirements.in` lists what the code imports, with version ranges. This is the
  file you edit.
- `requirements.txt` is generated. It pins every package, including the
  dependencies of dependencies, with a hash for each wheel on each platform. Don't
  edit it by hand.

To lock a folder for the first time, rename its `requirements.txt` to
`requirements.in`. Then run this in the folder. Use the Python version the lab
uses, which is 3.14 today. You need uv 0.9.17 or later.

```bash
out=$(uv pip compile requirements.in -o requirements.txt --universal --python-version 3.14 \
  --generate-hashes --only-binary :all: --emit-build-options --exclude-newer "7 days" \
  --custom-compile-command "uv pip compile requirements.in (see docs/supply-chain.md)") \
  && printf -- '--require-hashes\n%s\n' "$out" > requirements.txt
```

```powershell
$out = uv pip compile requirements.in -o requirements.txt --universal --python-version 3.14 `
  --generate-hashes --only-binary :all: --emit-build-options --exclude-newer "7 days" `
  --custom-compile-command "uv pip compile requirements.in (see docs/supply-chain.md)"
if ($LASTEXITCODE -eq 0) { @("--require-hashes") + $out | Set-Content requirements.txt }
```

What the options do:

- `--universal` and `--generate-hashes` write one file for Linux, macOS, and
  Windows, with a hash for every file a learner might download.
- `--only-binary :all:` allows wheels only, and `--emit-build-options` writes that
  rule into the file. A source package can run its own code while it installs. A
  wheel can't.
- `--exclude-newer "7 days"` ignores anything uploaded in the last seven days. That
  gives the registry and security researchers time to catch a bad release before
  we pick it up.
- `-o requirements.txt` keeps the versions already in the file, so only what you
  changed moves.
- The `--require-hashes` line matters for uv. pip checks every package against a
  hash as soon as one line in the file has a hash. uv only does that when the file
  says `--require-hashes`. Without it, uv installs a package the file doesn't list,
  and doesn't check it.

Lessons install the file with `uv pip install -r requirements.txt`, then run
scripts with `uv run python`. Don't install a locked file with
`uv run --with-requirements`. It ignores the hashes and the wheel-only rule, and so
does `uv run --with`. If an install fails with a hash error, don't delete the hash.
Find out why the package changed, then regenerate the file.

## Update a Python package

- To move one package to its newest version that's at least seven days old, add
  `--upgrade-package <name>` to the command above.
- To refresh every package, add `--upgrade`. Do this before each workshop delivery.
- For an urgent security fix, let that one package skip the wait with
  `--exclude-newer-package "<name>=0 days"`.

Run the lab after any update, then commit both files.

Update the labs' `requirements.txt` files manually using the instructions above.
Dependabot proposes updates for the two `uv.lock` projects, the site and the
inventory MCP server, once a release is seven days old.

## Update the web chat's npm packages

Use Node.js 24 or later when you change a lockfile. It ships npm 11, and
`--min-release-age` needs npm 11.10 or later. Run these in
`labs/06-user-interface/frontend`:

```bash
npm install <package>@<version> --min-release-age=7 --ignore-scripts --registry=https://registry.npmjs.org/
npm ci --ignore-scripts
npm audit signatures
```

The commands are the same in PowerShell. To refresh every package instead, replace
the first command with
`npm update --min-release-age=7 --ignore-scripts --registry=https://registry.npmjs.org/`.

- `--registry` keeps the lockfile pointed at the public registry, even if your own
  npm settings use an internal feed. A learner with a company mirror still gets the
  same packages, because npm swaps `registry.npmjs.org` in the lockfile for the
  registry they set up.
- `--ignore-scripts` stops packages from running install scripts on your machine.
- `npm audit signatures` checks each package's registry signature, plus its
  provenance when the package publishes one. If it flags one package with an
  invalid attestation, run it again. A known bug in npm's checks
  ([sigstore-js#1752](https://github.com/sigstore/sigstore-js/issues/1752)) can
  flag a random package on a fresh machine, but a tampered package fails every
  time.

Dependabot also proposes npm updates for the web chat once a release is seven
days old. Review its pull requests the same way as your own. See
[Review a dependency change](#review-a-dependency-change).

## Change a container image

Look up the digest for the tag you want. For example, for
`mcr.microsoft.com/azurelinux/base/python:3.12`:

```bash
curl -sI -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" \
  https://mcr.microsoft.com/v2/azurelinux/base/python/manifests/3.12 | grep -i '^docker-content-digest'
```

```powershell
(curl.exe -sI -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" `
  https://mcr.microsoft.com/v2/azurelinux/base/python/manifests/3.12 | Select-String "^docker-content-digest").Line
```

Keep the tag so readers know the version, and add the digest:

```dockerfile
FROM mcr.microsoft.com/azurelinux/base/python:3.12@sha256:<digest>
```

Dependabot opens a pull request when the digest behind that tag changes. It
doesn't propose new Node major versions, because only even-numbered releases get
long-term support. Move to the next LTS release by hand.

## Change a GitHub Action

Pin the full commit SHA, and keep the version in a comment:

```yaml
- uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0
```

To find the SHA for a release, run
`gh api repos/actions/checkout/commits/v4.4.0 --jq .sha`. It works the same in both
shells. Dependabot proposes new versions once they're seven days old, and it
updates the SHA and the comment together.

## Review a dependency change

When a pull request changes a dependency file, check that:

- the new or updated package is one the lab needs, and its name is spelled right
- the lockfile came from the documented command, and only the packages you expect
  changed
- every Python requirement has a hash, and every npm package has an integrity hash
- no new index, registry, or trusted host appears, and no new npm package has
  `hasInstallScript` in the lockfile
- the dependency check and Dependabot alerts are clean for the files in the pull
  request

## The dependency check

[`check_deps.py`](../.github/scripts/check_deps.py) runs on every pull request. Run
it yourself before you open one. The command is the same in both shells:

```bash
uv run python .github/scripts/check_deps.py
```

| Rule | What it reports |
|---|---|
| `python-lock` | A `requirements*.txt` file without exact versions, hashes, `--require-hashes`, and `--only-binary :all:`. Also a `pyproject.toml` with dependencies and no `uv.lock`. |
| `package-index` | An added or replaced package index, find-links location, trusted host, or npm registry. |
| `npm-lock` | A lockfile entry without an integrity hash, or resolved from a host other than `registry.npmjs.org`. Also a `package.json` with dependencies and no lockfile. |
| `registry-credentials` | A token, password, or credential URL in a package manager file. It never prints the value. |
| `base-image` | A Dockerfile or Bicep image that isn't from `mcr.microsoft.com` or isn't pinned by digest. |
| `action-pin` | A GitHub Action that isn't pinned to a full commit SHA. |
| `lab-install` | A lesson step that skips the lockfile's checks: `npm install` instead of `npm ci`, or `uv run --with` or `--with-requirements` instead of `uv pip install -r`. |

Five rules fail the check: `package-index`, `npm-lock`, `registry-credentials`,
`action-pin`, and `lab-install`. The other two still only report. `python-lock`
flags the hosted agent folders, which aren't locked yet.
`base-image` flags the inventory services' images, which aren't pinned by digest.
The job summary shows how many findings each rule has. Once a rule has no
findings, add it to `ENFORCED` in the script. `--strict` treats every rule as
enforced, which is useful before a release.

The workflow's report-only npm signature check targets `website/`, which has no
npm lockfile, so that step does not verify signatures. Run `npm audit signatures`
in the web chat frontend when updating its dependencies.

## GitHub repository controls

Workflows run checks independently of branch protection. Verify the repository
settings before relying on merge restrictions, secret scanning, or push
protection.

The target ruleset should block force pushes and branch deletion, require an
approval from someone other than the last person to push, and require these
seven checks: `validate`, `dependencies`, `docs`, `python`, `node`, `bicep`,
and `shellcheck`. It should also block merges for new high or critical CodeQL
alerts and secret-scanning findings. Once a `CODEOWNERS` file exists, require
code-owner approval for the files it lists.

The repository policy requires every GitHub Action to be pinned to a full
commit SHA. The dependency check enforces `action-pin`, but checks are not
required to pass before merge without branch protection. Enable and verify
secret scanning and push protection before relying on them.

## If a package is compromised

1. Find where we use it. Search the lockfiles, or use the repository's dependency
   graph.
2. Pin a safe version or remove the package, then regenerate the affected
   lockfiles. If the fix is less than seven days old, use
   `--exclude-newer-package` for Python or `--min-release-age-exclude` for npm.
3. If anyone installed the bad version, treat that machine's credentials as
   exposed, and follow your security incident process.
4. Tell learners which labs are affected. Ask them to pull the fix, reinstall, and
   redeploy their agent, then delete the old agent version.

## Still open

- **Foundry's remote build and hashes.** Verify that the build honors
  `--require-hashes` and `--only-binary :all:` before changing hosted-agent
  requirements to use them.
- **Allowed actions.** Review the repository's effective GitHub Actions policy
  and restrict it to the actions the project needs where supported.
- **Release readiness.** Confirm the root `LICENSE` covers the project and its
  assets; add a `SECURITY.md` file, any required third-party notices, and a
  release tag for each delivery. Verify provenance and usage rights for
  generated illustrations, category images, screenshots, and other assets.
