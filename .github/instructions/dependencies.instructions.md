---
applyTo: "**/requirements*.txt,**/requirements*.in,**/pyproject.toml,**/uv.lock,**/package.json,**/package-lock.json,**/.npmrc,**/Dockerfile*,.github/workflows/**,.github/dependabot.yml"
description: "Rules for adding or changing packages, lockfiles, container images, and GitHub Actions."
---

# Changing dependencies

Learners outside Microsoft install what this repo lists, on machines signed in to
Azure. Follow `docs/supply-chain.md`. In short:

- Add a package only when the lab needs it. Check the exact name on pypi.org or
  npmjs.com first. Don't trust a package name you've only seen in a suggestion.
- Edit `requirements.in`, then regenerate `requirements.txt` with the command in the
  guide. Never edit a lockfile or a generated `requirements.txt` by hand.
- Keep `--require-hashes` and `--only-binary :all:` at the top of generated
  requirements files.
- Hosted agent folders that Foundry builds aren't locked yet. Don't lock them until
  it's confirmed that Foundry honors hashes (see `docs/supply-chain.md`).
- Don't add package indexes, registries, `--extra-index-url`, or `--trusted-host`.
  Don't commit tokens or URLs with credentials in them.
- Keep npm lockfiles resolved from `registry.npmjs.org`, and use `npm ci` in lessons.
- In lessons, install Python files with `uv pip install -r`. `uv run --with-requirements`
  and `uv run --with` skip the hash checks.
- Build from `mcr.microsoft.com` images pinned by digest.
- Pin GitHub Actions to a full commit SHA, with the version in a comment.
- Wait seven days before you adopt a new release, unless it fixes a security issue.
- Run `python .github/scripts/check_deps.py`, and fix what it reports for the files
  you changed.
