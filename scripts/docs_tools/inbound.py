"""Find pages and anchors linked from outside the docs that a built site lacks.

``inbound_links.txt`` lists them as ``path/`` or ``path/#anchor``. Run after
``mkdocs build -d site``::

    python scripts/docs_tools/inbound.py site
"""

from __future__ import annotations

import sys
from html.parser import HTMLParser
from pathlib import Path

LINKS_FILE = Path(__file__).with_name("inbound_links.txt")


class _Ids(HTMLParser):
    """Collect the ``id`` attributes of a page's elements."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.ids.update(value for name, value in attrs if name == "id" and value)


def _has(site_dir: Path, link: str) -> bool:
    path, _, anchor = link.partition("#")
    page = site_dir / path / "index.html"
    if not page.is_file():
        return False
    if not anchor:
        return True
    parser = _Ids()
    parser.feed(page.read_text(encoding="utf-8"))
    return anchor in parser.ids


def missing(site_dir: Path, links: list[str]) -> list[str]:
    """Return the links whose page or anchor the built site does not have."""
    return [link for link in links if not _has(site_dir, link)]


def read_links(path: Path) -> list[str]:
    """Read one link per line, skipping blank lines and lines starting with ``#``."""
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: inbound.py SITE_DIR", file=sys.stderr)
        return 2
    links = read_links(LINKS_FILE)
    absent = missing(Path(argv[0]), links)
    for link in absent:
        print(f"missing: {link}")
    if absent:
        print(f"{len(absent)} of {len(links)} inbound links are missing; see {LINKS_FILE.name}")
    return 1 if absent else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
