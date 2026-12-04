"""Build, check, or serve the same artifact at its real project-site prefix."""

import argparse
import functools
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "preview", "check"])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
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
