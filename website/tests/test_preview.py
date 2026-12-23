"""Outside-in acceptance of the built workshop site and its reader interactions."""

import hashlib
import json
import os
import re
import sys
import threading
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from hooks import LESSON_DIAGRAMS, source_path
from manage import build, server

PREFIX = "/foundry-agent-service-workshop/"
ROUTES = ["", "labs/00-getting-ready/", "labs/01-hosted-agent/"]
HOSTED = "hosted-agents/"
TRACK_ROUTES = ["prompt-agents/", HOSTED, "voice-agents/"]
AGENT_GUIDE = "choose-an-agent/"
CONTRIBUTORS = "contributors/"
LESSON_ROUTES = [
    "labs/00-getting-ready/",
    "labs/00-getting-ready/01-prerequisites/",
    "labs/00-getting-ready/02-coding-agent/",
    "labs/00-getting-ready/03-setting-up-foundry/",
    "labs/01-hosted-agent/",
    "labs/01-hosted-agent/01-create-langgraph-agent/",
    "labs/01-hosted-agent/02-deploy-to-foundry-agents/",
    "labs/02-observability-and-evals/",
    "labs/02-observability-and-evals/01-observability/",
    "labs/02-observability-and-evals/02-evals/",
    "labs/03-tools-toolbox/",
    "labs/03-tools-toolbox/01-foundry-iq/",
    "labs/03-tools-toolbox/02-mcp/",
    "labs/03-tools-toolbox/03-web-api/",
    "labs/03-tools-toolbox/04-toolbox/",
    "labs/04-memory/",
    "labs/05-security-and-governance/",
    "labs/05-security-and-governance/01-security-in-this-workshop/",
    "labs/06-user-interface/",
    "labs/07-latency/",
    "labs/08-clean-up/",
]
PROMPT_ROUTES = [
    "prompt-agents/" + route + "/"
    for route in (
        "01-prompt-agent",
        "02-tools-and-skills",
        "02-tools-and-skills/01-web-search",
        "02-tools-and-skills/02-foundry-iq",
        "02-tools-and-skills/03-mcp",
        "02-tools-and-skills/04-web-api",
        "02-tools-and-skills/05-toolbox",
        "03-evaluations",
        "04-security-and-governance",
        "04-security-and-governance/01-security-in-this-workshop",
        "05-user-interface",
        "06-clean-up",
    )
]


