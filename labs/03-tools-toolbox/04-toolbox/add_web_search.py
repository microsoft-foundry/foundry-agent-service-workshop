"""Create a new version of the shopping Toolbox that adds web search."""

import os

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import WebSearchToolboxTool
from azure.identity import DefaultAzureCredential


def main() -> int:
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip()
    name = os.environ.get("SHOPPING_TOOLBOX_NAME", "").strip()
    if not endpoint or not name:
        raise SystemExit("Toolbox settings are missing. Repeat step 1 in this terminal.")

    with AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential()) as project:
        default = project.toolboxes.get(name).default_version
        current = project.toolboxes.get_version(name, default)
        print(f"Default version {default}: {', '.join(t.type for t in current.tools)}")
        if any(t.type == "web_search" for t in current.tools):
            print("The default version already includes web search.")
            return 0

        # Reuse an unpublished web search version instead of creating a duplicate.
        for version in project.toolboxes.list_versions(name, order="desc"):
            if any(t.type == "web_search" for t in version.tools):
                print(f"Version {version.version} already adds web search; it isn't published yet.")
                return 0

        # Versions are immutable: copy the current tools and add one more.
        created = project.toolboxes.create_version(
            name,
            tools=[*current.tools, WebSearchToolboxTool()],
            description="Platform shopping tools plus web search.",
        )
        print(f"Created version {created.version}: {', '.join(t.type for t in created.tools)}")
        print("Consumers still use the default version until you publish this one.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
