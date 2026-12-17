"""No published text cites the platform's private code.

Sellers can read ``unitysvc-core`` and this repository, but not the platform's
backend or frontend, so a published page names neither: a rule only the upload
applies is written "checked at upload". Core and sellers citations name a file
and a function, never a line number, which goes stale with every release.
Every file under ``docs/`` that ``mkdocs build`` publishes is checked, HTML
comments included, since they ship in the page source. So are ``README.md`` and
``skills/``, which sellers read on GitHub and PyPI, and the package's
docstrings, which the SDK reference and ``--help`` show.
"""

import ast
import re
from pathlib import Path

import pathspec
import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PACKAGE = ROOT / "src" / "unitysvc_sellers"

PRIVATE = re.compile(
    r"backend/|frontend/|\bapp/(?:crud|core|api|workers|services|models)/|lib/pricing\.ts"
    r"|\.py:\d+|`:\d+`"
    r"|[Cc]elery|run_service_diagnostic|backend PR"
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


def repository_files() -> list[Path]:
    skills = [path for path in (ROOT / "skills").rglob("*") if path.is_file() and path.suffix in TEXT]
    return [ROOT / "README.md", *sorted(skills)]


def package_modules() -> list[Path]:
    return sorted(path for path in PACKAGE.rglob("*.py") if "_generated" not in path.parts)


def docstrings(path: Path) -> list[tuple[int, str]]:
    """Every docstring of a module, attribute docstrings included, with its first line number."""
    return [
        (node.lineno, node.value.value)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    ]


@pytest.mark.parametrize("path", repository_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_no_private_code_citations_in_readme_and_skills(path: Path):
    hits = [
        f"{number}: {line.strip()}"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if PRIVATE.search(line)
    ]
    assert hits == []


@pytest.mark.parametrize("path", package_modules(), ids=lambda p: p.relative_to(PACKAGE).as_posix())
def test_no_private_code_citations_in_docstrings(path: Path):
    hits = [
        f"{start + offset}: {line.strip()}"
        for start, text in docstrings(path)
        for offset, line in enumerate(text.splitlines())
        if PRIVATE.search(line)
    ]
    assert hits == [], "say what the platform does, not which of its code does it"
