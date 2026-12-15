"""Exercise the local checker without invoking any installed tools."""

import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import check_prereqs as checker


class PrerequisiteTests(unittest.TestCase):
    def test_version_formats(self):
        examples = {
            "git": ("git version 2.54.0 (Apple Git-157)", "2.54.0"),
            "az": ('{"azure-cli": "2.91.0", "extensions": {}}', "2.91.0"),
            "azd": ("azd version 1.40.1 (commit 123) (stable)", "1.40.1"),
            "uv": ("uv 0.13.8 (aarch64-apple-darwin)", "0.13.8"),
            "node": ("v22.1.0", "22.1.0"),
            "npm": ("10.0.1", "10.0.1"),
            "bicep": ("Bicep CLI version 0.48.1 (cec7951cf6)", "0.48.1"),
            "python": ("3.14.8", "3.14.8"),
            "bash": ("GNU bash, version 3.2.57(1)-release", "3.2.57"),
            "pwsh": ("PowerShell 7.6.7", "7.6.7"),
        }
        self.assertEqual(examples.keys(), checker.PROBES.keys())
        for name, (output, version) in examples.items():
            with self.subTest(tool=name), patch.object(checker, "run_local", return_value=output):
                self.assertEqual(checker.probe_version(name, "3.14"), version)

    def test_docs_table_covers_all_probes_and_node_engine(self):
        versions = checker.requirements()
        manifest = (
            Path(__file__).resolve().parents[2]
            / "hosted-agent-labs/06-user-interface/frontend/package.json"
        )
        engine = json.loads(manifest.read_text(encoding="utf-8"))["engines"]["node"]
        self.assertEqual(engine, f">={versions['node'][0]}")

        with patch.object(Path, "read_text", return_value="| `node` | 22 | invalid |"):
            with self.assertRaises(ValueError):
                checker.requirements()

    def test_probes_use_local_commands_and_redact_raw_output(self):
        responses = {
            ("git", "--version"): "unexpected /Users/private/account",
            ("az", "version", "--output", "json"): '{"azure-cli":"2.91.0"}',
            ("azd", "version"): "azd version 1.40.1",
            ("uv", "--version"): "uv 0.13.8",
            ("node", "--version"): "v20.0.0",
            ("npm", "--version"): "10.0.0",
            ("az", "bicep", "version"): "Bicep CLI version 0.38.3",
            (
                "uv", "--offline", "--no-config", "--no-cache", "python", "find",
                "--no-project", "--no-python-downloads", "--show-version", "3.14",
            ): "3.14.8",
            ("pwsh", "-NoProfile", "-Version"): "PowerShell 7.4.0",
            ("azd", "config", "get", "extension.installed"): json.dumps({
                "azure.ai.projects": {"version": "1.1.1", "path": "/Users/private"},
                "azure.ai.agents": {"version": "1.0.0"},
            }),
        }
        invoked = set()

        def run(command, *, env, **_):
            invoked.add(command)
            self.assertEqual(env["AZD_SKIP_UPDATE_CHECK"], "true")
            self.assertEqual(env["AZURE_BICEP_CHECK_VERSION"], "false")
            return subprocess.CompletedProcess(command, 0, responses[command], "/Users/private")

        output = io.StringIO()
        with (
            patch.object(checker.shutil, "which", side_effect=lambda name: name),
            patch.object(checker.subprocess, "run", side_effect=run),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(checker.main(["--shell", "pwsh", "--json"]), 1)
        self.assertEqual(invoked, responses.keys())
        self.assertNotIn("/Users/private", output.getvalue())
        results = {row["tool"]: row for row in json.loads(output.getvalue())["checks"]}
        for name, status in (
            ("git", "missing"), ("node", "too old"), ("azure.ai.agents", "too old"),
            ("azure.ai.projects", "ok"), ("pwsh", "ok"),
        ):
            self.assertEqual(results[name]["status"], status)
            self.assertTrue(results[name]["install_url"].startswith("https://"))

    def test_warnings_do_not_fail_and_hide_windows_arch_preference(self):
        output = io.StringIO()
        with (
            patch.object(checker, "probe_version", side_effect=lambda _, minimum: minimum),
            patch.object(checker, "run_local", return_value=json.dumps({
                name: {"version": checker.requirements()[name][0]} for name in checker.EXTENSIONS
            })),
            patch.object(checker.platform, "system", return_value="Windows"),
            patch.object(checker.platform, "machine", return_value="ARM64"),
            patch.dict(checker.os.environ, {"UV_PYTHON_ARCH": "private-value"}, clear=True),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(checker.main([]), 0)
        self.assertIn("UV_PYTHON_ARCH is set", output.getvalue())
        self.assertNotIn("private-value", output.getvalue())
        self.assertIn("RESULT: ready", output.getvalue())
        self.assertIn("Intel macOS", checker.platform_warnings("Darwin", "x86_64")[0])

    def test_missing_executable_does_not_invoke_a_process(self):
        with (
            patch.object(checker.shutil, "which", return_value=None),
            patch.object(checker.subprocess, "run") as run,
        ):
            self.assertIsNone(checker.probe_version("git", "2.39"))
        run.assert_not_called()
