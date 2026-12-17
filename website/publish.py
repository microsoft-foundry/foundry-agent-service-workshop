"""Select publications, package the validated artifact, and verify deployment."""

import argparse
import json
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

SMOKE_ROUTES = (
    "",
    "labs/00-getting-ready/",
    "labs/01-hosted-agent/",
    "labs/03-tools-toolbox/01-foundry-iq/",
    "labs/05-security-and-governance/01-security-in-this-workshop/",
    "labs/02-observability-and-evals/01-observability/",
    "labs/02-observability-and-evals/02-evals/",
    "labs/04-memory/",
    "prompt-agents/",
    "prompt-agents/01-prompt-agent/",
    "prompt-agents/02-tools-and-skills/02-foundry-iq/",
    "prompt-agents/03-evaluations/",
)
REQUIRED_ASSETS = (
    "assets/workshop.css",
    "assets/workshop.js",
    "assets/theme.js",
    "assets/foundry.svg",
    "assets/icons.svg",
    "search/search_index.json",
    "references/labs/02-observability-and-evals/02-evals/data/refund-queries.jsonl",
    "references/prompt-agents/03-evaluations/data/return-email-queries.jsonl",
)


class PublishedPage(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.revisions = []
        self.publications = []
        self.resources = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if revision := attrs.get("data-publication-revision"):
            self.revisions.append(revision)
            self.publications.append(attrs.get("data-publication-mode"))
        if tag in {"script", "img", "use"} and attrs.get("src", attrs.get("href")):
            self.resources.append(attrs.get("src", attrs.get("href")))
        if tag == "link" and attrs.get("rel") in {"stylesheet", "icon"}:
            self.resources.append(attrs["href"])


def smoke(args):
    base = args.url.rstrip("/") + "/"
    if urlsplit(base).path != "/foundry-agent-service-workshop/":
        raise ValueError(
            "Smoke checks require the /foundry-agent-service-workshop/ project prefix."
        )

    def fetch(url):
        request = Request(url, headers={"Cache-Control": "no-cache"})
        with urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise ValueError(f"Unexpected HTTP {response.status}: {url}")
            final = urlsplit(response.url)
            if final.netloc != urlsplit(base).netloc or not final.path.startswith(
                urlsplit(base).path
            ):
                raise ValueError(f"Resource redirected outside the project site: {response.url}")
            content = response.read()
            if not content:
                raise ValueError(f"Empty resource: {url}")
            print(f"OK {response.status} {url}")
            return content

    manifest = json.loads(fetch(urljoin(base, "publication.json")))
    for key, expected in (
        ("revision", args.revision),
        ("branch", args.branch),
        ("publication", args.publication),
    ):
        if manifest.get(key) != expected:
            raise ValueError(f"Published {key}: expected {expected!r}, got {manifest.get(key)!r}")
    assets = {urljoin(base, asset) for asset in REQUIRED_ASSETS}
    for route in SMOKE_ROUTES:
        url = urljoin(base, route)
        content = fetch(url).decode()
        page = PublishedPage(content)
        if page.revisions != [args.revision]:
            raise ValueError(f"Missing or stale page provenance: {url}")
        if page.publications != [args.publication]:
            raise ValueError(f"Missing or incorrect page publication mode: {url}")
        for resource in page.resources:
            target = urlsplit(urljoin(url, resource))
            if target.netloc != urlsplit(base).netloc or not target.path.startswith(
                urlsplit(base).path
            ):
                raise ValueError(f"External or root-hosted runtime resource: {resource}")
            assets.add(target._replace(fragment="").geturl())
    for asset in sorted(assets):
        fetch(asset)
    print(f"Verified {args.publication}: {args.branch}@{args.revision}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    select = commands.add_parser("select")
    select.add_argument("--event", required=True)
    select.add_argument("--branch", required=True)
    select.add_argument("--mode", default="")
    select.add_argument("--draft-branch", default="")
    package = commands.add_parser("package")
    package.add_argument("--source", type=Path, required=True)
    package.add_argument("--output", type=Path, required=True)
    package.add_argument("--target", choices=["azure", "pages"], default="azure")
    deployed = commands.add_parser("smoke")
    deployed.add_argument("--url", required=True)
    deployed.add_argument("--branch", required=True)
    deployed.add_argument("--revision", required=True)
    deployed.add_argument("--publication", choices=["draft", "release"], required=True)
    args = parser.parse_args()
    if args.command == "package":
        if not (args.source / "publication.json").is_file():
            raise ValueError("Only a provenance-bearing publication artifact may be packaged.")
        if args.target == "pages":
            # A project Pages site already serves the artifact from /foundry-agent-service-workshop/.
            shutil.copytree(args.source, args.output)
            (args.output / ".nojekyll").touch()
            print(args.output)
            return
        args.output.mkdir(parents=True, exist_ok=False)
        shutil.copytree(args.source, args.output / "foundry-agent-service-workshop")
        (args.output / "index.html").write_text(
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            "<title>Microsoft Foundry Agent Service Workshop</title>"
            '<meta http-equiv="refresh" content="0;url=/foundry-agent-service-workshop/">'
            '</head><body><a href="/foundry-agent-service-workshop/">'
            "Open the workshop</a></body></html>\n"
        )
        (args.output / "staticwebapp.config.json").write_text(
            json.dumps(
                {
                    "routes": [
                        {
                            "route": "/",
                            "redirect": "/foundry-agent-service-workshop/",
                            "statusCode": 302,
                        }
                    ],
                    "mimeTypes": {".mjs": "text/javascript"},
                }
            )
            + "\n"
        )
        print(args.output)
        return
    if args.command == "smoke":
        smoke(args)
        return
    publication = ""
    if args.event in {"push", "workflow_dispatch"}:
        if (
            args.event == "push"
            and args.mode == "draft"
            and args.draft_branch
            and args.branch == args.draft_branch
        ):
            publication = "draft"
        elif args.mode == "main" and args.branch == "main":
            publication = "release"
    print(json.dumps({"publish": bool(publication), "publication": publication}))


if __name__ == "__main__":
    main()
