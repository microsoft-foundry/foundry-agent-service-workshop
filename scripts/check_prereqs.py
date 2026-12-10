#!/usr/bin/env python3
"""Check local workshop tools without installing anything or signing in."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

PREREQUISITES = (
    Path(__file__).resolve().parents[1]
    / "labs/00-getting-ready/01-prerequisites/README.md"
)
VERSION = r"[0-9]{1,6}(?:\.[0-9]{1,6}){0,2}"
PROBES = {
    "git": (("git", "--version"), rf"^git version ({VERSION})"),
    "az": (("az", "version", "--output", "json"), None),
    "azd": (("azd", "version"), rf"^azd version ({VERSION})"),
    "uv": (("uv", "--version"), rf"^uv ({VERSION})"),
    "node": (("node", "--version"), rf"^v({VERSION})$"),
    "npm": (("npm", "--version"), rf"^({VERSION})$"),
    "bicep": (("az", "bicep", "version"), rf"^Bicep CLI version ({VERSION})"),
    "python": (
        ("uv", "--offline", "--no-config", "--no-cache", "python", "find",
         "--no-project", "--no-python-downloads", "--show-version"),
        rf"^({VERSION})$",
    ),
    "bash": (("bash", "--version"), rf"^GNU bash, version ({VERSION})"),
    "pwsh": (("pwsh", "-NoProfile", "-Version"), rf"^PowerShell ({VERSION})"),
}
EXTENSIONS = ("azure.ai.projects", "azure.ai.agents")


def requirements():
    """Read the published version table, the source of truth for minimums."""
    rows = re.findall(
        rf"^\| `([\w.]+)` \| ({VERSION}) \| \[Install\]\((https://[^\s)]+)\) \|$",
        PREREQUISITES.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    result = {name: (minimum, link) for name, minimum, link in rows}
    if len(rows) != len(result) or result.keys() != set(PROBES).union(EXTENSIONS):
        raise ValueError("Invalid prerequisite version table.")
    return result


def run_local(command):
    executable = shutil.which(command[0])
    if not executable:
        return None
    settings = {
        "AZD_SKIP_UPDATE_CHECK": "true",
        "AZURE_DEV_COLLECT_TELEMETRY": "no",
        "AZURE_CORE_COLLECT_TELEMETRY": "false",
        "AZURE_LOGGING_ENABLE_LOG_FILE": "false",
        "AZURE_BICEP_CHECK_VERSION": "false",
        "POWERSHELL_TELEMETRY_OPTOUT": "1",
        "npm_config_update_notifier": "false",
        "npm_config_logs_max": "0",
        "BASH_ENV": "",
    }
    if command[0] == "az":
        # Azure CLI initializes session files even for read-only commands.
        with TemporaryDirectory() as config:
            settings["AZURE_CONFIG_DIR"] = config
            if command[1:2] == ("bicep",):
                settings["DOTNET_BUNDLE_EXTRACT_BASE_DIR"] = config
                settings["AZURE_BICEP_USE_BINARY_FROM_PATH"] = "true"
                azure_home = os.environ.get("AZURE_CONFIG_DIR") or Path.home() / ".azure"
                managed_bin = Path(azure_home) / "bin"
                settings["PATH"] = os.pathsep.join(
                    (os.environ.get("PATH", os.defpath), str(managed_bin))
                )
            return capture_version(executable, command, settings)
    return capture_version(executable, command, settings)


def capture_version(executable, command, settings):
    try:
        result = subprocess.run(
            (executable, *command[1:]),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
            env={**os.environ, **settings},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def object_json(text):
    try:
        value = json.loads(text or "")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def probe_version(name, minimum):
    command, pattern = PROBES[name]
    if name == "python":
        command = (*command, minimum)
    output = run_local(command)
    if pattern is None:
        return object_json(output).get("azure-cli")
    match = re.search(pattern + r"(?![\d.])", output or "", re.MULTILINE)
    return match[1] if match else None


def version_tuple(version):
    return tuple(map(int, (version + ".0.0").split(".")[:3]))


def check(name, version, minimum, link):
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        version = None
    status = "missing" if version is None else (
        "too old" if version_tuple(version) < version_tuple(minimum) else "ok"
    )
    if name == "python" and status == "ok":
        if version_tuple(version)[:2] != version_tuple(minimum)[:2]:
            status = "missing"
    return {
        "tool": name, "status": status, "version": version,
        "minimum": minimum, "install_url": link,
    }


def platform_warnings(system, machine):
    if system == "Darwin" and machine in {"x86_64", "amd64"}:
        return ["Intel macOS: some workshop packages have no compatible wheels."]
    if system == "Windows":
        native = os.environ.get("PROCESSOR_ARCHITEW6432", machine).lower()
        if native in {"arm64", "aarch64"}:
            preference = os.environ.get("UV_PYTHON_ARCH")
            if preference != "x86_64":
                status = "set" if preference else "missing"
                return [f"Windows on Arm: UV_PYTHON_ARCH is {status}. "
                        "See Windows on Arm in Prerequisites for the x64 workaround."]
    return []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    system = platform.system()
    parser.add_argument("--shell", choices=("bash", "pwsh"),
                        default="pwsh" if system == "Windows" else "bash")
    parser.add_argument("--json", action="store_true", help="Print structured results.")
    args = parser.parse_args(argv)
    try:
        minimums = requirements()
    except (OSError, ValueError):
        parser.exit(2, "Could not read the workshop prerequisite version table.\n")

    checks = [
        check(name, probe_version(name, minimums[name][0]), *minimums[name])
        for name in PROBES if name not in {"bash", "pwsh"} or name == args.shell
    ]
    # Even `extension list --installed` can fetch the registry.
    installed = object_json(run_local(("azd", "config", "get", "extension.installed")))
    for name in EXTENSIONS:
        extension = installed.get(name)
        version = extension.get("version") if isinstance(extension, dict) else None
        checks.append(check(name, version, *minimums[name]))

    warnings = platform_warnings(system, platform.machine().lower())
    ok = all(item["status"] == "ok" for item in checks)
    if args.json:
        print(json.dumps({"ok": ok, "checks": checks, "warnings": warnings}))
    else:
        for item in checks:
            version = f" ({item['version']})" if item["version"] else ""
            detail = (
                f"; requires {item['minimum']}. Install: {item['install_url']}"
                if item["status"] != "ok" else ""
            )
            print(f"{item['tool']}: {item['status']}{version}{detail}")
        for warning in warnings:
            print(f"Platform: warning. {warning}")
        print("RESULT: " + ("ready" if ok else "not ready"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
