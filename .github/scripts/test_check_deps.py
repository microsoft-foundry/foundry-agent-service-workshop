"""Tests for check_deps.py.

Run: python -m unittest discover -s .github/scripts -p "test_*.py"
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_deps  # noqa: E402

HASH = "sha256:" + "a" * 64
DIGEST = "sha256:" + "b" * 64
SHA = "c" * 40


class CheckDepsTest(unittest.TestCase):
    def scan(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                path = Path(tmp, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            return check_deps.scan(tmp)

    def test_hash_locked_requirements_pass(self):
        text = f"--require-hashes\n--only-binary :all:\n\nidna==3.10 \\\n    --hash={HASH}\n    # via httpx\n"
        self.assertEqual(self.scan({"app/requirements.txt": text}), [])

    def test_unlocked_requirements_reported_once_per_file(self):
        findings = self.scan({"app/requirements.txt": "langchain>=1.4,<2\nidna==3.10\n"})
        self.assertEqual([f.rule for f in findings], ["python-lock"])
        self.assertIn("2 of 2 requirements have no hash", findings[0].message)
        self.assertIn("1 of 2 aren't pinned", findings[0].message)
        self.assertIn("--require-hashes or --only-binary :all:", findings[0].message)

    def test_pyproject_needs_a_uv_lock(self):
        pyproject = '[project]\nname = "svc"\nversion = "0"\ndependencies = ["mcp>=2"]\n'
        self.assertEqual([f.rule for f in self.scan({"svc/pyproject.toml": pyproject})], ["python-lock"])
        self.assertEqual(self.scan({"svc/pyproject.toml": pyproject, "svc/uv.lock": "version = 1\n"}), [])

    def test_uv_lock_sources_outside_pypi(self):
        lock = (
            '[[package]]\nname = "a"\nsource = { registry = "https://pypi.org/simple" }\n'
            '[[package]]\nname = "b"\nsource = { registry = "https://pkgs.example.com/simple" }\n'
        )
        findings = self.scan({"uv.lock": lock})
        self.assertEqual([(f.rule, f.line) for f in findings], [("package-index", 6)])

    def test_extra_index_reported_without_showing_the_password(self):
        text = (
            "--require-hashes\n--only-binary :all:\n"
            "--extra-index-url https://bot:s3cret@example.com/simple\n"
            f"idna==3.10 --hash={HASH}\n"
        )
        findings = self.scan({"requirements.txt": text})
        self.assertEqual(sorted(f.rule for f in findings), ["package-index", "registry-credentials"])
        self.assertFalse(any("s3cret" in f.message for f in findings))

    def test_npmrc_tokens_and_registries(self):
        npmrc = "ignore-scripts=true\n//registry.npmjs.org/:_authToken=npm_abc123\nregistry=https://example.com/npm/\n"
        findings = self.scan({".npmrc": npmrc})
        self.assertEqual(sorted(f.rule for f in findings), ["package-index", "registry-credentials"])
        self.assertFalse(any("npm_abc123" in f.message for f in findings))
        safe = "ignore-scripts=true\n//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n"
        self.assertEqual(self.scan({".npmrc": safe}), [])

    def test_npm_lock_needs_integrity_from_the_public_registry(self):
        lock = {"lockfileVersion": 3, "packages": {
            "": {"name": "web"},
            "node_modules/a": {"resolved": "https://registry.npmjs.org/a/-/a-1.0.0.tgz", "integrity": "sha512-x"},
            "node_modules/b": {"version": "1.0.0"},
            "node_modules/c": {"resolved": "https://feed.example.com/c/-/c-1.0.0.tgz", "integrity": "sha512-y"},
        }}
        manifest = '{"dependencies": {"a": "^1.0.0"}}'
        findings = self.scan({"web/package.json": manifest, "web/package-lock.json": json.dumps(lock)})
        self.assertEqual([f.rule for f in findings], ["npm-lock"])
        self.assertIn("1 of 3 packages have no integrity hash", findings[0].message)
        self.assertIn("1 resolve from feed.example.com", findings[0].message)
        self.assertEqual([f.rule for f in self.scan({"web/package.json": manifest})], ["npm-lock"])
        self.assertEqual(self.scan({"api/package.json": '{"scripts": {"start": "node server.js"}}'}), [])

    def test_base_images_in_dockerfiles_and_bicep(self):
        dockerfile = (
            "FROM python:3.13-slim AS build\n"
            "COPY --from=ghcr.io/astral-sh/uv:0.7.20 /uv /usr/local/bin/uv\n"
            f"FROM mcr.microsoft.com/azurelinux/base/python:3.12@{DIGEST}\n"
            "COPY --from=build /app /app\n"
        )
        bicep = "image: 'mcr.microsoft.com/azuredocs/aci-helloworld:latest'\nimage: '${registry}/api:${tag}'\n"
        findings = self.scan({
            "svc/Dockerfile": dockerfile,
            "svc/Dockerfile.dockerignore": "FROM ignored\n",
            "infra/main.bicep": bicep,
        })
        self.assertEqual(
            [(f.path, f.line) for f in findings],
            [("infra/main.bicep", 1), ("svc/Dockerfile", 1), ("svc/Dockerfile", 2)],
        )

    def test_actions_pinned_to_a_commit(self):
        workflow = (
            "steps:\n"
            "  - uses: actions/checkout@v4\n"
            f"  - uses: actions/setup-python@{SHA} # v5.6.0\n"
            "  - uses: ./.github/actions/local\n"
        )
        findings = self.scan({".github/workflows/ci.yml": workflow})
        self.assertEqual([(f.rule, f.line) for f in findings], [("action-pin", 2)])

    def test_lessons_install_from_the_lockfile(self):
        lesson = (
            "    npm --prefix hosted-agent-labs/06/frontend install\n"
            "    npm --prefix hosted-agent-labs/06/frontend ci\n"
            "    npm run dev\n"
            "The CLI clients are installed with npm and run locally.\n"
            "Then run `npm i` again.\n"
            "    uv pip install -r hosted-agent-labs/08/requirements.txt\n"
            "    uv run python hosted-agent-labs/08/delete_memories.py\n"
            "    uv run --with-requirements hosted-agent-labs/08/requirements.txt \\\n"
            "    uv run -w requests python check.py\n"
            "    uv run --with-editable . python check.py\n"
        )
        for path in (
            "getting-started/01-prerequisites/README.md",
            "hosted-agent-labs/06/README.md",
            "prompt-agent-labs/README.md",
        ):
            with self.subTest(path=path):
                findings = self.scan({path: lesson, "docs/notes.md": "npm install\n"})
                self.assertEqual(
                    [(f.rule, f.line) for f in findings],
                    [("lab-install", n) for n in (1, 5, 8, 9)],
                )
                self.assertIn("uv run --with-requirements", findings[2].message)

    def test_only_enforced_rules_fail(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_STEP_SUMMARY", None)
            os.environ.pop("GITHUB_ACTIONS", None)
            Path(tmp, "requirements.txt").write_text("idna>=3\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(check_deps.main(["--root", tmp]), 0)
                self.assertEqual(check_deps.main(["--root", tmp, "--strict"]), 1)
                workflow = Path(tmp, ".github", "workflows", "ci.yml")
                workflow.parent.mkdir(parents=True)
                workflow.write_text("steps:\n  - uses: actions/checkout@v4\n", encoding="utf-8")
                self.assertEqual(check_deps.main(["--root", tmp]), 1)
        self.assertIn("RESULT: WARN", output.getvalue())
        self.assertIn("RESULT: FAIL", output.getvalue())


if __name__ == "__main__":
    unittest.main()
