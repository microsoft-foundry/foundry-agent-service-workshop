"""Adapt canonical GitHub lessons at build time; never write into source records."""

import importlib
import json
import os
import posixpath
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File

import prompt_architecture

# mkdocs serve re-runs this hook file on each rebuild; reload so watched map edits appear.
render_prompt_architecture = importlib.reload(prompt_architecture).render

ROOT = Path(__file__).resolve().parent.parent
LESSONS = {}
REPOSITORY = "https://github.com/microsoft-foundry/foundry-agent-service-workshop"
LINK = re.compile(r"(!?\[[^\]]*\]\()([^\s)]+)([^)]*\))")
HTML_IMAGE = re.compile(r'(<img\b[^>]*?\bsrc=")([^"]+)(")')
# Keep published links stable when the canonical lesson sources move.
LESSON_ROOTS = (
    ("labs/00-getting-ready/", "getting-started/"),
    ("prompt-agents/", "prompt-agent-labs/"),
    ("labs/", "hosted-agent-labs/"),
)
TRACK_LANDINGS = {"prompt-agent-labs/README.md": "prompt-agents/index.md"}


def source_path(route):
    for public, source in LESSON_ROOTS:
        if route.startswith(public):
            return source + route.removeprefix(public)
    return route


def on_config(config):
    if site_url := os.environ.get("SITE_URL"):
        config.site_url = site_url
    publication = os.environ.get("SITE_PUBLICATION", "")
    if publication:
        branch = os.environ.get("SITE_SOURCE_BRANCH", "")
        revision = os.environ.get("SITE_SOURCE_REVISION", "")
        run_url = os.environ.get("SITE_RUN_URL", "")
        if (
            publication not in {"draft", "release"}
            or not branch
            or not re.fullmatch(r"[0-9a-f]{40}", revision)
            or not run_url.startswith(REPOSITORY + "/actions/runs/")
        ):
            raise PluginError(
                "Publication requires a mode, source branch, commit SHA, and run URL."
            )
        config.extra["publication"] = {
            "publication": publication,
            "branch": branch,
            "revision": revision,
            "run_url": run_url,
        }

    def selected_pages(items):
        for item in items:
            for destination in item.values():
                if isinstance(destination, list):
                    yield from selected_pages(destination)
                elif destination not in TRACK_LANDINGS.values() and any(
                    destination.startswith(public) for public, _source in LESSON_ROOTS
                ):
                    yield destination

    # Navigation is the lesson allowlist, not a recursive repository copy.
    LESSONS.clear()
    LESSONS.update(
        (Path(source_path(destination)).with_name("README.md").as_posix(), destination)
        for destination in selected_pages(config.nav)
    )
    return config