class Document(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.ids = set()
        self.references = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for key in ("href", "src"):
            if attrs.get(key) and attrs.get("rel") != "canonical":
                self.references.append((tag, attrs[key]))


def sources():
    paths = [ROOT / "README.md", ROOT / "GLOSSARY.md"]
    for directory in ("getting-started", "hosted-agent-labs", "prompt-agent-labs"):
        paths += list((ROOT / directory).rglob("README.md"))
    paths += list((ROOT / "docs").rglob("*.md"))
    paths += [path for path in (ROOT / "data/synthetic").rglob("*") if path.is_file()]
    return {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


class PreviewAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = sources()
        build()
        cls.http = server(0)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = f"http://127.0.0.1:{cls.http.server_port}"
        cls.base = cls.origin + PREFIX
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()
        cls.screenshots = HERE / "test-results"
        cls.screenshots.mkdir(exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def setUp(self):
        self.context = self.browser.new_context(
            viewport={"width": 1440, "height": 1000},
            color_scheme="light",
            permissions=["clipboard-read", "clipboard-write"],
        )
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on(
            "console",
            lambda message: self.errors.append(message.text) if message.type == "error" else None,
        )
        self.page.on(
            "request",
            lambda request: (
                self.errors.append(f"External runtime request: {request.url}")
                if urlsplit(request.url).netloc != urlsplit(self.origin).netloc
                else None
            ),
        )
        self.page.on(
            "response",
            lambda response: (
                self.errors.append(f"HTTP {response.status}: {response.url}")
                if response.status >= 400
                else None
            ),
        )

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [], "Browser/runtime errors")

    def visit(self, route=""):
        response = self.page.goto(self.base + route, wait_until="networkidle")
        self.assertEqual(response.status, 200)
        if route == ROUTES[1]:
            expect(self.page.get_by_role("img", name="First conversation")).to_have_count(1)
        if route == ROUTES[2]:
            expect(self.page.get_by_role("img", name="Hosted agent request flow")).to_be_visible()
        expect(self.page.get_by_role("button", name="Switch to dark theme")).to_be_visible()

    def test_banners_and_lesson_maturity_labels_are_absent(self):
        publication = os.environ.get("SITE_PUBLICATION", "")
        for route in ("", ROUTES[1], LESSON_ROUTES[-3]):
            self.visit(route)
            expect(self.page.locator(".publication-notice, .hero-status")).not_to_be_attached()
            provenance = self.page.locator("[data-publication-revision]")
            if publication:
                expect(provenance).to_be_hidden()
                expect(provenance).to_have_attribute(
                    "data-publication-branch", os.environ["SITE_SOURCE_BRANCH"]
                )
                expect(provenance).to_have_attribute(
                    "data-publication-revision", os.environ["SITE_SOURCE_REVISION"]
                )
                expect(provenance).to_have_attribute("data-publication-mode", publication)
            else:
                expect(provenance).not_to_be_attached()
            expect(
                self.page.locator(".page-eyebrow, .learning-path").filter(
                    has_text=re.compile(r"Preview content|Outline")
                )
            ).to_have_count(0)
            expect(self.page.locator(".content-badge:not(.agent-type-grid *)")).not_to_be_attached()
            self.page.set_viewport_size({"width": 375, "height": 850})
            self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 375)
            self.page.get_by_role("button", name="Switch to dark theme").click()
            expect(self.page.locator(".publication-notice, .hero-status")).not_to_be_attached()
            self.page.get_by_role("button", name="Switch to light theme").click()

    def test_contributors_show_local_avatars_and_link_to_github_profiles(self):
        self.visit()
        primary = self.page.get_by_role("navigation", name="Primary navigation")
        contributors = primary.get_by_role("link", name="Contributors", exact=True)
        for width in (1366, 1440):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 850})
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), width
                )
                expect(contributors).to_be_in_viewport(ratio=1)
                expect(
                    self.page.get_by_role("button", name="Search", exact=True)
                ).to_be_in_viewport(ratio=1)
                expect(
                    self.page.get_by_role("button", name="Switch to dark theme")
                ).to_be_in_viewport(ratio=1)
        contributors.click()
        expect(self.page).to_have_url(self.base + CONTRIBUTORS)
        expect(self.page.get_by_role("heading", name="Contributors", level=1)).to_be_visible()
        profiles = self.page.locator("#content").get_by_role("link")
        self.assertGreater(profiles.count(), 0)
        expect(profiles.locator("strong").first).to_be_visible()
        for profile in profiles.all():
            handle = profile.inner_text().split()[-1]
            self.assertRegex(handle, r"^@[\w-]+$")
            expect(profile).to_have_attribute("href", f"https://github.com/{handle[1:]}")
            avatar = profile.locator("img")
            expect(avatar).to_have_attribute("alt", "")
            self.assertTrue(avatar.evaluate("image => image.complete && image.naturalWidth > 0"))

        self.page.set_viewport_size({"width": 375, "height": 850})
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 375)
        self.page.get_by_role("button", name="Menu", exact=True).click()
        menu = self.page.get_by_role("dialog", name="Workshop navigation")
        expect(menu.get_by_role("link", name="Contributors", exact=True)).to_be_visible()

    def test_build_routes_references_assets_and_source_preservation(self):
        self.assertEqual(self.before, sources())
        output = HERE / ".build/foundry-agent-service-workshop"
        self.assertFalse((output / "labs/optional").exists())
        self.assertNotIn(
            "labs/optional/", (output / "search/search_index.json").read_text(encoding="utf-8")
        )
        pages = [path for path in output.rglob("*.html") if path.name != "404.html"]
        self.assertEqual(
            {path.relative_to(output).as_posix() for path in pages},
            {"index.html", AGENT_GUIDE + "index.html", CONTRIBUTORS + "index.html"}
            | {track + "index.html" for track in TRACK_ROUTES}
            | {route + "index.html" for route in LESSON_ROUTES + PROMPT_ROUTES},
        )
        documents = {}
        published_sources = {
            source_path(route) + "README.md" for route in LESSON_ROUTES + PROMPT_ROUTES
        }
        for route in ["", AGENT_GUIDE, CONTRIBUTORS, *TRACK_ROUTES, *LESSON_ROUTES, *PROMPT_ROUTES]:
            with urlopen(self.base + route) as response:
                content = response.read().decode()
                document = Document(content)
            self.assertNotIn("labs/optional/", content, route)
            self.assertNotIn("#optional-extensions", content, route)
            documents[self.base + route] = document
            if route and route not in (AGENT_GUIDE, CONTRIBUTORS, *TRACK_ROUTES):
                self.assertNotRegex(content, r'class="page-eyebrow".*?(?:Preview content|Outline)')
                source = ROOT / source_path(route) / "README.md"
                self.assertIn(source.read_text().splitlines()[0].removeprefix("# "), content)
        for url, document in documents.items():
            for tag, reference in document.references:
                target = urlsplit(urljoin(url, reference))
                if target.netloc != urlsplit(self.origin).netloc:
                    self.assertEqual(tag, "a", f"External runtime asset: {reference}")
                    if target.netloc == "github.com" and "/blob/main/" in target.path:
                        relative = unquote(target.path.split("/blob/main/", 1)[1])
                        source = ROOT / relative
                        self.assertTrue(source.is_file(), reference)
                        self.assertNotIn(
                            relative, published_sources, f"Lesson bypasses site: {reference}"
                        )
                    continue
                self.assertTrue(target.path.startswith(PREFIX), reference)
                path = output / unquote(target.path.removeprefix(PREFIX))
                if path.is_dir():
                    path /= "index.html"
                self.assertTrue(path.is_file(), f"{url}: {reference}")
                if target.fragment and path.suffix in {".html", ".svg"}:
                    anchors = Document(path.read_text()).ids
                    self.assertIn(unquote(target.fragment), anchors, f"{url}: {reference}")
        for path in output.rglob("*.css"):
            for reference in re.findall(r"url\(['\"]?([^'\"\)]+)", path.read_text()):
                if reference.startswith("data:"):
                    continue
                self.assertFalse(urlsplit(reference).scheme, f"External CSS asset: {reference}")
                self.assertTrue((path.parent / reference).resolve().is_file(), reference)
        vector = (output / "assets/foundry.svg").read_text()
        self.assertIn("<path", vector)
        self.assertNotIn("<image", vector)

    def test_lesson_content_details_and_copy(self):
        self.visit(ROUTES[1])
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Getting ready")
        step = self.page.locator("article details.lesson-step")
        step.locator(":scope > summary").click()
        expect(self.page.get_by_role("table")).to_have_count(0)
        extra = (
            self.page.locator("details")
            .filter(
                has=self.page.get_by_text(
                    "Extra learning: Why use one scenario throughout the workshop?"
                )
            )
            .last
        )
        paragraph = extra.get_by_text("You keep improving the same assistant", exact=False)
        expect(paragraph).not_to_be_visible()
        extra.locator("summary").click()
        expect(paragraph).to_be_visible()
        self.visit("labs/01-hosted-agent/01-create-langgraph-agent/")
        block = (
            self.page.locator("article pre > code")
            .filter(has_text="def build_agent(")
            .locator("../..")
        )
        code = block.locator("code")
        snippet = code.text_content()
        self.assertGreater(code.locator("span").count(), 0, "Syntax highlighting is missing")
        block.get_by_role("button", name="Copy code", exact=True).click()
        expect(block.get_by_role("button", name="Copied code")).to_be_attached()
        self.assertEqual(
            self.page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n"), snippet
        )
        self.visit("labs/01-hosted-agent/02-deploy-to-foundry-agents/")
        text_block = (
            self.page.locator("article pre > code")
            .filter(has_text="langchain-azure-ai[hosting]")
            .locator("../..")
        )
        text_block.get_by_role("button", name="Copy code", exact=True).click()
        self.assertEqual(
            self.page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n"),
            text_block.locator("code").text_content(),
        )
        self.visit("labs/00-getting-ready/02-coding-agent/")
        extra_table = self.page.locator("details").filter(
            has=self.page.get_by_text("Reference: what the repository provides", exact=True)
        )
        expect(extra_table.get_by_role("table")).not_to_be_visible()
        extra_table.locator("summary").click()
        expect(extra_table.get_by_role("table")).to_be_visible()

    def test_shell_tabs_switch_and_copy(self):
        shell_labels = ["macOS / Linux (bash)", "Windows (PowerShell)"]
        for route in (
            "labs/01-hosted-agent/01-create-langgraph-agent/",
            "labs/01-hosted-agent/02-deploy-to-foundry-agents/",
            "labs/03-tools-toolbox/01-foundry-iq/",
        ):
            with self.subTest(route=route):
                source = (ROOT / source_path(route) / "README.md").read_text(encoding="utf-8")
                lines = [line.rstrip() for line in source.splitlines()]
                bash_count, powershell_count = [
                    lines.count(f'=== "{label}"') for label in shell_labels
                ]
                self.assertGreater(bash_count, 0)
                self.assertEqual(bash_count, powershell_count)
                self.visit(route)
                self.page.evaluate("localStorage.removeItem('workshop-shell-tab')")
                self.visit(route)
                groups = self.page.locator("article .tabbed-set")
                expect(groups).to_have_count(bash_count)
                for group in groups.all():
                    labels = group.locator(":scope > label")
                    expect(labels).to_have_text(shell_labels)
                    panels = group.locator(":scope > .tabbed-content")
                    expect(panels.nth(0)).to_be_visible()
                    expect(panels.nth(1)).to_be_hidden()
                    for index in (1, 0):
                        labels.nth(index).click()
                        panel = panels.nth(index)
                        expect(panel).to_be_visible()
                        expect(panels.nth(1 - index)).to_be_hidden()
                        snippet = panel.locator("pre > code").text_content()
                        panel.get_by_role("button", name="Copy code", exact=True).click()
                        self.assertEqual(
                            self.page.evaluate("navigator.clipboard.readText()").replace(
                                "\r\n", "\n"
                            ),
                            snippet,
                        )

    def test_shell_tabs_keyboard_dark_and_mobile(self):
        for route in (
            "labs/01-hosted-agent/01-create-langgraph-agent/",
            "labs/01-hosted-agent/02-deploy-to-foundry-agents/",
            "labs/03-tools-toolbox/01-foundry-iq/",
        ):
            with self.subTest(route=route):
                self.visit(route)
                self.page.evaluate("localStorage.removeItem('workshop-shell-tab')")
                self.visit(route)
                group = self.page.locator("article .tabbed-set").first
                expect(group).to_have_count(1)
                bash = group.get_by_role("radio", name="macOS / Linux (bash)", exact=True)
                powershell = group.get_by_role("radio", name="Windows (PowerShell)")
                panels = group.locator(":scope > .tabbed-content")
                bash.focus()
                bash.press("ArrowRight")
                expect(powershell).to_be_checked()
                expect(panels.nth(1)).to_be_visible()
                powershell.press("ArrowLeft")
                expect(bash).to_be_checked()
                expect(panels.nth(0)).to_be_visible()
                self.page.get_by_role("button", name="Switch to dark theme").click()
                self.page.set_viewport_size({"width": 375, "height": 850})
                expect(group.locator(":scope > label").nth(0)).to_be_visible()
                expect(group.locator(":scope > label").nth(1)).to_be_visible()
                group.locator(":scope > label").nth(1).click()
                expect(panels.nth(1)).to_be_visible()
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), 375
                )
                lesson = route.rstrip("/").split("/")[-1]
                group.screenshot(path=self.screenshots / f"{lesson}-shell-tabs-dark-mobile.png")
                self.page.set_viewport_size({"width": 1440, "height": 1000})
                self.page.get_by_role("button", name="Switch to light theme").click()

    def test_shell_tabs_sync_persist_scroll_and_storage_fallback(self):
        first_route = "labs/01-hosted-agent/02-deploy-to-foundry-agents/"
        second_route = "labs/03-tools-toolbox/01-foundry-iq/"
        self.visit(first_route)
        groups = self.page.locator("article .tabbed-set")
        count = groups.count()
        self.assertGreater(count, 1)

        # Scroll to a lower tab group, switch it to PowerShell, and check sync + scroll stability.
        target_group = groups.last
        target_group.scroll_into_view_if_needed()
        top_before = target_group.evaluate("el => el.getBoundingClientRect().top")
        target_group.locator(":scope > label").nth(1).click()
        top_after = target_group.evaluate("el => el.getBoundingClientRect().top")
        self.assertLessEqual(abs(top_after - top_before), 2)
        for index in range(count):
            expect(
                groups.nth(index).get_by_role("radio", name="Windows (PowerShell)")
            ).to_be_checked()
            expect(groups.nth(index).locator(":scope > .tabbed-content").nth(1)).to_be_visible()

        # Reloading and navigating to another lesson preserves the PowerShell choice.
        self.page.reload(wait_until="networkidle")
        for index in range(count):
            expect(
                groups.nth(index).get_by_role("radio", name="Windows (PowerShell)")
            ).to_be_checked()
        self.visit(second_route)
        other_groups = self.page.locator("article .tabbed-set")
        self.assertGreater(other_groups.count(), 1)
        for index in range(other_groups.count()):
            expect(
                other_groups.nth(index).get_by_role("radio", name="Windows (PowerShell)")
            ).to_be_checked()

        # Blocked localStorage must not break tab switching or same-page sync.
        blocked_context = self.browser.new_context(viewport={"width": 1440, "height": 1000})
        self.addCleanup(blocked_context.close)
        blocked_context.add_init_script(
            "Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('blocked', 'SecurityError'); } });"
        )
        blocked_page = blocked_context.new_page()
        blocked_errors = []
        blocked_page.on("pageerror", lambda error: blocked_errors.append(str(error)))
        blocked_page.goto(self.base + first_route, wait_until="networkidle")
        blocked_groups = blocked_page.locator("article .tabbed-set")
        blocked_groups.first.locator(":scope > label").nth(1).click()
        for index in range(blocked_groups.count()):
            expect(
                blocked_groups.nth(index).get_by_role("radio", name="Windows (PowerShell)")
            ).to_be_checked()
        self.assertEqual(blocked_errors, [])

    def test_home_journeys_and_canonical_cross_links_stay_on_the_site(self):
        self.visit(HOSTED)
        core = self.page.locator("#core-journey ol a")
        self.assertEqual(
            core.evaluate_all("links => links.map(link => new URL(link.href).pathname)"),
            [
                PREFIX + "labs/00-getting-ready/",
                PREFIX + "labs/01-hosted-agent/",
                PREFIX + "labs/02-observability-and-evals/",
                PREFIX + "labs/03-tools-toolbox/",
                PREFIX + "labs/04-memory/",
                PREFIX + "labs/05-security-and-governance/",
                PREFIX + "labs/06-user-interface/",
                PREFIX + "labs/07-latency/",
                PREFIX + "labs/08-clean-up/",
            ],
        )
        expect(self.page.locator("#optional-extensions")).to_have_count(0)
        core.nth(1).click()
        expect(self.page).to_have_url(self.base + "labs/01-hosted-agent/")
        self.page.locator("article").get_by_role("link", name="Lab 01.1", exact=True).click()
        expect(self.page).to_have_url(self.base + "labs/01-hosted-agent/01-create-langgraph-agent/")

    def test_lab00_scenario_visible_before_setup(self):
        self.visit(ROUTES[1])
        self.assertEqual(
            self.page.locator("article h2").evaluate_all(
                "headings => headings.slice(0, 3).map(heading => heading.id)"
            ),
            ["meet-your-shopping-assistant", "before-you-begin", "map-your-learning-journey"],
        )
        expect(self.page.get_by_role("heading", name="What you'll do")).not_to_be_attached()
        expect(self.page.get_by_role("heading", name="Cleanup", exact=True)).not_to_be_attached()
        diagram = self.page.get_by_role("img", name="First conversation")
        self.assertTrue(diagram.evaluate("el => el.closest('details') === null"))
        expect(self.page.locator("article pre")).to_have_count(0)
        expect(
            self.page.get_by_text(
                "It explains the options; it never approves a refund or sends money."
            )
        ).to_be_visible()
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 390):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(
                        self.page.get_by_text("A customer bought a pair of headphones", exact=False)
                    ).to_be_visible()
                    expect(diagram).to_be_visible()
                    expect(diagram.get_by_text("Shopping assistant", exact=True)).to_be_visible()
                    expect(diagram.get_by_text("First reply", exact=True)).to_be_visible()
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    self.page.screenshot(
                        path=self.screenshots / f"lab00-scenario-{theme}-{width}.png"
                    )
        with self.browser.new_context(java_script_enabled=False) as context:
            page = context.new_page()
            page.goto(self.base + ROUTES[1], wait_until="networkidle")
            expect(page.get_by_role("heading", name="Meet your shopping assistant")).to_be_visible()
            expect(page.get_by_role("img", name="First conversation")).to_be_visible()
            expect(page.get_by_text("A useful first reply:", exact=True)).to_be_visible()

    def test_lab00_collapsed_map_keyboard_and_fragment_entry(self):
        self.visit(ROUTES[1])
        step = self.page.locator("article details.lesson-step")
        expect(step).to_have_count(1)
        body = step.locator(":scope > .step-body")
        expect(body).not_to_be_visible()
        summary = step.locator(":scope > summary")
        summary.focus()
        summary.press("Enter")
        expect(body).to_be_visible()
        summary.press("Enter")
        expect(body).not_to_be_visible()
        for heading in (
            "Before you begin",
            "Next steps",
        ):
            expect(self.page.get_by_role("heading", name=heading)).to_be_visible()
        self.page.locator("#toc").get_by_role(
            "link", name="Meet your shopping assistant", exact=True
        ).click()
        expect(self.page.get_by_role("img", name="First conversation")).to_be_visible()
        self.page.goto(
            self.base + ROUTES[1] + "#map-your-learning-journey", wait_until="networkidle"
        )
        expect(body).to_be_visible()

    def test_lab00_streamlined_flow_and_single_next_step(self):
        self.visit(ROUTES[1])
        self.assertEqual(
            self.page.locator("article h2").evaluate_all(
                "headings => headings.map(heading => heading.id)"
            ),
            [
                "meet-your-shopping-assistant",
                "before-you-begin",
                "map-your-learning-journey",
                "next-steps",
            ],
        )
        expect(self.page.locator("article .checkpoint")).to_have_count(1)
        for heading in ("Validate your understanding", "Troubleshooting", "Cleanup"):
            expect(self.page.get_by_role("heading", name=heading, exact=True)).not_to_be_attached()
            expect(
                self.page.locator("#toc").get_by_role("link", name=heading, exact=True)
            ).not_to_be_attached()
        journey = self.page.locator("article details.lesson-step")
        journey.locator(":scope > summary").click()
        architecture = journey.locator("details").filter(
            has=self.page.get_by_text("Extra learning: Explore the intended architecture")
        )
        architecture_link = architecture.get_by_role("link", name="architecture overview")
        expect(architecture_link).not_to_be_visible()
        architecture.locator("summary").click()
        expect(architecture_link).to_be_visible()
        next_step = self.page.locator("#next-steps + p")
        expect(next_step.get_by_role("link")).to_have_count(1)
        expect(next_step.get_by_role("link")).to_have_text("Prerequisites")
        next_step.get_by_role("link").click()
        expect(self.page).to_have_url(self.base + "labs/00-getting-ready/01-prerequisites/")

    def test_lab00_next_actions_and_prerequisite_handoff(self):
        self.visit(ROUTES[1])
        actions = self.page.locator("#before-you-begin + ol")
        expect(actions.get_by_role("listitem")).to_have_count(4)
        self.assertEqual(
            actions.get_by_role("link").all_text_contents(),
            [
                "Prerequisites",
                "Coding agent setup",
                "Setting up Foundry",
                "Your first agent",
                "prompt agent track",
            ],
        )
        self.assertEqual(
            actions.get_by_role("link").evaluate_all(
                "links => links.map(link => new URL(link.href).pathname)"
            ),
            [
                PREFIX + "labs/00-getting-ready/01-prerequisites/",
                PREFIX + "labs/00-getting-ready/02-coding-agent/",
                PREFIX + "labs/00-getting-ready/03-setting-up-foundry/",
                PREFIX + ROUTES[2],
                PREFIX + "prompt-agents/",
            ],
        )
        expect(actions).to_contain_text("Choose an agent track")
        expect(self.page.locator("article")).not_to_contain_text("environment brief")
        expect(self.page.locator('article h2[id^="step-3"]')).not_to_be_attached()
        self.visit()
        self.page.get_by_role("link", name="Check the prerequisites").click()
        expect(self.page).to_have_url(self.base + "labs/00-getting-ready/01-prerequisites/")
        expect(
            self.page.get_by_text(
                "You don't need a Foundry project or model deployment in advance.", exact=False
            )
        ).to_be_visible()
        expect(self.page.locator("article")).not_to_contain_text("environment brief")
        self.page.locator("article").get_by_role(
            "link", name="Your first agent", exact=True
        ).click()
        expect(self.page).to_have_url(self.base + ROUTES[2])
        expect(self.page.locator("article")).not_to_contain_text("environment brief")
        prerequisite = self.page.locator("article").get_by_role(
            "link", name="Lab 00 - Getting ready", exact=True
        )
        expect(prerequisite).to_be_visible()
        self.assertEqual(prerequisite.evaluate("link => link.href"), self.base + ROUTES[1])

    def test_lab00_journey_cards_reuse_home_styles_and_friendly_names(self):
        self.visit(HOSTED)
        home_cards = self.page.locator("#core-journey .journey-rail a")
        routes = home_cards.evaluate_all("links => links.map(link => new URL(link.href).pathname)")
        shared_style = """el => ({
            radius: getComputedStyle(el).borderRadius,
            decoration: getComputedStyle(el).textDecorationLine,
            titleSize: getComputedStyle(el.querySelector('h3')).fontSize,
            titleMargin: getComputedStyle(el.querySelector('h3')).margin,
            descriptionSize: getComputedStyle(el.querySelector('p')).fontSize,
            descriptionMargin: getComputedStyle(el.querySelector('p')).margin,
        })"""
        home_style = home_cards.first.evaluate(shared_style)
        self.visit(ROUTES[1])
        self.page.locator("article details.lesson-step > summary").click()
        rail = self.page.locator(".lesson-journey .journey-rail")
        cards = rail.get_by_role("link")
        expect(cards).to_have_count(9)
        expect(rail).to_have_attribute("role", "list")
        self.assertEqual(
            cards.evaluate_all("links => links.map(link => new URL(link.href).pathname)"),
            routes,
        )
        self.assertEqual(
            rail.get_by_role("heading").all_text_contents(),
            [
                "Getting ready",
                "Your first agent",
                "Tracing and evaluations",
                "Tools and knowledge",
                "Memory",
                "Security and governance",
                "Web chat",
                "Latency diagnostics",
                "Clean up",
            ],
        )
        expect(self.page.locator("article")).not_to_contain_text(
            re.compile(r"\bLab\s+\d", re.IGNORECASE)
        )
        expect(rail.locator(".journey-icon use")).to_have_count(9)
        expect(rail.locator(".journey-arrow use")).to_have_count(9)
        self.assertEqual(
            rail.get_by_role("listitem").first.evaluate(
                "el => getComputedStyle(el, '::before').width"
            ),
            "2px",
        )
        self.assertEqual(
            rail.get_by_role("listitem").last.evaluate(
                "el => getComputedStyle(el, '::before').display"
            ),
            "none",
        )
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 390):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(rail).to_be_visible()
                    self.assertEqual(cards.first.evaluate(shared_style), home_style)
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    rail.screenshot(path=self.screenshots / f"lab00-journey-{theme}-{width}.png")
        cards.nth(1).focus()
        expect(cards.nth(1)).to_be_focused()
        cards.nth(1).press("Enter")
        expect(self.page).to_have_url(self.base + ROUTES[2])

    def test_prerequisites_actionable_checks_and_responsive_layout(self):
        self.visit("labs/00-getting-ready/01-prerequisites/")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Prerequisites")
        self.assertEqual(
            self.page.locator("article h2").evaluate_all(
                "headings => headings.map(heading => heading.id)"
            ),
            [
                "before-you-begin",
                "check-your-azure-access",
                "check-your-permissions",
                "check-your-local-tools",
                "package-installation-troubleshooting",
                "check-your-setup",
                "next-steps",
            ],
        )
        expect(self.page.locator("article")).not_to_contain_text(
            re.compile(r"\bLab\s+\d", re.IGNORECASE)
        )
        expect(self.page.locator("article")).not_to_contain_text("Preview checkpoint")
        for heading in (
            "Validate your understanding",
            "Troubleshooting",
            "Cleanup",
            "Use the sample data",
        ):
            expect(self.page.get_by_role("heading", name=heading, exact=True)).not_to_be_attached()
        card = self.page.locator("article .next-actions")
        expect(card.get_by_role("listitem")).to_have_count(4)
        expect(
            card.get_by_role("listitem").filter(has_text="Check app-registration requirements.")
        ).to_be_visible()
        for link in card.get_by_role("link").all():
            target = link.get_attribute("href")
            expect(self.page.locator(target)).to_be_visible()
        card.get_by_role("link", name="roles you need", exact=True).click()
        card.get_by_role("link", name="tools you'll use", exact=True).click()
        expect(self.page.get_by_role("table")).to_have_count(4)
        expect(self.page.get_by_role("cell", name="Foundry User", exact=True)).to_have_count(2)
        expect(
            self.page.get_by_role("cell", name="Foundry Project Manager", exact=True)
        ).to_be_visible()
        expect(
            self.page.get_by_text("check both Foundry User grants after creation", exact=False)
        ).to_be_visible()
        expect(self.page.get_by_role("heading", name="Use VS Code (recommended)")).to_be_visible()
        expect(
            self.page.get_by_role("link", name="Visual Studio Code", exact=True)
        ).to_have_attribute("href", "https://code.visualstudio.com/")
        expect(
            self.page.get_by_role("link", name="Python extension", exact=True)
        ).to_have_attribute(
            "href", "https://marketplace.visualstudio.com/items?itemName=ms-python.python"
        )
        expect(self.page.get_by_text("Another editor is fine, too.", exact=False)).to_be_visible()
        shells = self.page.locator("article ul").filter(
            has=self.page.get_by_role("link", name="PowerShell", exact=True)
        )
        expect(shells.get_by_role("listitem")).to_have_count(2)
        expect(shells.get_by_role("link", name="Bash", exact=True)).to_be_visible()
        expect(
            self.page.get_by_text("You won't need to install both shells.", exact=False)
        ).to_be_visible()
        expect(
            self.page.get_by_text("Shell support is still being aligned.", exact=False)
        ).to_contain_text("hooks still require PowerShell")
        for heading in (
            "Get the workshop code",
            "Run the assistant on your computer",
            "Connect to Azure",
        ):
            expect(self.page.get_by_role("heading", level=4, name=heading)).to_be_visible()
        examples = self.page.locator("article pre > code")
        expect(examples.filter(has_text="python scripts/check_prereqs.py")).to_be_visible()
        minimums = self.page.get_by_role("table").filter(
            has=self.page.get_by_role("columnheader", name="Minimum", exact=True)
        )
        expect(minimums.get_by_role("row").filter(has_text="azure.ai.agents")).to_be_visible()
        expect(minimums.get_by_role("row").filter(has_text="pwsh")).to_be_visible()
        code = self.page.locator("article pre > code").filter(has_text="git --version")
        self.assertEqual(
            code.text_content().strip().splitlines(),
            [
                "git --version",
                "az --version",
                "az bicep version",
                "azd version",
                "azd ext list",
                "python --version",
                "python -m pip --version",
                "uv --version",
                "uv python find 3.14 --show-version",
                "node --version",
                "npm --version",
            ],
        )
        shell_check = self.page.get_by_text("Check only the shell you chose:", exact=False)
        for command in ("pwsh --version", "bash --version"):
            expect(shell_check).to_contain_text(command)
        optional = self.page.locator("article details:not(.lesson-step)")
        expect(optional.locator("summary")).to_have_text("Optional extras")
        optional.locator("summary").focus()
        optional.locator("summary").press("Enter")
        expect(optional).to_have_attribute("open", "")
        expect(optional.get_by_role("listitem")).to_have_count(2)
        expect(optional).to_contain_text("A development container or local Docker")
        expect(optional).to_contain_text("A coding agent")
        optional.locator("summary").press("Enter")
        expect(optional).not_to_have_attribute("open", "")
        next_steps = self.page.locator("#next-steps + p")
        self.assertEqual(
            next_steps.get_by_role("link").all_text_contents(),
            ["Your first agent", "Coding agent setup"],
        )
        expect(next_steps.get_by_role("link", name="Coding agent setup")).to_have_attribute(
            "href", "../02-coding-agent/"
        )
        for anchor in ("check-your-permissions", "check-your-local-tools"):
            section = self.page.locator(f"details.lesson-step:has(#{anchor})")
            section.locator(":scope > summary").click()
            expect(section).not_to_have_attribute("open", "")
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 390):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(card).to_be_visible()
                    expect(code).to_be_visible()
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    self.page.mouse.move(0, 0)
                    self.page.evaluate("window.scrollTo({ top: 0, behavior: 'instant' })")
                    self.page.screenshot(
                        path=self.screenshots / f"prerequisites-{theme}-{width}.png",
                        full_page=True,
                        animations="disabled",
                    )
        next_steps.get_by_role("link", name="Your first agent", exact=True).click()
        expect(self.page).to_have_url(self.base + ROUTES[2])

    def test_prerequisites_disclosures_keyboard_and_fragment_entry(self):
        route = "labs/00-getting-ready/01-prerequisites/"
        self.visit(route)
        steps = self.page.locator("article details.lesson-step")
        expect(steps).to_have_count(3)
        self.assertEqual(
            steps.evaluate_all("steps => steps.map(step => step.open)"), [True, False, False]
        )
        expect(self.page.locator("article details details")).to_have_count(0)
        for description in steps.locator("summary .step-description").all():
            expect(description).to_be_visible()
            self.assertTrue(description.text_content().strip())
        expect(steps.locator("summary .step-description")).to_have_count(3)
        for anchor in ("before-you-begin", "check-your-setup", "next-steps"):
            heading = self.page.locator(f"#{anchor}")
            expect(heading).to_be_visible()
            self.assertTrue(heading.evaluate("el => el.closest('details') === null"))
        code = self.page.locator("article pre > code").filter(has_text="git --version")
        expect(code).to_be_visible()
        transition = self.page.get_by_text("Shell support is still being aligned.", exact=False)
        expect(transition).to_be_visible()
        self.assertTrue(transition.evaluate("el => el.closest('details') === null"))
        optional = self.page.locator("article details:not(.lesson-step)")
        expect(optional).not_to_have_attribute("open", "")
        permissions = steps.filter(has=self.page.locator("#check-your-permissions"))
        tools = steps.filter(has=self.page.locator("#check-your-local-tools"))
        for step in (permissions, tools):
            body = step.locator(".step-body")
            expect(body).not_to_be_visible()
            summary = step.locator(":scope > summary")
            summary.focus()
            summary.press("Enter")
            expect(body).to_be_visible()
            summary.press("Space")
            expect(body).not_to_be_visible()
            summary.click()
            expect(body).to_be_visible()
            summary.click()
            expect(body).not_to_be_visible()
        steps.first.locator(":scope > summary").click()
        expect(steps.first).not_to_have_attribute("open", "")
        for link in self.page.locator(".next-actions ol").get_by_role("link").all():
            target = link.get_attribute("href")
            link.click()
            section = steps.filter(has=self.page.locator(target))
            expect(section).to_have_attribute("open", "")
            expect(section.locator(".step-body")).to_be_visible()
        tools.locator(":scope > summary").click()
        self.page.locator("#toc").get_by_role(
            "link", name="Use VS Code (recommended)", exact=True
        ).click()
        expect(tools).to_have_attribute("open", "")
        expect(self.page.get_by_role("heading", name="Use VS Code (recommended)")).to_be_visible()
        self.visit()
        self.page.goto(self.base + route + "#connect-to-azure", wait_until="networkidle")
        expect(tools).to_have_attribute("open", "")
        expect(permissions).not_to_have_attribute("open", "")
        expect(self.page.locator("#connect-to-azure")).to_be_visible()
        tools.locator(":scope > summary").click()
        self.page.get_by_role("button", name="Search", exact=False).click()
        self.page.get_by_role("searchbox").fill("Use VS Code (recommended)")
        result = self.page.get_by_role("dialog").get_by_role(
            "link", name="Use VS Code (recommended)", exact=True
        )
        expect(result).to_be_visible()
        result.click()
        expect(self.page.get_by_role("dialog")).not_to_be_visible()
        expect(self.page).to_have_url(self.base + route + "#use-vs-code-recommended")
        expect(tools).to_have_attribute("open", "")
        with self.browser.new_context(java_script_enabled=False) as context:
            page = context.new_page()
            page.goto(self.base + route, wait_until="networkidle")
            plain_steps = page.locator("article details.lesson-step")
            self.assertEqual(
                plain_steps.evaluate_all("steps => steps.map(step => step.open)"),
                [True, False, False],
            )
            for step in plain_steps.all()[1:]:
                step.locator(":scope > summary").focus()
                step.locator(":scope > summary").press("Enter")
                expect(step.locator(".step-body")).to_be_visible()
            expect(
                page.locator("article pre > code").filter(has_text="git --version")
            ).to_be_visible()

    def test_lab00_next_actions_card_themes_and_narrow_layout(self):
        self.visit(ROUTES[1])
        card = self.page.locator("article .next-actions")
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 390):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(card.get_by_role("heading", level=2)).to_contain_text("Before you begin")
                    expect(card.get_by_role("listitem")).to_have_count(4)
                    expect(card.get_by_role("listitem").first).to_contain_text(
                        "Check your prerequisites."
                    )
                    expect(self.page.locator("article > blockquote")).to_have_count(0)
                    style = card.evaluate("""el => {
                        const style = getComputedStyle(el);
                        const heading = el.querySelector('h2');
                        const item = el.querySelector('li');
                        return {
                            borders: ['Top', 'Right', 'Bottom', 'Left'].map(
                                side => style[`border${side}Width`]
                            ),
                            radius: style.borderRadius,
                            background: style.backgroundColor,
                            flag: getComputedStyle(heading, '::before').maskImage,
                            marker: getComputedStyle(item, '::marker').color,
                            text: getComputedStyle(item).color,
                            listStyle: getComputedStyle(item).listStyleType,
                            overflow: el.scrollWidth > el.clientWidth,
                            pageOverflow: document.documentElement.scrollWidth > innerWidth,
                        };
                    }""")
                    self.assertEqual(style["borders"], ["1px"] * 4)
                    self.assertEqual(style["radius"], "14px")
                    self.assertNotEqual(style["background"], "rgba(0, 0, 0, 0)")
                    self.assertNotEqual(style["flag"], "none")
                    self.assertNotEqual(style["marker"], style["text"])
                    self.assertEqual(style["listStyle"], "decimal")
                    self.assertFalse(style["overflow"])
                    self.assertFalse(style["pageOverflow"])
                    card.screenshot(
                        path=str(self.screenshots / f"lab00-next-actions-{theme}-{width}.png")
                    )

    def test_navigation_icons_are_reserved_for_top_level_entries(self):
        self.visit("labs/01-hosted-agent/01-create-langgraph-agent/")
        for width in (1440, 320):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 1000})
                if width == 320:
                    self.page.get_by_role("button", name="Menu", exact=True).click()
                    learning = self.page.get_by_role(
                        "dialog", name="Workshop navigation"
                    ).get_by_role("navigation", name="Learning path")
                else:
                    learning = self.page.get_by_role("navigation", name="Learning path").first
                summary = learning.locator("summary").filter(has_text="Your first hosted agent")
                expect(summary).to_be_visible()
                expect(summary.locator(".nav-link > .ui-icon")).to_have_count(1)
                expect(
                    learning.locator('.nav-lesson > summary [data-icon="chevron"]')
                ).to_have_count(0)
                expect(learning.get_by_role("link", name="Home", exact=True)).to_contain_text(
                    "Home"
                )
                expect(
                    learning.get_by_role("link", name="Home", exact=True).locator(".ui-icon")
                ).to_have_count(1)
                expect(learning.locator(".nav-lesson a .ui-icon")).to_have_count(0)
                expect(
                    learning.get_by_role(
                        "link", name="Your first hosted agent overview", exact=True
                    )
                ).to_be_visible()
                expect(learning.locator('a[aria-current="page"]')).to_have_text(
                    "Create a LangGraph agent"
                )

    def test_track_menus_show_their_expand_state(self):
        self.page.emulate_media(reduced_motion="reduce")
        for width in (1440, 320):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 1000})
                self.visit("labs/01-hosted-agent/01-create-langgraph-agent/")
                learning = self.page.get_by_role("navigation", name="Learning path").first
                if width == 320:
                    self.page.get_by_role("button", name="Menu", exact=True).click()
                    learning = self.page.get_by_role(
                        "dialog", name="Workshop navigation"
                    ).get_by_role("navigation", name="Learning path")
                for section in ("Getting ready", "Custom-code agent labs", "Configured agent labs"):
                    track = learning.locator(f'details[data-nav-section="{section}"]')
                    summary = track.locator(":scope > summary")
                    chevron = summary.locator('[data-icon="chevron"]')
                    overview = track.get_by_role("link", name=f"{section} overview", exact=True)
                    if track.get_attribute("open") is not None:
                        summary.click()
                    expect(chevron).to_be_visible()
                    label = summary.locator(":scope > span")
                    for font in ("", "Verdana, sans-serif"):
                        label.evaluate("(el, font) => { el.style.fontFamily = font; }", font)
                        self.assertTrue(
                            label.evaluate("el => el.scrollWidth <= el.clientWidth"),
                            f"{section} header must fit on one line ({font or 'default'})",
                        )
                    label.evaluate("el => { el.style.fontFamily = ''; }")
                    expect(chevron).not_to_have_css("transform", "none")
                    expect(overview).not_to_be_visible()
                    summary.press("Enter")
                    expect(chevron).to_have_css("transform", "none")
                    expect(overview).to_be_visible()

    def test_mobile_navigation_and_search_reach_nested_learning(self):
        self.visit()
        self.page.get_by_role("button", name="Switch to dark theme").click()
        self.page.set_viewport_size({"width": 320, "height": 844})
        self.page.get_by_role("button", name="Menu", exact=True).click()
        dialog = self.page.get_by_role("dialog", name="Workshop navigation")
        learning = dialog.get_by_role("navigation", name="Learning path")
        expect(learning.get_by_text("Optional extensions", exact=True)).to_have_count(0)
        hosted = learning.locator('[data-nav-section="Custom-code agent labs"]')
        hosted.locator("summary").filter(has_text="Security and governance").click()
        hosted.get_by_role("link", name="Security in this workshop", exact=True).click()
        expect(dialog).not_to_be_visible()
        self.assertEqual(
            self.page.url,
            self.base + "labs/05-security-and-governance/01-security-in-this-workshop/",
        )
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Security in this workshop")
        expect(self.page.locator(".page-eyebrow")).to_contain_text("Core subtopic")
        expect(self.page.locator(".page-eyebrow")).not_to_contain_text("Outline")
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.reload(wait_until="networkidle")
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.get_by_role("button", name="Search", exact=False).click()
        expect(self.page.get_by_label("Search all labs and subtopics")).to_be_visible()
        self.page.get_by_role("searchbox").fill("toolbox")
        self.page.get_by_role("dialog").get_by_role(
            "link", name="Toolbox", exact=True
        ).first.click()
        self.assertEqual(
            self.page.url,
            self.base + "labs/03-tools-toolbox/04-toolbox/",
        )
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Lab 03.4 - Toolbox")
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)
        self.page.set_viewport_size({"width": 1440, "height": 1000})
        learning = self.page.get_by_role("navigation", name="Learning path").first
        expect(learning.locator('a[aria-current="page"]')).to_contain_text("Toolbox")
        self.page.locator("#toc").get_by_role("link", name="What a Toolbox gives you").click()
        self.assertTrue(self.page.url.endswith("#what-a-toolbox-gives-you"))
        self.page.get_by_role("button", name="Switch to light theme").click()
        self.page.reload(wait_until="networkidle")
        expect(self.page.get_by_role("button", name="Switch to dark theme")).to_be_visible()

    def test_complete_learning_path_pagers_and_nested_overviews(self):
        self.visit(LESSON_ROUTES[0])
        for index, route in enumerate(LESSON_ROUTES):
            with self.subTest(route=route):
                expect(self.page).to_have_url(self.base + route)
                heading = (ROOT / source_path(route) / "README.md").read_text().splitlines()[0][2:]
                expect(self.page.get_by_role("heading", level=1)).to_have_text(heading)
                learning = self.page.get_by_role("navigation", name="Learning path").first
                current = learning.locator('a[aria-current="page"]')
                expect(current).to_be_visible()
                self.assertEqual(current.evaluate("link => link.href"), self.base + route)
                expect(current.locator("small")).not_to_be_attached()
                expect(learning.get_by_text("THE WORKSHOP", exact=True)).not_to_be_attached()
                if route == "labs/01-hosted-agent/01-create-langgraph-agent/":
                    overview = learning.get_by_role(
                        "link", name="Your first hosted agent overview", exact=True
                    )
                    expect(overview).to_be_visible()
                    expect(overview).to_have_attribute("href", "../")
                pager = self.page.get_by_role("navigation", name="Previous and next lessons")
                previous = pager.get_by_role("link", name="Previous")
                self.assertEqual(
                    previous.evaluate("link => link.href"),
                    self.base + LESSON_ROUTES[index - 1] if index else self.base,
                )
                if index + 1 == len(LESSON_ROUTES):
                    expect(pager.get_by_role("link", name="Next")).to_have_count(0)
                else:
                    next_lesson = pager.get_by_role("link", name="Next")
                    next_lesson.click()

    def test_standalone_and_cleanup_lesson_structure(self):
        for route in ("labs/06-user-interface/", "labs/07-latency/", "labs/08-clean-up/"):
            with self.subTest(route=route):
                self.visit(route)
                article = self.page.locator("article")
                headings = article.locator("h2").evaluate_all(
                    "headings => headings.map(heading => heading.id)"
                )
                before = headings.index("before-you-start")
                first_step = next(
                    i for i, heading in enumerate(headings) if heading.startswith("1-")
                )
                learned = headings.index("what-you-learned")
                self.assertLess(before, first_step)
                self.assertLess(first_step, learned)
                optional = article.locator("details").filter(
                    has_text="Optional: Do this lab with a coding agent"
                )
                expect(optional).to_have_count(1)
                self.assertIsNone(optional.get_attribute("open"))
                self.assertTrue(
                    optional.evaluate(
                        """element => !!(element.compareDocumentPosition(
                            document.querySelector('article h2#what-you-learned')
                        ) & Node.DOCUMENT_POSITION_PRECEDING)"""
                    )
                )

    def test_coding_agent_setup_flow_and_optional_panels(self):
        route = "labs/00-getting-ready/02-coding-agent/"
        self.visit(route)
        article = self.page.locator("article")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Coding agent setup")
        expect(article).not_to_contain_text(re.compile(r"\bLab\s+\d", re.IGNORECASE))
        self.assertEqual(
            article.locator("h2").evaluate_all("headings => headings.map(heading => heading.id)"),
            [
                "before-you-begin",
                "prepare-your-workspace",
                "choose-your-client",
                "check-your-capabilities",
                "next-steps",
            ],
        )
        for heading in ("Troubleshooting", "Validate your understanding", "Cleanup"):
            expect(self.page.get_by_role("heading", name=heading, exact=True)).not_to_be_attached()
        actions = article.locator(".next-actions ol")
        expect(actions.get_by_role("listitem")).to_have_count(3)
        self.assertEqual(
            actions.get_by_role("link").all_text_contents(),
            ["Prerequisites", "setup path for your client", "four capability checks"],
        )
        workspace = article.locator("details.lesson-step")
        expect(workspace).to_have_count(1)
        expect(workspace).to_have_attribute("open", "")
        expect(workspace.locator(".step-description")).to_be_visible()
        expect(workspace).to_contain_text("22 or later")
        expect(workspace).to_contain_text("don't need to install both shells")
        expect(article.locator("details details")).to_have_count(0)
        for client in (
            "GitHub Copilot in VS Code",
            "GitHub Copilot CLI",
            "Claude Code",
            "Codex CLI",
        ):
            summary = article.locator("summary").filter(
                has_text=re.compile(rf"^{re.escape(client)}$")
            )
            expect(summary).to_be_visible()
            expect(summary.locator("..")).not_to_have_attribute("open", "")
        safety = article.locator(".admonition.caution")
        expect(safety).to_be_visible()
        expect(safety).to_contain_text("Setup checks do not authorize resource creation")
        self.assertTrue(safety.evaluate("el => el.closest('details') === null"))
        checks = article.locator("details[id]")
        expect(checks).to_have_count(4)
        self.assertEqual(
            checks.evaluate_all("checks => checks.map(check => check.open)"),
            [True, False, False, False],
        )
        for check, evidence in zip(
            checks.all(),
            (
                "without printing values",
                "Reading a workshop skill explicitly is a fallback, not proof",
                "A link supplied from memory alone does not pass",
                "An empty list is different from an authentication error",
            ),
            strict=True,
        ):
            initially_open = check.get_attribute("open") is not None
            summary = check.locator(":scope > summary")
            if not initially_open:
                summary.focus()
                summary.press("Enter")
            expect(check.locator("blockquote")).to_be_visible()
            expect(check).to_contain_text(evidence)
            if not initially_open:
                summary.press("Space")
                expect(check.locator("blockquote")).not_to_be_visible()
        ready = self.page.get_by_text("You're ready when", exact=False)
        expect(ready).to_be_visible()
        self.assertTrue(ready.evaluate("el => el.closest('details') === null"))
        next_steps = self.page.locator("#next-steps")
        self.assertTrue(next_steps.evaluate("el => el.closest('details') === null"))
        next_links = self.page.locator("#next-steps ~ p").get_by_role("link")
        expect(next_links).to_have_count(2)
        expect(next_links.nth(0)).to_have_text("Setting up Foundry")
        expect(next_links.nth(0)).to_have_attribute("href", "../03-setting-up-foundry/")
        expect(next_links.nth(1)).to_have_attribute("href", "../../01-hosted-agent/")
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 390):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(safety).to_be_visible()
                    expect(ready).to_be_visible()
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    self.page.mouse.move(0, 0)
                    self.page.evaluate("window.scrollTo({ top: 0, behavior: 'instant' })")
                    self.page.screenshot(
                        path=self.screenshots / f"coding-agent-{theme}-{width}.png",
                        full_page=True,
                        animations="disabled",
                    )
        next_links.nth(0).click()
        expect(self.page).to_have_url(self.base + "labs/00-getting-ready/03-setting-up-foundry/")
        self.page.get_by_role("link", name="Your first agent", exact=True).click()
        expect(self.page).to_have_url(self.base + ROUTES[2])

    def test_coding_agent_capability_fragments_and_fallback(self):
        route = "labs/00-getting-ready/02-coding-agent/"
        self.visit(route)
        self.page.locator("article summary").filter(has_text=re.compile("^Codex CLI$")).click()
        self.page.get_by_role("link", name="explicit-read fallback", exact=True).click()
        skills = self.page.locator('article details[id="2-find-the-skills"]')
        expect(skills).to_have_attribute("open", "")
        expect(skills.locator("blockquote")).to_be_visible()
        skills.locator("summary").click()
        expect(skills.locator("blockquote")).not_to_be_visible()
        self.visit()
        self.page.goto(self.base + route + "#4-use-azure-tools-read-only", wait_until="networkidle")
        azure = self.page.locator('article details[id="4-use-azure-tools-read-only"]')
        expect(azure).to_have_attribute("open", "")
        expect(azure.locator("blockquote")).to_be_visible()
        expect(azure).to_contain_text("Do not print account emails, IDs, credentials")
        expect(azure).to_contain_text("Do not change the selected subscription")

    def test_coding_agent_setup_and_hosted_agent_sources_remain_reachable(self):
        repository = "https://github.com/microsoft-foundry/foundry-agent-service-workshop"
        self.visit("labs/00-getting-ready/02-coding-agent/")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Coding agent setup")
        for client, path in (
            ("GitHub Copilot in VS Code", ".vscode/mcp.json"),
            ("GitHub Copilot CLI", ".github/copilot/settings.json"),
            ("Claude Code", ".claude/settings.json"),
            ("Codex CLI", ".codex/config.toml"),
        ):
            self.page.locator("article summary").filter(
                has_text=re.compile(rf"^{re.escape(client)}$")
            ).click()
            expect(
                self.page.locator(f'article a[href="{repository}/blob/main/{path}"]').first
            ).to_be_visible()
        for lesson, names in (
            ("01-create-langgraph-agent", ("main.py", "store_tools.py")),
            ("02-deploy-to-foundry-agents", ("main.py", "store_tools.py", "requirements.txt")),
        ):
            route = f"labs/01-hosted-agent/{lesson}/"
            self.visit(route)
            for name in names:
                link = self.page.locator("article").get_by_role("link", name=name, exact=True)
                with urlopen(urljoin(self.page.url, link.get_attribute("href"))) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(
                        response.read(),
                        (ROOT / source_path(route) / "shopping-assistant" / name).read_bytes(),
                    )

    def test_observability_and_evaluation_links_and_supporting_assets_stay_local(self):
        self.visit("labs/02-observability-and-evals/")
        for label, route in (
            ("02.1 - Observability", "labs/02-observability-and-evals/01-observability/"),
            ("Next: Evaluations", "labs/02-observability-and-evals/02-evals/"),
        ):
            self.page.locator("article").get_by_role("link", name=label, exact=True).click()
            expect(self.page).to_have_url(self.base + route)
            if route.endswith("01-observability/"):
                for otel_label in ("OpenTelemetry", "OpenTelemetry overview"):
                    expect(
                        self.page.locator("article").get_by_role(
                            "link", name=otel_label, exact=True
                        )
                    ).to_have_attribute(
                        "href", "https://opentelemetry.io/docs/what-is-opentelemetry/"
                    )
            images = self.page.locator("article img")
            self.assertGreater(images.count(), 0)
            for image in images.all():
                self.assertTrue(image.evaluate("image => image.complete && image.naturalWidth > 0"))
        dataset = self.page.locator("article").get_by_role("link", name="refund-queries.jsonl")
        with urlopen(urljoin(self.page.url, dataset.get_attribute("href"))) as response:
            self.assertEqual(
                response.read(),
                (ROOT / source_path(route) / "data/refund-queries.jsonl").read_bytes(),
            )

    def test_toolbox_overview_diagram_is_readable_on_small_screens(self):
        self.visit("labs/03-tools-toolbox/")
        diagram = self.page.get_by_role("img", name="How the pieces connect")
        for width in (1440, 1000, 768, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 1000})
                expect(diagram.get_by_text("Toolbox", exact=True)).to_be_visible()
                expect(diagram.get_by_text("Web search", exact=True)).to_be_attached()
                canvas = self.page.get_by_role(
                    "region",
                    name="How the pieces connect diagram; scroll horizontally on small screens",
                )
                if width == 390:
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    self.assertTrue(canvas.evaluate("el => el.scrollWidth > el.clientWidth"))

    def test_core_diagrams_match_their_github_images(self):
        svg_ns = "{http://www.w3.org/2000/svg}"
        expected = {
            route + "README.md"
            for route in LESSON_ROUTES
            if not route.startswith(("labs/00-getting-ready/0", "labs/08-clean-up/"))
        }
        self.assertEqual(set(LESSON_DIAGRAMS), expected)
        for source, (_, image_name) in LESSON_DIAGRAMS.items():
            with self.subTest(source=source):
                readme = ROOT / source_path(source)
                markdown = readme.read_text(encoding="utf-8")
                image_path = next(
                    path
                    for path in re.findall(r"!\[[^\]]*\]\(([^)]+\.svg)\)", markdown)
                    if Path(path).name == image_name
                )
                source_svg = ET.parse(readme.parent / image_path).getroot()
                source_labels = [
                    "".join(node.itertext()) for node in source_svg.iter(f"{svg_ns}text")
                ]
                self.visit(Path(source).parent.as_posix() + "/")
                diagram = self.page.locator('article figure.architecture svg[role="img"]')
                expect(diagram).to_have_count(1)
                self.assertEqual(diagram.locator("text").all_text_contents(), source_labels)
                expect(diagram.locator("title")).to_have_text(
                    source_svg.find(f"{svg_ns}title").text
                )
                expect(diagram.locator("desc")).to_have_text(source_svg.find(f"{svg_ns}desc").text)
                groups = [
                    group
                    for group in source_svg.iter(f"{svg_ns}g")
                    if {"diagram-connectors", "connector"} & set(group.get("class", "").split())
                ]
                self.assertTrue(groups)
                source_paths = [
                    [
                        path.get("d"),
                        path.get("marker-start"),
                        path.get("marker-end"),
                        path.get("stroke-dasharray"),
                    ]
                    for group in groups
                    for path in group.findall(f"{svg_ns}path")
                ]
                source_paths += [
                    [
                        path.get("d"),
                        path.get("marker-start"),
                        path.get("marker-end"),
                        path.get("stroke-dasharray"),
                    ]
                    for path in source_svg.iter(f"{svg_ns}path")
                    if "bus" in path.get("class", "").split()
                ]
                self.assertEqual(
                    diagram.locator(
                        ".diagram-connectors > path, .connector > path, path.bus"
                    ).evaluate_all(
                        """paths => paths.map(path => [
                          path.getAttribute('d'), path.getAttribute('marker-start'),
                          path.getAttribute('marker-end'), path.getAttribute('stroke-dasharray')
                        ])"""
                    ),
                    source_paths,
                )
                self.assertEqual(
                    diagram.locator("g.diagram-connectors, g.connector").evaluate_all(
                        "groups => groups.map(group => group.getAttribute('marker-end'))"
                    ),
                    [group.get("marker-end") for group in groups],
                )

    def test_lab02_trace_connects_to_evaluation(self):
        self.visit("labs/02-observability-and-evals/")
        diagram = self.page.get_by_role("img", name="Tracing and evaluation overview")
        self.assertTrue(
            diagram.evaluate(
                """svg => {
                  const card = name => [...svg.querySelectorAll('.diagram-card')]
                    .find(node => [...node.querySelectorAll('text')]
                      .some(text => text.textContent.trim() === name))
                    .querySelector('rect').getBBox();
                  const trace = card('Trace');
                  const evaluation = card('Foundry evaluation');
                  const inside = (point, box) =>
                    point.x >= box.x && point.x <= box.x + box.width &&
                    point.y >= box.y && point.y <= box.y + box.height;
                  return [...svg.querySelectorAll('.diagram-connectors > path')].some(path =>
                    inside(path.getPointAtLength(0), trace) &&
                    inside(path.getPointAtLength(path.getTotalLength()), evaluation) &&
                    getComputedStyle(path).markerEnd !== 'none'
                  );
                }"""
            )
        )

    def test_new_diagrams_fit_their_cards_and_adapt_to_dark_mode(self):
        for route in (
            "labs/02-observability-and-evals/",
            "labs/05-security-and-governance/",
            "labs/06-user-interface/",
            "labs/07-latency/",
        ):
            with self.subTest(route=route):
                self.visit(route)
                diagram = self.page.locator('article figure.architecture svg[role="img"]')
                self.assertEqual(
                    diagram.locator(".diagram-card").evaluate_all(
                        """cards => cards.flatMap(card => {
                          const box = card.querySelector('rect').getBBox();
                          return [...card.querySelectorAll('text')].filter(text => {
                            const b = text.getBBox();
                            return b.x < box.x || b.x + b.width > box.x + box.width
                              || b.y < box.y || b.y + b.height > box.y + box.height;
                          }).map(text => text.textContent);
                        })"""
                    ),
                    [],
                )
                card = diagram.locator(".diagram-card > rect").first
                light = card.evaluate("node => getComputedStyle(node).fill")
                self.page.get_by_role("button", name="Switch to dark theme").click()
                self.assertNotEqual(card.evaluate("node => getComputedStyle(node).fill"), light)
                self.page.get_by_role("button", name="Switch to light theme").click()

    def test_lab03_playground_checkpoint_and_samples_exclusion(self):
        self.visit("labs/03-tools-toolbox/")
        self.page.locator("article").get_by_role(
            "link", name="Lab 03.1 - Foundry IQ", exact=True
        ).first.click()
        expect(self.page).to_have_url(self.base + "labs/03-tools-toolbox/01-foundry-iq/")
        expect(self.page.get_by_role("heading", name="What you learned")).to_be_visible()
        self.page.get_by_role("link", name="Next: MCP", exact=True).click()
        expect(self.page).to_have_url(self.base + "labs/03-tools-toolbox/02-mcp/")
        expect(self.page.get_by_role("heading", name="2. Explore the tools")).to_be_visible()
        diagram = self.page.get_by_role(
            "img", name="Shopping assistant with an inventory MCP server"
        )
        expect(diagram).to_be_visible()
        expect(self.page.locator("article")).to_contain_text("execute_tool get_stock")
        expect(self.page.locator("article")).to_contain_text("knowledge_base_retrieve")
        self.page.get_by_role("link", name="Next: Web API", exact=True).click()
        expect(self.page).to_have_url(self.base + "labs/03-tools-toolbox/03-web-api/")
        expect(self.page.get_by_role("heading", name="3. Review the local tools")).to_be_visible()
        diagram = self.page.get_by_role("img", name="Shopping assistant with local web API tools")
        expect(diagram).to_be_visible()
        expect(self.page.locator("article")).to_contain_text("execute_tool search_outdoor_products")
        expect(self.page.locator("article")).to_contain_text("${INVENTORY_API_KEY}")
        expect(self.page.locator("article")).to_contain_text("separate catalogs")
        expect(self.page.locator("article")).to_contain_text("explore.py /products/NOT-A-SKU")
        self.page.get_by_role("link", name="Next lab", exact=True).click()
        expect(self.page).to_have_url(self.base + "labs/03-tools-toolbox/04-toolbox/")
        expect(
            self.page.get_by_role("heading", name="7. Add web search in a new Toolbox version")
        ).to_be_visible()
        diagram = self.page.get_by_role(
            "img", name="Shopping assistant connected to the platform Toolbox"
        )
        expect(diagram).to_be_visible()
        expect(self.page.locator("article")).to_contain_text("execute_tool web_search")
        for title, route in (
            ("Lab 03.3 - Web API", "03-web-api/"),
            ("Lab 03.4 - Toolbox", "04-toolbox/"),
        ):
            self.visit("labs/03-tools-toolbox/")
            self.page.locator("article").get_by_role("link", name=title, exact=True).first.click()
            expect(self.page).to_have_url(self.base + "labs/03-tools-toolbox/" + route)
        output = HERE / ".build/foundry-agent-service-workshop"
        forbidden = (
            "setup-foundry/inventory-mcp/",
            "setup-foundry/inventory-api/",
            "shopping-assistant-grounded/",
        )
        for path in output.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(output).as_posix()
            prompt_assets = {
                "references/setup-foundry/inventory-api/openapi.json",
                "references/setup-foundry/inventory-mcp/inventory_mcp/server.py",
            }
            if relative not in prompt_assets:
                for sample in forbidden:
                    self.assertNotIn(sample, relative)
            if path.suffix in {".html", ".md", ".json"}:
                content = path.read_text(encoding="utf-8")
                if relative == "search/search_index.json":
                    docs = json.loads(content)["docs"]
                    content = json.dumps(
                        [doc for doc in docs if not doc["location"].startswith("prompt-agents/")]
                    )
                elif relative.startswith("prompt-agents/"):
                    continue
                for sample in forbidden:
                    self.assertFalse(sample in content, f"{relative} links to {sample}")

    def test_search_prioritizes_lessons_and_keeps_other_matches_reachable(self):
        self.visit("labs/02-observability-and-evals/")
        for query, title, route in (
            ("memory", "Memory", "labs/04-memory/"),
            ("toolbox", "Toolbox", "labs/03-tools-toolbox/04-toolbox/"),
            (
                "evaluations",
                "Evaluations",
                "labs/02-observability-and-evals/02-evals/",
            ),
        ):
            self.page.get_by_role("button", name="Search", exact=False).click()
            dialog = self.page.get_by_role("dialog")
            dialog.get_by_role("searchbox").fill(query)
            result = dialog.get_by_role("link").first
            expect(result).to_have_text(title)
            result.click()
            expect(self.page).to_have_url(self.base + route)
        self.page.get_by_role("button", name="Search", exact=False).click()
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_role("searchbox").fill("Map your learning journey")
        dialog.get_by_role("link", name="Map your learning journey", exact=True).click()
        expect(self.page).to_have_url(
            self.base + "labs/00-getting-ready/#map-your-learning-journey"
        )
        expect(self.page.get_by_role("heading", name="Map your learning journey")).to_be_visible()

    def test_every_lab_section_expands_to_its_canonical_overview(self):
        self.visit("labs/02-observability-and-evals/")
        expect(
            self.page.locator(".learning-path .nav-link > span").filter(
                has_text=re.compile(r"^\d+(?:\.\d+)*\s*-\s*")
            )
        ).to_have_count(0)
        labs = [
            ("Getting ready", "labs/00-getting-ready/"),
            ("Your first hosted agent", "labs/01-hosted-agent/"),
            ("Observability and evaluation", "labs/02-observability-and-evals/"),
            ("Tools and integrations", "labs/03-tools-toolbox/"),
            ("Memory", "labs/04-memory/"),
            ("Security and governance", "labs/05-security-and-governance/"),
            ("Web chat experience", "labs/06-user-interface/"),
        ]
        for title, route in labs:
            learning = self.page.get_by_role("navigation", name="Learning path").first
            if route != "labs/00-getting-ready/":
                learning = learning.locator('[data-nav-section="Custom-code agent labs"]')
            summary = learning.locator("summary").filter(has_text=title)
            expect(summary).to_be_visible()
            expect(summary.locator("small")).not_to_be_attached()
            overview = learning.get_by_role("link", name=title + " overview", exact=True)
            if not overview.is_visible():
                summary.click()
            expect(overview).to_be_visible()
            overview.click()
            expect(self.page).to_have_url(self.base + route)

    def test_navigation_search_outline_and_pagers(self):
        self.visit(HOSTED)
        self.page.get_by_role("link", name="Start the workshop").click()
        heading = (ROOT / source_path(ROUTES[1]) / "README.md").read_text().splitlines()[0][2:]
        expect(self.page.get_by_role("heading", level=1)).to_have_text(heading)
        current = self.page.get_by_role("navigation", name="Learning path").first
        expect(current.locator('a[aria-current="page"]')).to_have_attribute(
            "aria-label", "Getting ready overview"
        )
        current.get_by_text("Custom-code agent labs", exact=True).click()
        expect(current.get_by_role("link", name="Your first hosted agent")).not_to_be_visible()
        current.get_by_text("Custom-code agent labs", exact=True).click()
        outline = self.page.locator("#toc")
        self.page.locator("#meet-your-shopping-assistant").evaluate(
            "(heading) => heading.scrollIntoView({block: 'start'})"
        )
        expect(outline.get_by_role("link", name="Meet your shopping assistant")).to_have_attribute(
            "data-active", "true"
        )
        next_steps = outline.get_by_role("link", name="Next steps", exact=True)
        next_steps.click()
        expect(next_steps).to_have_attribute("data-active", "true")
        self.assertTrue(self.page.url.endswith("#next-steps"))
        pager = self.page.get_by_role("navigation", name="Previous and next lessons")
        pager.get_by_role("link", name="Next").click()
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Prerequisites")
        self.visit(ROUTES[2])
        expect(
            self.page.get_by_role("navigation", name="Previous and next lessons").get_by_role(
                "link", name="Next"
            )
        ).to_have_attribute("href", re.compile("01-create-langgraph-agent"))
        self.page.get_by_role("button", name="Search", exact=False).click()
        self.page.get_by_role("searchbox").fill("Map your learning journey")
        result = self.page.get_by_role("dialog").get_by_role(
            "link", name="Map your learning journey"
        )
        expect(result).to_be_visible()
        result.click()
        expect(self.page.get_by_role("heading", level=1)).to_have_text(heading)
        self.assertTrue(self.page.url.endswith("#map-your-learning-journey"))
        expect(self.page.locator("article details.lesson-step > .step-body")).to_be_visible()
        self.page.get_by_role("button", name="Search", exact=False).click()
        self.page.get_by_role("searchbox").fill("Map your learning journey")
        self.page.get_by_role("dialog").get_by_role(
            "link", name="Map your learning journey"
        ).click()
        expect(self.page.get_by_role("dialog")).not_to_be_visible()
        self.assertTrue(self.page.url.endswith("#map-your-learning-journey"))
        self.page.keyboard.press("Control+k")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        self.page.keyboard.press("Escape")
        expect(self.page.get_by_role("dialog")).not_to_be_visible()

    def test_system_and_persistent_explicit_themes_with_diagrams(self):
        self.page.emulate_media(color_scheme="dark")
        self.page.goto(self.base + ROUTES[1], wait_until="networkidle")
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        logo = self.page.locator("header svg").filter(
            has=self.page.locator('use[href$="foundry.svg#foundry-mark"]')
        )
        expect(logo).to_be_visible()
        dark_logo = logo.evaluate("el => getComputedStyle(el).color")
        agent_node = self.page.locator(".diagram-card.diagram-agent > rect").first
        expect(agent_node).to_be_visible()
        dark_diagram = agent_node.evaluate("el => getComputedStyle(el).fill")
        dark_background = self.page.locator("body").evaluate(
            "el => getComputedStyle(el).backgroundColor"
        )
        self.page.emulate_media(color_scheme="light")
        expect(self.page.get_by_role("button", name="Switch to dark theme")).to_be_visible()
        expect(logo).to_be_visible()
        self.assertNotEqual(dark_logo, logo.evaluate("el => getComputedStyle(el).color"))
        self.assertNotEqual(dark_diagram, agent_node.evaluate("el => getComputedStyle(el).fill"))
        self.assertNotEqual(
            dark_background,
            self.page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor"),
        )
        self.page.get_by_role("button", name="Switch to dark theme").click()
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.get_by_role("navigation", name="Previous and next lessons").get_by_role(
            "link", name="Next"
        ).click()
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.reload(wait_until="networkidle")
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.goto(self.base + ROUTES[2], wait_until="networkidle")
        expect(self.page.get_by_role("img", name="Hosted agent request flow")).to_be_visible()
        self.page.goto(
            self.base + "labs/01-hosted-agent/01-create-langgraph-agent/",
            wait_until="networkidle",
        )
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        code = self.page.locator("article pre > code").filter(has_text="def build_agent(")
        dark_code = code.locator("span").first.evaluate("el => getComputedStyle(el).color")
        self.page.get_by_role("button", name="Switch to light theme").click()
        expect(code.locator("span").first).not_to_have_css("color", dark_code)
        self.page.get_by_role("button", name="Switch to dark theme").click()
        self.page.goto(self.base)
        expect(self.page.get_by_role("button", name="Switch to light theme")).to_be_visible()
        self.page.get_by_role("button", name="Switch to light theme").click()
        self.page.emulate_media(color_scheme="dark")
        self.page.reload()
        expect(self.page.get_by_role("button", name="Switch to dark theme")).to_be_visible()

    def test_uniform_callouts_semantic_colors_and_no_top_banner(self):
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            self.page.goto(self.base + ROUTES[1], wait_until="networkidle")
            expect(self.page.get_by_text("In development", exact=True)).not_to_be_attached()
            backgrounds = []
            for label, route in (
                ("Tip", "labs/00-getting-ready/03-setting-up-foundry/"),
                ("Important", "labs/00-getting-ready/02-coding-agent/"),
                ("Note", ROUTES[2]),
            ):
                self.page.goto(self.base + route, wait_until="networkidle")
                callout = self.page.get_by_text(label, exact=True).locator("..")
                expect(callout).to_be_visible()
                style = callout.evaluate("""el => {
                    const style = getComputedStyle(el);
                    return {
                        borders: ['Top', 'Right', 'Bottom', 'Left'].map(
                            side => style[`border${side}Width`]
                        ),
                        background: style.backgroundColor,
                    };
                }""")
                self.assertEqual(style["borders"], ["1px"] * 4)
                backgrounds.append(style["background"])
            self.assertEqual(len(set(backgrounds)), 3, "Callout types need distinct subtle tints")

    def test_lab01_vector_conversation_themes_scrolling_and_without_javascript(self):
        self.visit(ROUTES[2])
        diagram = self.page.get_by_role("img", name="Hosted agent request flow")
        expect(self.page.locator("pre.mermaid")).to_have_count(0)
        expect(self.page.locator('img[src$="/hosted-agent-flow.svg"]')).to_have_count(0)
        runtime = diagram.locator('[aria-label="Hosted agent runtime"]')
        for label in (
            "Responses endpoint",
            "3. LangGraph graph",
            "Tools",
            "Checkpointer",
            "FoundryCheckpointSaver",
        ):
            expect(runtime.get_by_text(label, exact=True)).to_be_visible()
        expect(runtime.get_by_text("Chat model", exact=True)).to_have_count(0)
        expect(runtime.get_by_text("State Store", exact=True)).to_have_count(0)
        expect(diagram.get_by_text("TWO IDENTITIES", exact=True)).to_have_count(0)
        for label in (
            "1. Sign in",
            "2. Invoke",
            "4. Reply",
            "Chat model",
            "lookup_order · create_return",
            "State Store",
            "Durable checkpoints",
        ):
            expect(diagram.get_by_text(label, exact=True)).to_be_visible()
        boundary = runtime.locator(":scope > rect")
        light_fill = boundary.evaluate("el => getComputedStyle(el).fill")
        self.page.get_by_role("button", name="Switch to dark theme").click()
        self.assertNotEqual(light_fill, boundary.evaluate("el => getComputedStyle(el).fill"))
        self.page.emulate_media(reduced_motion="reduce")
        expect(diagram).to_be_visible()
        self.assertEqual(diagram.evaluate("svg => svg.getAnimations({subtree:true}).length"), 0)
        self.page.set_viewport_size({"width": 390, "height": 844})
        canvas = self.page.get_by_role("region", name="Hosted agent request flow diagram")
        self.assertTrue(canvas.evaluate("el => el.scrollWidth > el.clientWidth"))
        canvas.focus()
        canvas.press("ArrowRight")
        self.page.wait_for_function("document.activeElement.scrollLeft > 0")
        with self.browser.new_context(java_script_enabled=False) as context:
            page = context.new_page()
            page.goto(self.base + ROUTES[2], wait_until="networkidle")
            static = page.get_by_role("img", name="Hosted agent request flow")
            expect(static).to_be_visible()
            expect(static.get_by_text("3. LangGraph graph", exact=True)).to_be_visible()
            expect(static.get_by_text("4. Reply", exact=True)).to_be_visible()

    def test_lab011_local_agent_diagram_matches_local_auth_flow(self):
        self.visit("labs/01-hosted-agent/01-create-langgraph-agent/")
        diagram = self.page.get_by_role("img", name="Local LangGraph request flow")
        expect(self.page.locator('img[src$="/local-agent-flow.svg"]')).to_have_count(0)
        expect(self.page.locator("pre.mermaid")).to_have_count(0)
        local_app = diagram.locator('[aria-label="Local application on your computer"]')
        for label in ("2. LangGraph graph", "Local Python tools", "MemorySaver"):
            expect(local_app.get_by_text(label, exact=True)).to_be_visible()
        for label in (
            "1. Terminal",
            "Foundry model",
            "No caller token",
            "Microsoft Entra token",
            "Hardcoded sample orders",
        ):
            expect(diagram.get_by_text(label, exact=True)).to_be_visible()

    def test_lab012_reuses_hosted_agent_overview_diagram(self):
        self.visit("labs/01-hosted-agent/02-deploy-to-foundry-agents/")
        diagram = self.page.get_by_role("img", name="Hosted agent request flow")
        expect(self.page.locator('img[src$="/hosted-agent-flow.svg"]')).to_have_count(0)
        expect(self.page.locator("pre.mermaid")).to_have_count(0)
        expect(diagram.get_by_text("FoundryCheckpointSaver", exact=True)).to_be_visible()
        expect(diagram.get_by_text("State Store", exact=True)).to_be_visible()

    def test_foundry_favicon_has_system_theme_contrast(self):
        self.visit()
        favicon = self.page.locator('link[rel="icon"]')
        expect(favicon).to_have_attribute("href", re.compile(r"assets/foundry\.svg$"))
        response = self.page.goto(urljoin(self.page.url, favicon.get_attribute("href")))
        self.assertEqual(response.status, 200)
        self.assertIn("image/svg+xml", response.headers["content-type"])
        mark = self.page.locator("#foundry-mark")
        self.page.emulate_media(color_scheme="light")
        light_fill = mark.evaluate("el => getComputedStyle(el).fill")
        self.page.emulate_media(color_scheme="dark")
        self.assertNotEqual(light_fill, mark.evaluate("el => getComputedStyle(el).fill"))

    def test_home_lets_learners_pick_an_agent_type(self):
        self.visit()
        expect(self.page.locator(".hero-illustration")).to_have_count(0)
        cards = self.page.locator("#choose-agent-type .agent-type-grid > li")
        self.assertEqual(
            cards.locator("h3").all_inner_texts(),
            ["Configured agents", "Custom-code agents", "Voice experiences"],
        )
        self.assertEqual(
            cards.locator(".content-badge").all_inner_texts(),
            ["Available", "Available", "Coming soon"],
        )
        links = cards.locator("a")
        self.assertEqual(
            links.evaluate_all("links => links.map(link => new URL(link.href).pathname)"),
            [PREFIX + track for track in TRACK_ROUTES],
        )
        links.nth(1).click()
        expect(self.page).to_have_url(self.base + HOSTED)
        expect(self.page.locator("#core-journey")).to_be_visible()
        for track in (HOSTED, "prompt-agents/"):
            self.visit(track)
            self.assertEqual(
                self.page.locator(".hero-back").bounding_box()["x"],
                self.page.locator(".hero-eyebrow").bounding_box()["x"],
                "Back link must align with the left-aligned track hero",
            )
        self.visit("voice-agents/")
        expect(self.page.get_by_role("heading", level=1)).to_have_text(
            re.compile(r"^Voice experiences\s*coming soon$")
        )
        expect(self.page.locator("#core-journey")).to_have_count(0)
        self.page.get_by_role("link", name="Compare learning paths").click()
        expect(self.page).to_have_url(self.base + AGENT_GUIDE)

    def test_home_links_to_agent_selection_guide(self):
        self.visit()
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("Foundry Agent Service")
        expect(self.page.locator("#who-builds-agents")).to_have_count(0)
        expect(self.page.locator(".home-actions .secondary-action")).to_have_count(0)
        cards = self.page.locator("#choose-agent-type .agent-type-grid > li")
        expect(cards.nth(0)).to_contain_text("Configure the agent; Foundry runs the loop")
        expect(cards.nth(1)).to_contain_text("Your code runs the loop; Foundry hosts it")
        for width, scheme in ((1440, "light"), (768, "light"), (320, "dark")):
            with self.subTest(width=width, scheme=scheme):
                self.page.set_viewport_size({"width": width, "height": 1000})
                self.page.emulate_media(color_scheme=scheme, reduced_motion="reduce")
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), width
                )
                self.assertTrue(
                    cards.evaluate_all(
                        """cards => cards.every(card => {
                            const rect = card.getBoundingClientRect();
                            return [...card.querySelectorAll('h3, p, .content-badge')].every(el => {
                                const box = el.getBoundingClientRect();
                                return box.left >= rect.left && box.right <= rect.right;
                            });
                        })"""
                    ),
                    "Path labels and descriptions must fit their cards",
                )
                self.page.screenshot(
                    path=self.screenshots / f"home-business-{scheme}-{width}.png", full_page=True
                )

        self.page.emulate_media(reduced_motion="no-preference")
        self.page.get_by_role("link", name="Compare agent types", exact=True).click()
        expect(self.page).to_have_url(self.base + AGENT_GUIDE)
        compare = self.page.locator("#compare-options")
        for example in ("employee onboarding", "procurement", "field operations"):
            expect(compare).to_contain_text(example)
        roles = self.page.locator("#who-builds-agents")
        for role in ("Business experts", "Application and AI developers", "Platform, security"):
            expect(roles).to_contain_text(role)
        comparison = compare.get_by_role("article")
        self.assertEqual(
            comparison.get_by_role("heading", level=3).all_inner_texts(),
            ["Configured agents", "Custom-code agents"],
        )
        expect(comparison.nth(0)).to_contain_text("Foundry portal")
        expect(comparison.nth(1)).to_contain_text("LangGraph")
        for width, same_row in ((1440, True), (320, False)):
            with self.subTest(guide_width=width):
                self.page.set_viewport_size({"width": width, "height": 1000})
                self.assertEqual(
                    comparison.evaluate_all("cards => cards[0].offsetTop === cards[1].offsetTop"),
                    same_row,
                )
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), width
                )
        expect(compare.get_by_role("link", name="Explore voice experiences")).to_have_attribute(
            "href", "../voice-agents/"
        )
        expect(
            self.page.get_by_role("link", name="Explore the configured-agent labs")
        ).to_have_attribute("href", "../prompt-agents/")
        self.page.get_by_role("link", name="Explore the custom-code agent labs").click()
        expect(self.page).to_have_url(self.base + HOSTED)

    def assert_prompt_diagram_labels_fit(self, diagram):
        cards = diagram.locator(".diagram-node")
        expect(cards.first).to_be_visible()
        overflows = cards.evaluate_all(
            """nodes => nodes.flatMap(node => {
                const card = node.querySelector('rect').getBBox();
                return [...node.querySelectorAll('text')].flatMap(text => {
                    const overflows = [];
                    const originalFont = text.style.fontFamily;
                    // Exercise a wider system font without adding a web font.
                    for (const font of ['', 'Verdana, system-ui, sans-serif']) {
                        if (font) text.style.fontFamily = font;
                        const box = text.getBBox();
                        if (box.x < card.x || box.y < card.y ||
                            box.x + box.width > card.x + card.width - 6 ||
                            box.y + box.height > card.y + card.height) {
                            overflows.push(`${font || 'default'}: ${text.textContent}`);
                        }
                    }
                    text.style.fontFamily = originalFont;
                    return overflows;
                });
            })"""
        )
        self.assertEqual(overflows, [], "Architecture labels must fit inside their cards")

    def test_prompt_agent_journey_and_responsive_architecture(self):
        sections = self.page.locator(".home-sections > section")
        self.visit(HOSTED)
        hosted_sections = sections.evaluate_all("nodes => nodes.map(node => node.id)")
        self.visit("prompt-agents/")
        self.assertEqual(
            sections.evaluate_all("nodes => nodes.map(node => node.id)"),
            hosted_sections,
        )
        expect(self.page.locator("#production-gap .challenge-grid > li")).to_have_count(6)
        expect(self.page.locator("#about-workshop .audience-note")).to_be_visible()
        hero = self.page.locator(".home-hero")
        canvas = hero.get_by_role("img", name="Workshop capability canvas")
        build = self.page.locator("#what-youll-build")
        overview = build.get_by_role("img", name="Shopping Assistant prompt agent architecture")
        expect(overview.locator(".diagram-runtime")).to_have_count(1)
        expect(overview.locator(".diagram-icon-tile")).to_have_count(12)
        expect(overview.get_by_text("Foundry IQ", exact=True)).to_have_count(1)
        expect(overview.get_by_text("Toolbox", exact=True)).to_have_count(1)
        expect(overview.get_by_text("Web Search", exact=True)).to_have_count(1)
        for width, scheme in ((1440, "light"), (390, "dark")):
            with self.subTest(width=width, scheme=scheme):
                self.page.set_viewport_size({"width": width, "height": 1000})
                self.page.emulate_media(color_scheme=scheme, reduced_motion="reduce")
                expect(canvas).to_be_visible()
                expect(canvas.locator(".hub-label strong")).to_have_text("Prompt agent")
                expect(canvas.locator(".map-stage-use")).to_contain_text("Playground & web chat")
                expect(canvas.locator(".map-stage-run .map-node")).to_have_count(4)
                expect(canvas.locator(".map-stage-improve")).to_contain_text("Evaluations")
                expect(canvas.locator(".map-stage-improve")).to_contain_text("Trace review")
                expect(overview).to_be_visible()
                self.assert_prompt_diagram_labels_fit(overview)
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), width
                )
                hero.screenshot(path=self.screenshots / f"prompt-hero-{scheme}-{width}.png")
                build.screenshot(path=self.screenshots / f"prompt-build-{scheme}-{width}.png")
        self.page.emulate_media(color_scheme="light", reduced_motion="no-preference")
        self.page.set_viewport_size({"width": 1440, "height": 1000})
        starts = self.page.locator("#core-journey .journey-rail a")
        expect(starts).to_have_count(7)
        expect(starts.locator(".journey-icon .ui-icon")).to_have_count(7)
        expect(starts.locator(".journey-arrow")).to_have_count(7)
        starts.get_by_role("heading", name="Your first prompt agent").click()
        for index, route in enumerate(PROMPT_ROUTES):
            with self.subTest(route=route):
                expect(self.page).to_have_url(self.base + route)
                diagram = self.page.locator("article .prompt-flow")
                expect(diagram).to_be_visible()
                with self.subTest(check="diagram labels"):
                    self.assert_prompt_diagram_labels_fit(diagram)
                next_lesson = self.page.locator(".lesson-pager a[rel=next]")
                if index + 1 == len(PROMPT_ROUTES):
                    expect(next_lesson).to_have_count(0)
                else:
                    next_lesson.click()
        self.page.set_viewport_size({"width": 320, "height": 800})
        self.visit("prompt-agents/02-tools-and-skills/02-foundry-iq/")
        figure = self.page.locator("article .prompt-flow")
        expect(figure).to_contain_text("Keyless Search project connection")
        self.assert_prompt_diagram_labels_fit(figure)
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)
        canvas = figure.get_by_role("region")
        self.assertTrue(canvas.evaluate("el => el.scrollWidth > el.clientWidth"))
        expect(self.page.locator("article img[src$='knowledge-add.png']")).to_be_visible()

    def test_setup_next_follows_the_chosen_track(self):
        setup = "labs/00-getting-ready/03-setting-up-foundry/"
        next_lesson = self.page.locator(".lesson-pager a[rel=next]")
        for landing, lab, title, section in [
            (
                "prompt-agents/",
                "prompt-agents/01-prompt-agent/",
                "Your first prompt agent",
                "Configured agent labs",
            ),
            (
                "hosted-agents/",
                "labs/01-hosted-agent/",
                "Your first hosted agent",
                "Custom-code agent labs",
            ),
        ]:
            with self.subTest(track=landing):
                self.visit(landing)
                self.visit(setup)
                expect(next_lesson).to_contain_text(title)
                sidebar = self.page.get_by_role("navigation", name="Learning path")
                expect(sidebar.locator(f'details[data-nav-section="{section}"]')).to_have_attribute(
                    "open", ""
                )
                next_lesson.click()
                expect(self.page).to_have_url(self.base + lab)

    def test_landing_explains_workshop_purpose_and_audience(self):
        self.visit(HOSTED)
        expect(self.page.get_by_role("heading", level=1)).to_have_text(
            re.compile(r"^Build an assistant\s*with your own code$")
        )

        sections = self.page.locator(".home-sections > section")
        self.assertEqual(
            sections.evaluate_all("els => els.map(el => el.id)"),
            [
                "production-gap",
                "about-workshop",
                "what-youll-build",
                "before-you-begin",
                "core-journey",
            ],
        )

        challenges = self.page.locator("#production-gap .challenge-grid > li")
        self.assertEqual(
            challenges.locator("h3").all_inner_texts(),
            ["Hosting", "Sessions", "Memory", "Security and governance", "Tools", "Evaluation"],
        )
        expect(challenges.first).to_contain_text("No cluster to provision or manage")
        for index in range(challenges.count()):
            expect(challenges.nth(index).locator(".challenge-answer a")).to_have_attribute(
                "href", re.compile(r"^\.\./labs/0[1-5]-")
            )

        about = self.page.locator("#about-workshop")
        expect(about).to_contain_text("LangGraph or another agentic framework")
        expect(about).to_contain_text("hosted agents")
        expect(about).to_contain_text("without switching frameworks")
        expect(about.get_by_role("link", name="configured-agent track")).to_have_attribute(
            "href", "../prompt-agents/"
        )

        audience = self.page.locator("#who-its-for")
        expect(audience).to_contain_text("developer responsible for one agent application")
        expect(audience).to_contain_text("Platform teams")
        expect(audience).to_contain_text("standardize and scale multiple")
        expect(audience).to_contain_text("outside this workshop's scope")

        build = self.page.locator("#what-youll-build")
        expect(build.get_by_role("heading", name="What you'll build", exact=True)).to_be_visible()
        expect(build).to_contain_text("Shopping is just the example")
        expect(build).to_contain_text("other agentic applications")
        expect(build.locator("img[src*='web-chat-conversation']")).to_have_count(0)
        architecture = build.get_by_role("img", name="Shopping Assistant architecture")
        for label in ("Shopping Assistant", "Memory", "Toolbox", "Foundry IQ", "App Insights"):
            expect(architecture.get_by_text(label, exact=True)).to_be_visible()
        self.page.get_by_role("link", name=re.compile("See what you'll build")).click()
        self.assertTrue(self.page.url.endswith("#what-youll-build"))
        self.assertFalse(
            architecture.evaluate(
                "svg => [...svg.querySelectorAll('use')].some(u => !u.href.baseVal.includes('assets/icons.svg#'))"
            )
        )

        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for width in (1440, 1024, 768, 390, 320):
                with self.subTest(theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 1000})
                    expect(architecture).to_be_visible()
                    expect(about).to_be_visible()
                    expect(audience).to_be_visible()
                    self.assertLessEqual(
                        self.page.evaluate("document.documentElement.scrollWidth"), width
                    )
                    self.page.locator("#production-gap").screenshot(
                        path=self.screenshots / f"home-challenges-{theme}-{width}.png"
                    )
                    build.screenshot(path=self.screenshots / f"home-build-{theme}-{width}.png")

    def test_landing_top_navigation_pillars_and_mobile_section_links(self):
        self.visit()
        workshop_name = "Microsoft Foundry Agent Service Workshop"
        expect(self.page).to_have_title(workshop_name)
        eyebrow = self.page.locator(".hero-eyebrow")
        expect(eyebrow).to_have_text(workshop_name)
        self.assertIn(
            eyebrow.evaluate("el => getComputedStyle(el, '::before').content"),
            ("none", "normal"),
        )
        expect(self.page.locator(".wordmark")).to_have_text(workshop_name)
        expect(self.page.locator(".footer-brand")).to_have_text(workshop_name)
        expect(self.page.locator(".footer-note")).to_have_text(
            "Learn to build AI agents with a hands-on retail example."
        )
        expect(self.page.get_by_role("heading", level=1)).to_have_count(1)
        expect(self.page.get_by_role("term")).to_have_count(0)
        expect(self.page.get_by_role("navigation", name="Learning path")).to_have_count(0)
        expect(self.page.get_by_text("On This Page", exact=True)).not_to_be_attached()
        primary = self.page.get_by_role("navigation", name="Primary navigation")
        footer = self.page.locator("footer")
        expect(primary).to_be_visible()
        for link, href in (
            (
                primary.get_by_role("link", name="Documentation (opens in a new tab)", exact=True),
                "https://learn.microsoft.com/en-us/azure/foundry/agents/overview",
            ),
            (
                primary.get_by_role(
                    "link", name="Foundry samples (opens in a new tab)", exact=True
                ),
                "https://github.com/microsoft-foundry/foundry-samples",
            ),
            (
                self.page.locator("header").get_by_role(
                    "link", name="GitHub repository (opens in a new tab)", exact=True
                ),
                "https://github.com/microsoft-foundry/foundry-agent-service-workshop",
            ),
            (
                footer.get_by_role(
                    "link", name="Microsoft Foundry docs (opens in a new tab)", exact=True
                ),
                "https://learn.microsoft.com/en-us/azure/foundry/agents/overview",
            ),
            (
                footer.get_by_role("link", name="Repository (opens in a new tab)", exact=True),
                "https://github.com/microsoft-foundry/foundry-agent-service-workshop",
            ),
        ):
            expect(link).to_have_attribute("href", href)
            expect(link).to_have_attribute("target", "_blank")
            expect(link).to_have_attribute("rel", "noopener noreferrer")
        expect(self.page.get_by_role("link", name="Optional labs", exact=True)).to_have_count(0)
        primary.get_by_role("link", name="Choose your path", exact=True).click()
        expect(self.page).to_have_url(self.base + AGENT_GUIDE)
        expect(
            self.page.get_by_role("heading", name="Choose an agent type", exact=True)
        ).to_be_visible()
        self.visit()
        self.page.set_viewport_size({"width": 390, "height": 844})
        expect(primary).not_to_be_visible()
        self.page.get_by_role("button", name="Menu", exact=True).click()
        dialog = self.page.get_by_role("dialog", name="Workshop navigation")
        expect(dialog.get_by_role("link", name="Documentation")).to_have_attribute(
            "href", "https://learn.microsoft.com/en-us/azure/foundry/agents/overview"
        )
        expect(dialog.get_by_role("link", name="Documentation")).to_have_attribute(
            "target", "_blank"
        )
        expect(dialog.get_by_role("link", name="Documentation")).to_have_attribute(
            "rel", "noopener noreferrer"
        )
        expect(dialog.get_by_role("link", name="Optional labs", exact=True)).to_have_count(0)
        dialog.get_by_role("link", name="Choose your path", exact=True).click()
        expect(dialog).not_to_be_visible()
        expect(self.page).to_have_url(self.base + AGENT_GUIDE)
        expect(self.page.get_by_role("img", name="Workshop capability canvas")).to_have_count(0)
        self.visit(HOSTED)
        diagram = self.page.get_by_role("img", name="Workshop capability canvas")
        expect(diagram).to_have_accessible_description(
            re.compile(
                r"three stages.*Use:.*web chat.*Foundry Agent Service.*managed hosting and evaluations.*Run:.*Shopping Assistant.*hosted agent.*managed infrastructure.*Improve:.*latency improvements.*fed back",
                re.IGNORECASE,
            )
        )
        expect(diagram).not_to_contain_text("Optimization")
        expect(diagram.locator(".map-stage-use")).to_contain_text("Customer experience")
        service = diagram.locator(".map-service")
        expect(service.locator(".map-service-title")).to_have_text("Foundry Agent Service")
        expect(service.locator(".map-stage-use")).to_have_count(0)
        runtime = service.locator(".map-stage-run")
        expect(runtime.locator(".map-hub")).to_contain_text("Hosted agent")
        expect(runtime.locator(".map-hub")).to_contain_text(
            "Managed hosting for the Shopping Assistant"
        )
        improvement = service.locator(".map-stage-improve")
        expect(improvement).to_contain_text("Use evidence to refine")
        expect(improvement.get_by_text("Evaluations", exact=True)).to_be_visible()
        expect(diagram).to_contain_text("Feed findings back to the agent")
        expect(diagram).to_contain_text("Foundry IQ, MCP, APIs & Toolbox")
        expect(diagram).to_contain_text("Foundry Memory")
        expect(diagram).to_contain_text("Traces & monitoring")
        expect(diagram).to_contain_text("Entra ID & roles")
        for label in (
            "Foundry Agent Service",
            "Hosted agent",
            "Web chat",
            "Memory",
            "Identity & access",
            "Knowledge & tools",
            "Observability",
            "Evaluations",
            "Latency improvements",
        ):
            text = diagram.get_by_text(label, exact=True)
            expect(text).to_be_visible()
            bounds = text.bounding_box()
            self.assertGreaterEqual(bounds["x"], 0)
            self.assertLessEqual(bounds["x"] + bounds["width"], 390)
            self.assertGreaterEqual(
                text.evaluate("el => parseFloat(getComputedStyle(el).fontSize)"), 11
            )

    def test_homepage_diagram_cards_are_aligned(self):
        self.visit(HOSTED)
        diagram = self.page.get_by_role("img", name="Workshop capability canvas")
        for width in (320, 390, 640, 641, 768, 1024, 1199, 1200, 1440, 1920):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 1000})
                layout = self.page.locator(".hero-grid").bounding_box()
                copy = self.page.locator(".hero-copy").bounding_box()
                figure = self.page.locator(".hero-illustration").bounding_box()
                if width >= 1200:
                    self.assertGreaterEqual(figure["x"], copy["x"] + copy["width"])
                    self.assertGreater(figure["width"], copy["width"])
                    self.assertAlmostEqual(
                        figure["y"] + figure["height"] / 2,
                        copy["y"] + copy["height"] / 2,
                        delta=1,
                    )
                else:
                    self.assertGreaterEqual(figure["y"], copy["y"] + copy["height"])
                    self.assertLessEqual(figure["width"], layout["width"] + 1)
                runtime = diagram.locator(".run-grid")
                grid = runtime.bounding_box()
                hub = runtime.locator(".map-hub").bounding_box()
                hub_label = runtime.locator(".hub-label").bounding_box()
                for axis, dimension in (("x", "width"), ("y", "height")):
                    self.assertGreaterEqual(hub_label[axis], hub[axis] - 1)
                    self.assertLessEqual(
                        hub_label[axis] + hub_label[dimension],
                        hub[axis] + hub[dimension] + 1,
                    )
                cards = [card.bounding_box() for card in runtime.locator(".map-node").all()]
                if width > 640:
                    for card in cards[1:]:
                        for dimension in ("width", "height"):
                            self.assertAlmostEqual(cards[0][dimension], card[dimension], delta=1)
                    for left, right in ((cards[0], cards[2]), (cards[1], cards[3])):
                        self.assertAlmostEqual(left["y"], right["y"], delta=1)
                    for axis, dimension in (("x", "width"), ("y", "height")):
                        self.assertAlmostEqual(
                            hub[axis] + hub[dimension] / 2,
                            grid[axis] + grid[dimension] / 2,
                            delta=1,
                        )
                else:
                    for card in [hub, *cards]:
                        self.assertAlmostEqual(grid["x"], card["x"], delta=1)
                        self.assertAlmostEqual(grid["width"], card["width"], delta=1)
                improvement = diagram.locator(".improve-grid").bounding_box()
                for dimension in ("x", "width"):
                    self.assertAlmostEqual(grid[dimension], improvement[dimension], delta=1)

    def test_motion_and_reduced_motion(self):
        self.visit(HOSTED)
        overview = self.page.get_by_role("img", name="Workshop capability canvas")
        self.assertGreater(overview.locator("path").count(), 0)
        self.page.get_by_role("button", name="Pause motion").click()
        expect(self.page.get_by_role("button", name="Resume motion")).to_have_attribute(
            "aria-pressed", "true"
        )
        states = overview.evaluate("svg => svg.getAnimations({subtree:true}).map(a => a.playState)")
        self.assertTrue(states)
        self.assertEqual(set(states), {"paused"})
        self.page.get_by_role("button", name="Resume motion").click()
        self.assertEqual(
            set(
                overview.evaluate("svg => svg.getAnimations({subtree:true}).map(a => a.playState)")
            ),
            {"running"},
        )
        self.page.emulate_media(reduced_motion="reduce")
        expect(self.page.get_by_role("button", name="Reduced motion enabled")).to_be_disabled()
        expect(overview).to_be_visible()
        expect(overview.get_by_text("Foundry Agent Service", exact=True)).to_be_visible()
        self.assertEqual(overview.evaluate("svg => svg.getAnimations({subtree:true}).length"), 0)

    def test_wide_and_narrow_screenshots_and_local_runtime_assets(self):
        routes = [
            *ROUTES,
            "labs/02-observability-and-evals/",
            "labs/01-hosted-agent/01-create-langgraph-agent/",
            "labs/05-security-and-governance/01-security-in-this-workshop/",
            "labs/02-observability-and-evals/01-observability/",
            "labs/02-observability-and-evals/02-evals/",
        ]
        for theme in ("light", "dark"):
            for index, route in enumerate(routes):
                self.page.emulate_media(color_scheme=theme)
                self.page.goto(self.base + route, wait_until="networkidle")
                if route == ROUTES[1]:
                    expect(self.page.get_by_role("img", name="First conversation")).to_have_count(1)
                if route == ROUTES[2]:
                    expect(
                        self.page.get_by_role("img", name="Hosted agent request flow")
                    ).to_be_visible()
                self.page.screenshot(
                    path=self.screenshots / f"{index}-{theme}-wide.png", full_page=True
                )
                self.assertEqual(
                    self.page.locator("header").get_by_role("link", name="GitHub").count(), 1
                )
                self.assertEqual(self.page.get_by_role("checkbox").count(), 0)
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"),
                    self.page.evaluate("innerWidth"),
                )
        self.page.set_viewport_size({"width": 390, "height": 844})
        for theme in ("light", "dark"):
            self.page.emulate_media(color_scheme=theme)
            for index, route in enumerate(routes):
                self.page.goto(self.base + route, wait_until="networkidle")
                self.assertLessEqual(
                    self.page.evaluate("document.documentElement.scrollWidth"), 390
                )
                self.page.screenshot(
                    path=self.screenshots / f"{index}-{theme}-narrow.png", full_page=True
                )
                self.page.get_by_role("button", name="Menu", exact=True).click()
                dialog = self.page.get_by_role("dialog", name="Workshop navigation")
                expect(dialog).to_be_visible()
                overview = dialog.get_by_role("link", name="Getting ready overview", exact=True)
                if not overview.is_visible():
                    dialog.locator("summary").filter(has_text="Getting ready").click()
                overview.click()
                expect(self.page.get_by_role("heading", level=1)).to_have_text("Getting ready")
        self.page.get_by_role("button", name="Search", exact=False).click()
        self.page.get_by_role("searchbox").fill("memory")
        expect(self.page.get_by_role("dialog").get_by_role("link").first).to_be_visible()


if __name__ == "__main__":
    unittest.main()
