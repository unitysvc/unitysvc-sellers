"""No published page cites the platform's private code.

Sellers can read ``unitysvc-core`` and this repository, but not the platform's
backend or frontend, so a published page names neither: a rule only the upload
applies is written "checked at upload". Core and sellers citations name a file
and a function, never a line number, which goes stale with every release.
Every file under ``docs/`` that ``mkdocs build`` publishes is checked, HTML
comments included, since they ship in the page source.
"""

import re
from pathlib import Path

import pathspec
import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

PRIVATE = re.compile(
    r"backend/|frontend/|\bapp/(?:crud|core|api|workers|services|models)/|lib/pricing\.ts"
    r"|\.py:\d+|`:\d+`"
)
TEXT = {".md", ".yaml", ".yml", ".toml", ".json", ".py", ".sh", ".js", ".ts", ".txt", ".j2", ".html", ".css"}


def _excluded() -> pathspec.PathSpec:
    """The ``exclude_docs`` patterns of ``mkdocs.yml``, plus mkdocs's own (dot files)."""
    config = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    match = re.search(r"^exclude_docs: \|\n((?:  .*\n)+)", config, re.M)
    assert match, "mkdocs.yml has no exclude_docs block"
    patterns = [line.strip() for line in match[1].splitlines() if line.strip()]
    return pathspec.GitIgnoreSpec.from_lines([".*", *patterns])


def published_files() -> list[Path]:
    excluded = _excluded()
    return sorted(
        path
        for path in DOCS.rglob("*")
        if path.is_file() and path.suffix in TEXT and not excluded.match_file(path.relative_to(DOCS).as_posix())
    )


def test_the_scan_sees_the_reference_pages_and_skips_the_excluded():
    names = {path.relative_to(DOCS).as_posix() for path in published_files()}
    assert "reference/channels.md" in names
    assert "reference/migrating-core-030.md" in names
    assert not any(name.startswith(("dev-notes/", "superpowers/")) for name in names)
    assert "element-map.yaml" not in names


@pytest.mark.parametrize("path", published_files(), ids=lambda p: p.relative_to(DOCS).as_posix())
def test_no_private_code_citations(path: Path):
    hits = [
        f"{number}: {line.strip()}"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if PRIVATE.search(line)
    ]
    assert hits == [], "say 'checked at upload', and cite core by file and function only"
