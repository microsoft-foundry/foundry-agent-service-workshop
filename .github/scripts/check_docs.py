"""Check the security and supply chain guides' tables, links, and cross-references.

Usage:
    python .github/scripts/check_docs.py [--external] [FILE ...]

Checks each file (default: docs/security.md, docs/supply-chain.md, and the Lab 05
security overview) for:
- tables whose rows have a different number of cells than their header
- links to anchors that don't exist (headings, HTML id="..." or {#id}), in the same
  file or another Markdown file
- relative links to files that don't exist
- links to line numbers (#L10), which drift when the target file changes
- recommendation IDs (R1, R2, ...) used but not defined, or not numbered 1..n
- OWASP risk IDs (every ASI01..ASI10, and any ID in an "OWASP risks" column)
  that are missing from the threat table

With --external, it also requests every external URL and reports failures.
Exits with status 1 when a check fails.
"""

import argparse
import collections
import concurrent.futures
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FILES = [
    ROOT / "docs" / "security.md",
    ROOT / "docs" / "supply-chain.md",
    ROOT
    / "hosted-agent-labs/05-security-and-governance/01-security-in-this-workshop/README.md",
    ROOT
    / "prompt-agent-labs/04-security-and-governance/01-security-in-this-workshop/README.md",
]
LINK = re.compile(r"\]\(([^)\s]+)\)")


def strip_code(text):
    """Return lines with fenced code blocks blanked out, keeping line numbers."""
    lines, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            lines.append("")
            continue
        lines.append("" if fenced else line)
    return lines


def slugify(heading):
    heading = re.sub(r"`", "", heading).strip().lower()
    heading = re.sub(r"[^\w\- ]", "", heading)
    return heading.replace(" ", "-")


def anchors(text):
    found, seen = set(), collections.Counter()
    for line in strip_code(text):
        found.update(re.findall(r"""\bid=["']([^"']+)["']""", line))
        found.update(re.findall(r"\{[^}]*#([\w-]+)[^}]*\}", line))
        match = re.match(r"^#{1,6}\s+(.*?)(?:\s*\{[^}]*\})?$", line)
        if match:
            base = slugify(match.group(1))
            found.add(base if seen[base] == 0 else f"{base}-{seen[base]}")
            seen[base] += 1
    return found


def cells(row):
    return len(re.split(r"(?<!\\)\|", row.strip().strip("|")))


def check_file(path, problems, external_urls):
    text = path.read_text(encoding="utf-8")
    lines = strip_code(text)
    name = path.relative_to(ROOT)

    table = []
    for number, line in enumerate(lines + [""], 1):
        if line.startswith("|"):
            table.append((number, line))
            continue
        if table:
            width = cells(table[0][1])
            for row_number, row in table[1:]:
                if cells(row) != width:
                    problems.append(f"{name}:{row_number}: row has {cells(row)} cells, header has {width}")
            table = []

    own = anchors(text)
    for number, line in enumerate(lines, 1):
        for target in LINK.findall(line):
            if target.startswith(("http://", "https://")):
                external_urls.setdefault(target.split("#")[0], f"{name}:{number}")
                continue
            if target.startswith("mailto:"):
                continue
            file_part, _, fragment = target.partition("#")
            if re.fullmatch(r"L\d+(-L\d+)?", fragment):
                problems.append(f"{name}:{number}: line-number link {target}; link the file or a heading")
                continue
            if not file_part:
                if fragment not in own:
                    problems.append(f"{name}:{number}: no heading for #{fragment}")
                continue
            resolved = (path.parent / file_part).resolve()
            if not resolved.exists():
                problems.append(f"{name}:{number}: missing file {file_part}")
            elif fragment and resolved.suffix == ".md":
                if fragment not in anchors(resolved.read_text(encoding="utf-8")):
                    problems.append(f"{name}:{number}: no heading #{fragment} in {file_part}")

    body = "\n".join(lines)
    defined = [int(n) for n in re.findall(r"^\| R(\d+) \|", body, re.M)]
    if defined and defined != list(range(1, len(defined) + 1)):
        problems.append(f"{name}: recommendation IDs aren't numbered R1..R{len(defined)}: {defined}")
    for used in sorted(set(int(n) for n in re.findall(r"\bR(\d+)\b", body)) - set(defined)):
        problems.append(f"{name}: R{used} is used but not defined")

    risks = set(re.findall(r"^\| ((?:ASI|LLM)\d\d) ", body, re.M))
    used = set(re.findall(r"\bASI\d\d\b", body))
    header = None
    for line in lines:
        if not line.startswith("|"):
            header = None
            continue
        row = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if header is None:
            header = row
        elif "OWASP risks" in header and not line.startswith("|---"):
            used |= set(re.findall(r"\b(?:ASI|LLM)\d\d\b", row[header.index("OWASP risks")]))
    for missing in sorted(used - risks):
        problems.append(f"{name}: {missing} is used but has no threat table row")


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (docs link check)"})
    for _ in range(2):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return url, response.status
        except urllib.error.HTTPError as error:
            status = error.code
            if status != 429:
                return url, status
        except (urllib.error.URLError, TimeoutError) as error:
            status = str(error)
    return url, status


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--external", action="store_true", help="also request external URLs")
    args = parser.parse_args()

    problems, external_urls = [], {}
    for path in [p.resolve() for p in args.files] or DEFAULT_FILES:
        check_file(path, problems, external_urls)

    if args.external:
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for url, status in pool.map(fetch, sorted(external_urls)):
                if status == 429:
                    print(f"warning: rate limited, not checked: {url}")
                elif not isinstance(status, int) or status >= 400:
                    problems.append(f"{external_urls[url]}: {url} returned {status}")

    for problem in problems:
        print(problem)
    checked = f"{len(external_urls)} external URLs" if args.external else "no external URLs"
    print(f"RESULT: {'FAIL' if problems else 'PASS'} ({len(problems)} problems; {checked} checked)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