def on_files(files, config):
    if publication := config.extra.get("publication"):
        files.append(
            File.generated(config, "publication.json", content=json.dumps(publication) + "\n")
        )
    assets = {}
    for source, destination in LESSONS.items():
        text = (ROOT / source).read_text()

        def reference(match, source=source, destination=destination):
            target = urlsplit(match[2])
            if target.scheme or target.netloc or not target.path:
                return match[0]
            path = (ROOT / source).parent.joinpath(unquote(target.path)).resolve()
            if not path.is_relative_to(ROOT) or not path.exists():
                raise PluginError(f"Missing or out-of-repository reference: {source}: {match[2]}")
            if path.is_dir() and (path / "README.md").is_file():
                path /= "README.md"
            relative = path.relative_to(ROOT).as_posix()
            suffix = ("?" + target.query if target.query else "") + (
                "#" + target.fragment if target.fragment else ""
            )
            if lesson := LESSONS.get(relative) or TRACK_LANDINGS.get(relative):
                url = posixpath.relpath(lesson, posixpath.dirname(destination))
            elif relative == "README.md":
                url = posixpath.relpath("index.md", posixpath.dirname(destination))
            elif path.is_dir():
                url = f"{REPOSITORY}/tree/main/{quote(relative)}/"
            elif any(part.startswith(".") for part in path.relative_to(ROOT).parts):
                url = f"{REPOSITORY}/blob/main/{quote(relative)}"
            elif path.suffix.lower() != ".md":
                # Only referenced assets are included, never the entire repository.
                public_path = relative
                for prefix, source_prefix in LESSON_ROOTS:
                    if relative.startswith(source_prefix):
                        public_path = prefix + relative.removeprefix(source_prefix)
                        break
                asset = "references/" + public_path
                assets[asset] = path
                url = "/foundry-agent-service-workshop/" + quote(asset)
            else:
                url = f"{REPOSITORY}/blob/main/{quote(relative)}"
            return match[1] + url + suffix + match[3]

        text = HTML_IMAGE.sub(reference, LINK.sub(reference, text))
        text = text.replace("<details", '<details markdown="1"')
        # GitHub alerts keep their canonical form in the README, not in staging.
        text = re.sub(
            r"^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\n((?:>.*\n?)+)",
            lambda m: (
                f'!!! {m[1].lower()} "{m[1].title()}"\n'
                + "".join(
                    "    " + line.removeprefix("> ").removeprefix(">") + "\n"
                    for line in m[2].splitlines()
                )
            ),
            text,
            flags=re.MULTILINE,
        )
        heading = text.splitlines()[0].removeprefix("# ")
        staging = ROOT / "website/.build/staging"
        staged = staging / destination
        staged.parent.mkdir(parents=True, exist_ok=True)
        parts = Path(destination).parts
        optional = parts[1] == "optional"
        subtopic = len(parts) > (4 if optional else 3)
        kind = ("Optional" if optional else "Core") + (
            " subtopic" if subtopic else " extension" if optional else " lab"
        )
        icons = ["compass", "bot", "activity", "tools", "memory", "shield", "chat", "spark", "flag"]
        if parts[0] == "prompt-agents":
            icons = ["compass", "bot", "tools", "activity", "shield", "chat", "flag"]
        icon = "layers" if optional else icons[int(parts[1][:2])]
        if parts[1] == "00-getting-ready" and subtopic:
            icon = ["check", "terminal", "cloud"][int(parts[2][:2]) - 1]
        metadata = {
            "status": config.extra["lesson_status"].get(source, "Outline"),
            "heading": heading,
            "kind": kind,
            "icon": icon,
        }
        staged.write_text(
            "---\n"
            + "".join(f"{key}: {json.dumps(value)}\n" for key, value in metadata.items())
            + "---\n\n"
            + text
        )
        # This pinned theme copies raw Markdown using abs_src_path after rendering.
        files.append(File(destination, str(staging), config.site_dir, True))
    for destination, path in assets.items():
        files.append(File.generated(config, destination, content=path.read_bytes()))
    return files


def on_post_page(output, **kwargs):
    # Use the MkDocs index with our origin-relative search UI, not the upstream
    # bootstrap whose worker is coupled to the configured canonical host/port.
    return re.sub(r'<script src="[^"]*search/main\.js"></script>', "", output)


LAB_META = re.compile(
    r"<p>((?:<strong>[^<>]+</strong>\s*(?:\u00b7|&middot;)\s*)+<strong>[^<>]+</strong>)</p>"
)


