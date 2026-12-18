"""Report package, image, and action pins that don't follow docs/supply-chain.md.

Usage:
    python .github/scripts/check_deps.py [--strict] [--root PATH]

Each finding names one of these rules:
- python-lock: a requirements*.txt file without exact versions, a hash for every
  requirement, --require-hashes, and --only-binary :all:. Also a pyproject.toml
  with dependencies and no uv.lock beside it.
- package-index: an added or replaced package index, find-links location, trusted
  host, npm registry, or uv.lock source outside PyPI.
- npm-lock: a package-lock.json entry without an integrity hash, or resolved from a
  host other than registry.npmjs.org. Also a package.json with dependencies and no
  lockfile.
- registry-credentials: a token, password, or credential URL in a package manager
  file. Findings never show the value.
- base-image: a Dockerfile or Bicep image that isn't from mcr.microsoft.com or isn't
  pinned by digest.
- action-pin: a GitHub Action that isn't pinned to a full commit SHA.
- lab-install: a lesson step that skips the lockfile's checks: npm install instead of
  npm ci, or uv run --with or --with-requirements instead of uv pip install -r.

Findings from rules in ENFORCED fail the run. The other rules only report, until
their area is clean. --strict enforces every rule. The last line starts with RESULT.
"""

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
RULES = (
    "python-lock",
    "package-index",
    "npm-lock",
    "registry-credentials",
    "base-image",
    "action-pin",
    "lab-install",
)
# Add a rule here once the repo has no findings for it. From then on, a finding fails CI.
ENFORCED = frozenset({"package-index", "npm-lock", "registry-credentials", "action-pin", "lab-install"})

SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".build", ".azure",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", "test-results",
}
NPM_REGISTRY = "https://registry.npmjs.org/"
PYPI = "https://pypi.org/simple"
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
CREDENTIAL_URL = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@'\"]+:[^/\s@'\"]+@", re.I)
INDEX_OPTION = re.compile(r"(-i|--index-url|--extra-index-url|-f|--find-links|--trusted-host)(?=[\s=]|$)")
INDEX_KEYS = ("index-url", "extra-index-url", "find-links", "trusted-host", "index")
PINNED = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[^\]]*\])?\s*===?\s*[A-Za-z0-9.!+_-]+")
NPM_CALL = re.compile(r"(?<![\w./-])npm\s+")
NPM_INSTALL = {"install", "i", "in", "add", "isntall", "install-test", "it"}
NPM_VALUE_FLAGS = {"--prefix", "-C", "--workspace", "-w", "--registry", "--cache", "--userconfig"}
UV_RUN_WITH = re.compile(r"(?<![\w./-])uv\s+run\b.*?\s(-w|--with|--with-requirements)(?=[\s=]|$)")
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([^\s'\"#]+)")
BICEP_IMAGE = re.compile(r"\bimage:\s*'([^'$]+)'")

Finding = collections.namedtuple("Finding", "rule path line message")
GUIDE = "See docs/supply-chain.md."


def list_files(root):
    """Return files git would commit, or every file outside SKIP_DIRS when root isn't a repo."""
    if (root / ".git").exists():
        command = ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        try:
            result = subprocess.run(command, capture_output=True, check=True)
            names = {name for name in result.stdout.decode().split("\0") if name}
            return sorted(path for path in (root / name for name in names) if path.is_file())
        except (OSError, subprocess.CalledProcessError):
            pass
    files = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        files += [Path(folder) / name for name in names]
    return sorted(files)


def host(url):
    return urlsplit(url).hostname or url.split("/")[0]


def listing(items):
    if len(items) < 3:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def credentials(rel, number, line, findings):
    if CREDENTIAL_URL.search(line):
        findings.append(Finding(
            "registry-credentials", rel, number,
            f"A URL here includes a user name and password (value not shown). Remove it and "
            f"rotate it. {GUIDE}",
        ))


def logical_lines(text):
    """Yield (first line number, text) for each line of a requirements file, joining continuations."""
    start, parts = None, []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        start = start or number
        if line.endswith("\\"):
            parts.append(line[:-1])
            continue
        parts.append(line)
        joined = re.sub(r"(^|\s)#.*", "", " ".join(parts)).strip()
        if joined:
            yield start, joined
        start, parts = None, []


def check_requirements(rel, text, findings, locked):
    options, total, unhashed, unpinned, first = set(), 0, 0, 0, None
    for number, line in logical_lines(text):
        credentials(rel, number, line, findings)
        flag = line.split()[0].split("=")[0]
        if INDEX_OPTION.match(line):
            findings.append(Finding(
                "package-index", rel, number,
                f"{flag} adds or replaces a package source. Leave it out, so learners can use "
                f"their own mirror. {GUIDE}",
            ))
            continue
        if flag == "--require-hashes":
            options.add(flag)
        elif re.match(r"--only-binary[\s=]+:all:$", line):
            options.add("--only-binary :all:")
        if line.startswith("-") and flag not in ("-e", "--editable"):
            continue
        total += 1
        spec = re.split(r"\s--hash", line)[0].split(";")[0].strip()
        bad_hash = "--hash=sha256:" not in line
        bad_pin = not PINNED.fullmatch(spec)
        unhashed += bad_hash
        unpinned += bad_pin
        if (bad_hash or bad_pin) and first is None:
            first = number
    if not locked or not total:
        return
    problems = []
    if unhashed:
        problems.append(f"{unhashed} of {total} requirements have no hash")
    if unpinned:
        problems.append(f"{unpinned} of {total} aren't pinned with ==")
    missing = [option for option in ("--require-hashes", "--only-binary :all:") if option not in options]
    if missing:
        problems.append("the file doesn't set " + " or ".join(missing))
    if problems:
        findings.append(Finding(
            "python-lock", rel, first or 1,
            f"Not hash-locked: {listing(problems)}. Generate it from requirements.in. {GUIDE}",
        ))


def check_uv_settings(rel, text, settings, findings):
    for key in INDEX_KEYS:
        if key in settings:
            number = next((n for n, line in enumerate(text.splitlines(), 1)
                           if re.match(rf"\s*(\[\[)?(tool\.uv\.)?{re.escape(key)}\b", line)), 1)
            findings.append(Finding(
                "package-index", rel, number,
                f"uv setting {key} adds or replaces a package source. {GUIDE}",
            ))


def check_pyproject(rel, text, findings, listed, path):
    for number, line in enumerate(text.splitlines(), 1):
        credentials(rel, number, line, findings)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        findings.append(Finding("python-lock", rel, 1, f"Can't read this file: {error}"))
        return
    uv = data.get("tool", {}).get("uv", {})
    check_uv_settings(rel, text, uv, findings)
    for name, source in uv.get("sources", {}).items():
        for entry in source if isinstance(source, list) else [source]:
            kind = next((key for key in ("git", "url") if key in entry), None)
            if kind:
                findings.append(Finding(
                    "package-index", rel, 1,
                    f"{name} comes from a {kind} source instead of PyPI. {GUIDE}",
                ))
    project = data.get("project", {})
    wanted = list(project.get("dependencies", []))
    wanted += [dep for deps in project.get("optional-dependencies", {}).values() for dep in deps]
    wanted += [dep for deps in data.get("dependency-groups", {}).values() for dep in deps]
    if wanted and path.parent / "uv.lock" not in listed:
        findings.append(Finding(
            "python-lock", rel, 1,
            f"This project lists dependencies but has no uv.lock beside it. Commit one. {GUIDE}",
        ))


def check_uv_lock(rel, text, findings):
    seen = set()
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r'\s*source = \{ (registry|git|url) = "([^"]+)"', line)
        if not match:
            continue
        kind, url = match.groups()
        if kind == "registry" and url.rstrip("/") == PYPI:
            continue
        if (kind, host(url)) not in seen:
            seen.add((kind, host(url)))
            findings.append(Finding(
                "package-index", rel, number,
                f"A package comes from {kind} {host(url)} instead of PyPI. {GUIDE}",
            ))


def check_config(rel, text, findings, kind):
    """Check .npmrc, pip.conf, pip.ini, uv.toml, and .pypirc files line by line."""
    if kind == "uv.toml":
        try:
            check_uv_settings(rel, text, tomllib.loads(text), findings)
        except tomllib.TOMLDecodeError:
            pass
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        credentials(rel, number, line, findings)
        key, _, value = (part.strip() for part in line.partition("="))
        name = key.rsplit(":", 1)[-1].lower()
        secret = name in ("_authtoken", "_auth", "_password", "password", "npmauthtoken", "npmauthident")
        if secret and not re.fullmatch(r"\$\{[A-Za-z0-9_]+\}", value):
            findings.append(Finding(
                "registry-credentials", rel, number,
                f"{key.rsplit(':', 1)[-1]} is set here (value not shown). Keep registry credentials "
                f"out of the repo, and rotate this one. {GUIDE}",
            ))
        elif kind == ".npmrc" and name == "registry" and value.rstrip("/") + "/" != NPM_REGISTRY:
            findings.append(Finding(
                "package-index", rel, number,
                f"This sets an npm registry other than registry.npmjs.org ({host(value)}). Learners "
                f"configure their own registry. {GUIDE}",
            ))
        elif kind in ("pip.conf", "pip.ini") and name in INDEX_KEYS:
            findings.append(Finding(
                "package-index", rel, number,
                f"pip setting {name} adds or replaces a package source. {GUIDE}",
            ))


def check_npm_lock(rel, text, findings):
    try:
        packages = json.loads(text).get("packages")
    except json.JSONDecodeError as error:
        findings.append(Finding("npm-lock", rel, 1, f"Can't read this file: {error}"))
        return
    if packages is None:
        findings.append(Finding(
            "npm-lock", rel, 1, f"This is a version 1 lockfile. Regenerate it with npm 7 or later. {GUIDE}",
        ))
        return
    entries = {
        name: entry for name, entry in packages.items()
        if name and not entry.get("link") and not entry.get("resolved", "").startswith("file:")
    }
    no_integrity = sum(1 for entry in entries.values() if not entry.get("integrity"))
    hosts = collections.Counter(
        host(entry["resolved"]) for entry in entries.values()
        if entry.get("resolved") and not entry["resolved"].startswith(NPM_REGISTRY)
    )
    problems = []
    if no_integrity:
        problems.append(f"{no_integrity} of {len(entries)} packages have no integrity hash")
    if hosts:
        problems.append(
            f"{sum(hosts.values())} resolve from {', '.join(sorted(hosts))} instead of registry.npmjs.org")
    if problems:
        findings.append(Finding(
            "npm-lock", rel, 1,
            f"{listing(problems)}. Regenerate it from the public registry. {GUIDE}",
        ))


def check_package_json(rel, text, findings, listed, path):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return
    sections = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
    locks = {path.parent / "package-lock.json", path.parent / "npm-shrinkwrap.json"}
    if any(data.get(section) for section in sections) and not locks & listed:
        findings.append(Finding(
            "npm-lock", rel, 1,
            f"This package lists dependencies but has no package-lock.json. Commit one. {GUIDE}",
        ))


def check_image(rel, number, image, stages, findings):
    if image.lower() in stages or image == "scratch" or image.isdigit():
        return
    if "$" in image:
        findings.append(Finding(
            "base-image", rel, number,
            f"{image} comes from a build argument, so it can't be checked. Use a fixed MCR image "
            f"pinned by digest. {GUIDE}",
        ))
        return
    problems = []
    # Compare the registry host exactly. CodeQL flags prefix checks on host names.
    registry, slash, _ = image.partition("/")
    if registry != "mcr.microsoft.com" or not slash:
        problems.append("isn't from mcr.microsoft.com")
    if not DIGEST.search(image):
        problems.append("isn't pinned by digest")
    if problems:
        findings.append(Finding("base-image", rel, number, f"{image} {' and '.join(problems)}. {GUIDE}"))


def check_dockerfile(rel, text, findings):
    stages = set()
    for number, line in logical_lines(text):
        words = line.split()
        keyword = words[0].upper()
        if keyword == "FROM":
            args = [word for word in words[1:] if not word.startswith("--")]
            if args:
                check_image(rel, number, args[0], stages, findings)
            if len(args) >= 3 and args[1].upper() == "AS":
                stages.add(args[2].lower())
        elif keyword in ("COPY", "ADD"):
            for word in words[1:]:
                if word.startswith("--from="):
                    check_image(rel, number, word.split("=", 1)[1], stages, findings)


def check_bicep(rel, text, findings):
    for number, line in enumerate(text.splitlines(), 1):
        for image in BICEP_IMAGE.findall(line):
            check_image(rel, number, image, set(), findings)


def check_workflow(rel, text, findings):
    for number, line in enumerate(text.splitlines(), 1):
        match = USES.match(line)
        if not match or match.group(1).startswith("./"):
            continue
        target = match.group(1)
        if target.startswith("docker://"):
            pinned = DIGEST.search(target)
        else:
            pinned = COMMIT_SHA.fullmatch(target.partition("@")[2])
        if not pinned:
            findings.append(Finding(
                "action-pin", rel, number,
                f"{target} isn't pinned to a full commit SHA. Pin the SHA and put the version in a "
                f"comment. {GUIDE}",
            ))


def npm_subcommand(rest):
    skip = False
    for token in rest.split():
        token = token.strip("`'\"()")
        if skip:
            skip = False
            continue
        if not token or token in ("|", "||", "&&", ";"):
            return None
        if token.startswith("-"):
            skip = token in NPM_VALUE_FLAGS
            continue
        return token.rstrip(".,:;")
    return None


def check_lesson(rel, text, findings):
    for number, line in enumerate(text.splitlines(), 1):
        if any(npm_subcommand(line[match.end():]) in NPM_INSTALL for match in NPM_CALL.finditer(line)):
            findings.append(Finding(
                "lab-install", rel, number,
                f"This step runs npm install, which can resolve new versions and rewrite the "
                f"lockfile. Use npm ci. {GUIDE}",
            ))
        uv_with = UV_RUN_WITH.search(line)
        if uv_with:
            findings.append(Finding(
                "lab-install", rel, number,
                f"This step installs packages with uv run {uv_with.group(1)}, which skips the hash "
                f"checks and the wheel-only rule. Install with uv pip install -r, then use uv run. {GUIDE}",
            ))


def kind_of(rel, name):
    if "requirements" in name and name.endswith(".txt"):
        return "requirements"
    if "requirements" in name and name.endswith(".in"):
        return "requirements-in"
    if name in ("pyproject.toml", "uv.lock", "package-lock.json", "npm-shrinkwrap.json", "package.json"):
        return name
    if name in (".npmrc", "pip.conf", "pip.ini", "uv.toml", ".pypirc"):
        return "config"
    if name.endswith(".dockerignore"):
        return None
    dockerfile = name.startswith("Dockerfile.") or name.endswith(".Dockerfile")
    if dockerfile or name in ("Dockerfile", "Containerfile"):
        return "dockerfile"
    if name.endswith(".bicep"):
        return "bicep"
    in_workflows = rel.startswith(".github/workflows/") and name.endswith((".yml", ".yaml"))
    if in_workflows or name in ("action.yml", "action.yaml"):
        return "workflow"
    if name.endswith(".md") and rel.startswith(
        ("getting-started/", "hosted-agent-labs/", "prompt-agent-labs/")
    ):
        return "lesson"
    return None


def scan(root):
    root = Path(root).resolve()
    files = list_files(root)
    listed = set(files)
    findings = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        kind = kind_of(rel, path.name)
        if kind is None:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if kind in ("requirements", "requirements-in"):
            check_requirements(rel, text, findings, locked=kind == "requirements")
        elif kind == "pyproject.toml":
            check_pyproject(rel, text, findings, listed, path)
        elif kind == "uv.lock":
            check_uv_lock(rel, text, findings)
        elif kind == "config":
            check_config(rel, text, findings, path.name)
        elif kind in ("package-lock.json", "npm-shrinkwrap.json"):
            check_npm_lock(rel, text, findings)
        elif kind == "package.json":
            check_package_json(rel, text, findings, listed, path)
        elif kind == "dockerfile":
            check_dockerfile(rel, text, findings)
        elif kind == "bicep":
            check_bicep(rel, text, findings)
        elif kind == "workflow":
            check_workflow(rel, text, findings)
        elif kind == "lesson":
            check_lesson(rel, text, findings)
    return findings


def write_summary(counts, enforced):
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    lines = ["## Dependency check", "", "| Rule | Findings | Mode |", "|---|---|---|"]
    for rule in RULES:
        lines.append(f"| `{rule}` | {counts[rule]} | {'required' if rule in enforced else 'report only'} |")
    lines += ["", "The job log lists each finding. The rules and fixes are in `docs/supply-chain.md`."]
    with open(summary, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root to scan")
    parser.add_argument("--strict", action="store_true", help="fail on findings from every rule")
    args = parser.parse_args(argv)

    findings = scan(args.root)
    enforced = set(RULES) if args.strict else set(ENFORCED)
    annotate = os.environ.get("GITHUB_ACTIONS") == "true"
    for finding in findings:
        print(f"{finding.path}:{finding.line}: [{finding.rule}] {finding.message}")
        if annotate and finding.rule in enforced:
            message = finding.message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error file={finding.path},line={finding.line},title={finding.rule}::{message}")

    counts = collections.Counter(finding.rule for finding in findings)
    write_summary(counts, enforced)
    failing = sum(count for rule, count in counts.items() if rule in enforced)
    status = "FAIL" if failing else "WARN" if findings else "PASS"
    detail = ", ".join(f"{rule} {counts[rule]}" for rule in RULES if counts[rule])
    print(f"RESULT: {status} ({len(findings)} findings, {len(enforced)} of {len(RULES)} rules enforced"
          f"{': ' + detail if detail else ''})")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
