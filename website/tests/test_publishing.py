"""Exercise the publishing command used by CI, without deploying during tests."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from manage import server


class PublishingContract(unittest.TestCase):
    def test_selected_artifact_has_no_banners_and_verifiable_deployed_revision(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        output = Path(temporary.name) / "foundry-agent-service-workshop"
        revision = "a" * 40
        environment = dict(
            os.environ,
            SITE_PUBLICATION="release",
            SITE_SOURCE_BRANCH="main",
            SITE_SOURCE_REVISION=revision,
            SITE_RUN_URL="https://github.com/microsoft-foundry/foundry-agent-service-workshop/actions/runs/1",
            SITE_URL="https://workshop-example.pages.github.io/foundry-agent-service-workshop/",
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "mkdocs",
                "build",
                "--strict",
                "-f",
                str(HERE / "mkdocs.yml"),
                "--site-dir",
                str(output),
            ],
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        manifest = json.loads((output / "publication.json").read_text())
        self.assertEqual(
            manifest,
            {
                "publication": "release",
                "branch": "main",
                "revision": revision,
                "run_url": environment["SITE_RUN_URL"],
            },
        )
        for route in (
            "",
            "labs/00-getting-ready/",
            "labs/00-getting-ready/03-setting-up-foundry/",
            "labs/01-hosted-agent/",
            "labs/03-tools-toolbox/01-foundry-iq/",
            "labs/05-basic-security-and-governance/01-security-in-this-workshop/",
        ):
            content = (output / route / "index.html").read_text()
            self.assertNotIn("Draft for review", content)
            self.assertNotIn("Workshop in development.", content)
            self.assertNotIn("Local preview.", content)
            self.assertIn('data-publication-mode="release"', content)
            self.assertIn('data-publication-branch="main"', content)
            self.assertIn(f'data-publication-revision="{revision}"', content)
            self.assertNotIn("http://127.0.0.1:8000", content)

        # Pages serves the project site from /foundry-agent-service-workshop/.
        pages = Path(temporary.name) / "pages"
        deployment = pages / "foundry-agent-service-workshop"
        subprocess.run(
            [
                sys.executable,
                str(HERE / "publish.py"),
                "package",
                "--source",
                str(output),
                "--output",
                str(deployment),
                "--target",
                "pages",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        for path in output.rglob("*"):
            if path.is_file():
                copied = deployment / path.relative_to(output)
                self.assertEqual(path.read_bytes(), copied.read_bytes())
        self.assertEqual(
            {path.name for path in deployment.iterdir()},
            {path.name for path in output.iterdir()} | {".nojekyll"},
        )
        with server(0, pages) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                command = [
                    sys.executable,
                    str(HERE / "publish.py"),
                    "smoke",
                    "--url",
                    f"http://127.0.0.1:{http.server_port}/foundry-agent-service-workshop/",
                    "--branch",
                    "main",
                    "--revision",
                    revision,
                    "--publication",
                    "release",
                ]
                good = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
                wrong = subprocess.run(
                    [*command[:-3], "b" * 40, *command[-2:]],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    wrong.returncode, 0, "A stale deployment must fail smoke checks"
                )
                home = deployment / "index.html"
                content = home.read_text()
                home.write_text(content.replace('data-publication-mode="release"', ""))
                unlabeled = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertNotEqual(
                    unlabeled.returncode, 0, "Missing publication metadata must fail smoke checks"
                )
                home.write_text(content)
                (deployment / "assets/icons.svg").unlink()
                missing = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertNotEqual(missing.returncode, 0, "A missing required asset must fail")
            finally:
                http.shutdown()
                thread.join()

    def selection(self, event, branch, mode="draft", draft_branch="feat/workshop-site"):
        result = subprocess.run(
            [
                sys.executable,
                str(HERE / "publish.py"),
                "select",
                "--event",
                event,
                "--branch",
                branch,
                "--mode",
                mode,
                "--draft-branch",
                draft_branch,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(result.stdout)

    def test_only_selected_pushes_publish_and_launch_requires_explicit_transition(self):
        self.assertEqual(
            self.selection("push", "feat/workshop-site"),
            {"publish": True, "publication": "draft"},
        )
        for event, branch, mode, draft in (
            ("pull_request", "feat/workshop-site", "draft", "feat/workshop-site"),
            ("push", "other", "draft", "feat/workshop-site"),
            ("push", "main", "draft", "feat/workshop-site"),
            ("push", "feat/workshop-site", "", "feat/workshop-site"),
            ("push", "feat/workshop-site", "draft", ""),
            ("push", "main", "typo", "feat/workshop-site"),
            ("push", "feat/workshop-site", "main", "feat/workshop-site"),
            ("workflow_dispatch", "feat/workshop-site", "main", "feat/workshop-site"),
            ("workflow_dispatch", "main", "disabled", "feat/workshop-site"),
            ("workflow_dispatch", "feat/workshop-site", "draft", "feat/workshop-site"),
        ):
            with self.subTest(event=event, branch=branch, mode=mode, draft=draft):
                self.assertEqual(
                    self.selection(event, branch, mode, draft),
                    {"publish": False, "publication": ""},
                )
        self.assertEqual(
            self.selection("push", "main", "main"),
            {"publish": True, "publication": "release"},
        )
        self.assertEqual(
            self.selection("workflow_dispatch", "main", "main"),
            {"publish": True, "publication": "release"},
        )


if __name__ == "__main__":
    unittest.main()
