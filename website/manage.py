"""Build, check, or serve the same artifact at its real project-site prefix."""

import argparse
import functools
import re
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class PreviewHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def build():
    subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "-f", str(HERE / "mkdocs.yml")],
        cwd=ROOT,
        check=True,
    )


def server(port, directory=HERE / ".build"):
    return ThreadingHTTPServer(
        ("127.0.0.1", port),
        functools.partial(PreviewHandler, directory=str(directory)),
    )


def add_contributors(handles, content=HERE / "content"):
    unique = {}
    for handle in handles:
        handle = handle.removeprefix("@")
        if len(handle) > 39 or not re.fullmatch(r"[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*", handle):
            raise ValueError(f"Invalid GitHub handle: {handle!r}")
        unique.setdefault(handle.lower(), handle)

    roster = content / "contributors/index.md"
    text = roster.read_text(encoding="utf-8")
    intro, marker, body = text.partition('<div class="contributors" markdown="1">\n')
    entries, end, outro = body.partition("\n</div>")
    if not marker or not end:
        raise ValueError(f"Could not find the contributor list in {roster}")
    lines = entries.strip().splitlines()
    existing = {}
    names = {}
    for index, line in enumerate(lines):
        if match := re.fullmatch(
            r"- \[!\[\]\([^)]+\) (.*)\]\(https://github\.com/([a-zA-Z0-9-]+)\)", line
        ):
            key = match[2].lower()
            existing[key] = index
            if name := re.fullmatch(r"<span>\*\*(.+)\*\* @[a-zA-Z0-9-]+</span>", match[1]):
                names[key] = name[1]

    formats = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
    max_bytes = 1024 * 1024
    avatars = {}
    for key, handle in unique.items():
        profile = f"https://github.com/{handle}"
        try:
            with urlopen(f"{profile}.png?size=96", timeout=15) as response:
                extension = formats.get(response.headers.get_content_type())
                image = response.read(max_bytes + 1)
        except OSError as error:
            raise ValueError(
                f"Could not download the GitHub avatar for @{handle}: {error}"
            ) from error
        if not extension or not image or len(image) > max_bytes:
            raise ValueError(f"Unexpected GitHub avatar format or size for @{handle}")
        filename = f"{handle}.{extension}"
        avatars[filename] = image
        label = f"<span>**{names[key]}** @{handle}</span>" if key in names else f"@{handle}"
        line = f"- [![](../assets/contributors/{filename}) {label}]({profile})"
        if key in existing:
            lines[existing[key]] = line
        else:
            lines.append(line)

    avatar_dir = content / "assets/contributors"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    for filename, image in avatars.items():
        (avatar_dir / filename).write_bytes(image)
    roster.write_text(
        intro + marker + "\n" + "\n".join(lines) + "\n" + end + outro, encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "preview", "check", "add-contributors"])
    parser.add_argument("handles", metavar="HANDLE", nargs="*", help="for add-contributors")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.command == "add-contributors":
        if not args.handles:
            parser.error("add-contributors requires at least one GitHub handle")
        try:
            add_contributors(args.handles)
        except (ValueError, OSError) as error:
            parser.exit(1, f"Could not update contributors: {error}\n")
        print("Updated the contributor roster and local avatars.")
        return
    if args.handles:
        parser.error("GitHub handles are only accepted by add-contributors")
    if args.command == "check":
        subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(HERE / "tests"), "-v"],
            cwd=ROOT,
            check=True,
        )
        return
    build()
    if args.command == "preview":
        with server(args.port) as http:
            print(
                f"Preview: http://127.0.0.1:{http.server_port}/foundry-agent-service-workshop/",
            )
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
