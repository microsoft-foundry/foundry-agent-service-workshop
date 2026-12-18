# Workshop site

This folder builds the workshop website with MkDocs. It renders the home page and
every lab and learning subtopic README listed in `mkdocs.yml`. The shared setup
comes first, then hosted Labs 01–05 build on each other. Lab 06 is a standalone addition after Lab 01, Lab 07 uses
the Lab 04 memory agent, and Lab 08 is cleanup after the learner finishes the labs
they plan to run.
The complete site can be previewed locally without executing lab code,
provisioning Azure resources, or deploying anything.

## Run locally

From the repository root, with Python 3.11+ and [uv](https://docs.astral.sh/uv/),
install the pinned dependencies once:

```sh
uv sync --project website --locked
```

Activate the site's Python environment in each new terminal, then start MkDocs
from the repository root:

```sh
source website/.venv/bin/activate
mkdocs serve
```

In Windows PowerShell, use `website\.venv\Scripts\Activate.ps1` instead of
`source website/.venv/bin/activate`.

Open <http://127.0.0.1:8000/foundry-agent-service-workshop/>. MkDocs automatically
rebuilds and refreshes the browser when you edit site content, lab lessons,
referenced synthetic data, or theme overrides. Stop it with Ctrl+C.
If port 8000 is occupied, use `mkdocs serve -a 127.0.0.1:8001`.

The root `../mkdocs.yml` inherits the publishing configuration in `mkdocs.yml`
and adds repository-relative paths and live-reload watches. There is no need
to pass `-f` or `--watch`. Activation only makes the pinned `mkdocs` executable
available in your terminal; it does not run a separate service or require Azure
credentials. Without activation, use
`uv run --project website --no-sync mkdocs serve` from the repository root.

The lockfile pins the tested toolchain, including `mkdocs-shadcn==0.13.0`.
Package proxies are build-time only. All browser resources are served
locally; there is no CDN or analytics dependency.

## Build, preview, check

For an exact built-artifact preview (without automatic rebuilding), or to run
the acceptance checks:

```sh
website/.venv/bin/python website/manage.py build
website/.venv/bin/python website/manage.py preview
# Open http://127.0.0.1:8000/foundry-agent-service-workshop/

# Install Chromium once, only if running the browser checks:
website/.venv/bin/python -m playwright install chromium
website/.venv/bin/ruff check website
website/.venv/bin/ruff format --check website
website/.venv/bin/python website/manage.py check
```

Use `preview --port 8001` if port 8000 is occupied. Preview binds only to
loopback and serves the **built artifact** at the project-site prefix, not at
the host root. Re-run `build` after editing to refresh the running preview.
Stop preview with Ctrl+C.

Checks build the site, compare source fingerprints, validate routes, internal
anchors, references and assets, and exercise reader interactions in Chromium.
They use an ephemeral local port, enumerate every configured lesson page, and
exercise the complete previous/next sequence. Browser checks cover nested
navigation and search, direct entry, theme persistence, preview components, and
wide/narrow layouts. Screenshots of home, both previews, and representative
outline and nested subtopic pages in both themes go in `website/test-results/`.
The unrelated MCP-server test suite is not part of this command.

## Source boundaries and review

- `content/`: site-owned pages and assets.
- `mkdocs.yml`: deliberately selects learning pages and their nested navigation.
- `../mkdocs.yml`: root entry point for `mkdocs serve`, inheriting the site configuration.
- `hooks.py`: reads the selected canonical READMEs; maps lesson links, preserves
  supporting references, and adapts GitHub alerts and native expandable sections.
- `overrides/`: small presentation overrides on the pinned theme's shell.
- `.build/staging/`: generated lesson Markdown required by the theme's raw
  Markdown export. Never edit or commit this directory.
- `.build/foundry-agent-service-workshop/`: disposable built output.

The build never rewrites `getting-started/`, `hosted-agent-labs/`, `prompt-agent-labs/`, `docs/`, or the
root README. Only referenced non-Markdown source assets are copied; the repository
is not copied wholesale.
Keep required instructions visible. Native `<details>` sections are for optional
depth; `<details open>` remains open. Lesson maturity is explicit, not inferred
from polish.

### Adding pages and maintaining status

To add people to the public Contributors page, run this from the repository root
with one or more public GitHub handles (with or without `@`):

```sh
python website/manage.py add-contributors HANDLE1 HANDLE2
```

The command downloads the avatars into `content/assets/contributors/` and
updates [`content/contributors/index.md`](content/contributors/index.md).
Re-run it with an existing handle to repair an entry or refresh its avatar.
To show a contributor's preferred public display name, replace the `@HANDLE`
label in their Markdown entry with `<span>**Display Name** @HANDLE</span>`.
Avatar refreshes keep that name.
Include the Markdown and avatar changes together. The roster is curated; site
builds and readers don't need to contact GitHub for avatars.

The homepage links directly to the labs. The guide at `choose-an-agent/` explains
business use cases, team roles, and the choice of
**Configured agents** (Foundry prompt agents) or **Custom-code agents** (Foundry
hosted agents). Use those reader-facing names for track navigation and retain the
official terms where learners need to recognize a product feature. These labels
don't rename the public URLs or the canonical technical lessons.

The `nav` entries in `mkdocs.yml` are the lesson allowlist. A selected
`labs/00-getting-ready/.../index.md` route reads from `getting-started/`;
other `labs/.../index.md` routes read from `hosted-agent-labs/`. Prompt lessons
under `prompt-agents/` read from `prompt-agent-labs/`; the track landing page
lives in `content/prompt-agents/`. The end-to-end prompt topology uses
`overrides/diagrams/prompt-solution-architecture.html`. The maps in `prompt_architecture.py`
are for individual lessons. Leave room for wider system fonts when editing SVG labels;
the browser checks measure text against its card. Public URLs stay unchanged, and no
website lesson copy is maintained. Keep parent pages as
useful overviews and nest their learning subtopics underneath them.
The sidebar labels a group's parent page **Overview**. Previous/next links follow
the lesson order, skipping track landing pages. Lab numbering does not establish
prerequisites.
Every lab has the same expandable section treatment, including labs whose only
current child is their overview. New subtopics can be added without changing
that lab's navigation style.
Search prioritizes matching lesson titles and keeps all other matching pages
and sections reachable in its scrollable dialog.

Unconfigured project documentation, including the MCP runtime's `server/README.md`,
is not published as a lesson. Contextual supporting Markdown references lead to
their repository sources; links to configured lessons lead to generated pages.
The root README's learning-path reference leads to home. Only directly referenced
non-Markdown source assets are copied under `references/`.

Page maturity metadata defaults to **Outline**; `extra.lesson_status` in
`mkdocs.yml` can override it for individual source paths. These statuses are not
displayed on lesson pages. Keep readiness notes in the canonical lesson content.
Lesson maturity is independent of the publication mode in deployment metadata.

## Publish to GitHub Pages

The deployed GitHub Pages site is public. Publish only content and assets
intended for public access; never publish secrets or non-public learner or
customer data.

`.github/workflows/workshop-site.yml` validates every push and pull request.
It publishes only when the repository variable `SITE_PUBLISH_MODE` is `main` and
the run is on `main`. Pull requests and other branches only validate.

One-time setup:

1. In the repository's **Settings > Pages**, set **Source** to **GitHub Actions**.
2. Turn on publishing and run the workflow:

    ```sh
    gh variable set SITE_PUBLISH_MODE --body main
    gh workflow run workshop-site.yml --ref main
    ```

Set `SITE_PUBLISH_MODE=disabled` to pause publishing. Changing the variable alone
doesn't start a deployment.

The workflow runs the lint, build, link, asset, and Chromium checks, then uploads
the exact checked build with `actions/upload-pages-artifact` and deploys it with
`actions/deploy-pages`. A project Pages site serves from `/<repository-name>/`, and
the build expects `/foundry-agent-service-workshop/`, matching this repository's
name and the prefix in `mkdocs.yml`, `hooks.py`, `manage.py`, and `publish.py`.
`publication.json` and page metadata record the source commit and workflow run.

After a deployment, open the URL in the run summary and check home, a nested
lesson, search, both themes, and a supporting download. Compare
`publication.json` with the run's commit SHA, or run:

```sh
website/.venv/bin/python website/publish.py smoke \
  --url https://OWNER.github.io/foundry-agent-service-workshop/ \
  --branch main --revision COMMIT_SHA --publication release
```

The `workshop-browser-review` run artifact contains screenshots from the browser
checks.