def render_lesson_journey(match):
    entries = re.findall(
        r'<tr>\s*<td><a href="([^"]+)">(.*?)</a></td>\s*<td>(.*?)</td>\s*</tr>',
        match[1],
        flags=re.DOTALL,
    )
    stops = [
        ("compass", "info"),
        ("bot", "positive"),
        ("activity", "caution"),
        ("tools", "info"),
        ("memory", "positive"),
        ("shield", "caution"),
        ("chat", "accent"),
        ("tune", "info"),
        ("flag", "positive"),
    ]
    if len(entries) != len(stops):
        raise PluginError("Getting ready's journey must contain all nine linked core topics.")
    cards = []
    for (href, title, description), (icon, tone) in zip(entries, stops, strict=True):
        cards.append(
            f'<li data-tone="{tone}"><a href="{href}"><span class="journey-icon">'
            '<svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            f'<use href="../../assets/icons.svg#{icon}"></use></svg></span>'
            f'<span class="journey-body"><h3>{title}</h3><p>{description}</p></span>'
            '<svg class="ui-icon journey-arrow" viewBox="0 0 24 24" aria-hidden="true" '
            'focusable="false"><use href="../../assets/icons.svg#arrow-right"></use>'
            "</svg></a></li>"
        )
    return (
        '<div class="lesson-journey"><ol class="journey-rail" role="list">'
        + "".join(cards)
        + "</ol></div>"
    )


LESSON_DIAGRAMS = {
    "labs/00-getting-ready/README.md": ("first-conversation.html", "first-conversation.svg"),
    "labs/01-hosted-agent/README.md": ("hosted-agent.html", "hosted-agent-flow.svg"),
    "labs/01-hosted-agent/01-create-langgraph-agent/README.md": (
        "local-agent.html",
        "local-agent-flow.svg",
    ),
    "labs/01-hosted-agent/02-deploy-to-foundry-agents/README.md": (
        "hosted-agent.html",
        "hosted-agent-flow.svg",
    ),
    "labs/02-observability-and-evals/README.md": (
        "observability-evals.html",
        "observability-evals.svg",
    ),
    "labs/02-observability-and-evals/01-observability/README.md": (
        "observability.html",
        "observability-flow.svg",
    ),
    "labs/02-observability-and-evals/02-evals/README.md": ("evals.html", "evals-flow.svg"),
    "labs/03-tools-toolbox/README.md": ("tools-toolbox.html", "tools-overview.svg"),
    "labs/03-tools-toolbox/01-foundry-iq/README.md": ("foundry-iq.html", "foundry-iq-flow.svg"),
    "labs/03-tools-toolbox/02-mcp/README.md": ("mcp.html", "mcp-flow.svg"),
    "labs/03-tools-toolbox/03-web-api/README.md": ("web-api.html", "web-api-flow.svg"),
    "labs/03-tools-toolbox/04-toolbox/README.md": ("toolbox.html", "toolbox-flow.svg"),
    "labs/04-memory/README.md": ("memory.html", "memory-flow.svg"),
    "labs/05-security-and-governance/README.md": (
        "security-overview.html",
        "security-overview.svg",
    ),
    "labs/05-security-and-governance/01-security-in-this-workshop/README.md": (
        "identity-flow.html",
        "identity-flow.svg",
    ),
    "labs/06-user-interface/README.md": ("web-chat.html", "web-chat-flow.svg"),
    "labs/07-latency/README.md": ("latency.html", "latency-flow.svg"),
}


def on_page_content(html, page, **kwargs):
    html = re.sub(
        r"(<p><strong>(?:Preview checkpoint|Checkpoint):</strong>.*?</p>)",
        r'<aside class="checkpoint" aria-label="Checkpoint">\1</aside>',
        html,
        flags=re.DOTALL,
    )
    if page.file.src_uri == LESSONS["getting-started/README.md"]:
        html, journey_count = re.subn(
            r'<div class="lesson-journey">\s*<div class="table-wrapper">\s*'
            r"(<table>.*?</table>)\s*</div>\s*</div>",
            render_lesson_journey,
            html,
            flags=re.DOTALL,
        )
        if journey_count != 1:
            raise PluginError("Getting ready must contain one renderable lesson journey.")
    # Give every lesson table its own scroll container so narrow screens never
    # push the page sideways, and so borders follow the cells rather than the row.
    html = re.sub(
        r"(<table>.*?</table>)", r'<div class="table-wrap">\1</div>', html, flags=re.DOTALL
    )
    # A lesson's "at a glance" line is bold facts joined by middots; show them as chips.
    html = LAB_META.sub(
        lambda match: (
            '<p class="lab-meta">'
            + "".join(
                f"<span>{fact}</span>"
                for fact in re.findall(r"<strong>([^<>]+)</strong>", match[1])
            )
            + "</p>"
        ),
        html,
    )
    sections = ()
    if page.file.src_uri == LESSONS["getting-started/README.md"]:
        sections = ("map-your-learning-journey",)
    elif page.file.src_uri == LESSONS["getting-started/01-prerequisites/README.md"]:
        sections = (
            "check-your-azure-access",
            "check-your-permissions",
            "check-your-local-tools",
        )
    elif page.file.src_uri == LESSONS["getting-started/02-coding-agent/README.md"]:
        sections = ("prepare-your-workspace",)
    if sections:
        icons = posixpath.relpath("assets/icons.svg", posixpath.dirname(page.file.src_uri))

        def fold_section(match):
            heading, anchor, body = match.groups()
            if anchor != "map-your-learning-journey":
                introduction = re.match(r"\s*<p>(.*?)</p>(.*)", body, flags=re.DOTALL)
                if introduction is None:
                    raise PluginError(
                        f"Collapsible check '{anchor}' needs an introductory paragraph."
                    )
                heading = (
                    heading.removesuffix("</h2>")
                    + f'<span class="step-description">{introduction[1]}</span></h2>'
                )
                body = introduction[2]
            expanded = (
                " open"
                if anchor
                in {
                    "check-your-azure-access",
                    "prepare-your-workspace",
                    "1-check-your-starting-point-and-read-the-skill",
                }
                else ""
            )
            return (
                f'<details class="lesson-step"{expanded}><summary>{heading}'
                '<svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
                f'<use href="{icons}#chevron"></use></svg></summary>'
                f'<div class="step-body">{body}</div></details>'
            )

        html, count = re.subn(
            r'(<h2 id="('
            + "|".join(re.escape(section) for section in sections)
            + r')">.*?</h2>)(.*?)(?=<h2 |\Z)',
            fold_section,
            html,
            flags=re.DOTALL,
        )
        if count != len(sections):
            raise PluginError(
                f"Expected {len(sections)} collapsible sections in {page.file.src_uri}; "
                f"found {count}."
            )
    if page.file.src_uri.startswith("prompt-agents/"):
        route = page.file.src_uri.removeprefix("prompt-agents/")
        if route != "index.md":
            figure = render_prompt_architecture(route)
            if route in {"04-security-and-governance/index.md", "05-user-interface/index.md"}:
                html = re.sub(
                    r'<p>\s*<img\b[^>]*\bsrc="[^"]*/(?:security-overview|web-chat-flow)\.svg"[^>]*>\s*</p>',
                    lambda _: figure,
                    html,
                    count=1,
                )
            else:
                html = re.sub(r"<h2\b", lambda _: figure + "\n<h2", html, count=1)
            if figure not in html:
                raise PluginError(f"{page.file.src_uri} must contain an architecture diagram.")
    # Replace the GitHub-friendly diagram with the site's theme-aware figure.
    diagram = LESSON_DIAGRAMS.get(Path(page.file.src_uri).with_name("README.md").as_posix())
    if diagram:
        fragment, image_name = diagram
        pattern = rf'<p>\s*<img\b(?=[^>]*\bsrc="[^"]*/{re.escape(image_name)}")[^>]*>\s*</p>'
        icons = posixpath.relpath("assets/icons.svg", posixpath.dirname(page.file.src_uri))
        figure = re.sub(
            r'href="(?:\.\./)+assets/icons\.svg',
            f'href="{icons}',
            (ROOT / "website/overrides/diagrams" / fragment).read_text(),
        )
        html, count = re.subn(
            pattern,
            lambda _: figure,
            html,
            count=1,
            flags=re.DOTALL,
        )
        if count != 1:
            raise PluginError(f"{page.file.src_uri} must contain one diagram to replace.")
    return html
