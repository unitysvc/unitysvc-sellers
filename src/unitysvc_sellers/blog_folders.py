"""Blog post folders: ``blogs/<slug>/post.json`` with ``content.md``.

The checks mirror what the backend refuses, plus what only the repository can
know: the folder is named by the slug and every referenced file exists. A post
is found on the server by its slug, which cannot change once it is created.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import mistune
from mistune.helpers import parse_link_href

from .since import _git, merge_base

POST_FILE = "post.json"
CONTENT_FILE = "content.md"
BLOGS_DIR = "blogs"

_ALLOWED_KEYS = frozenset(("title", "slug", "excerpt", "tags", "banner"))
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# Where a Markdown destination can start: after ``](`` of an inline link or image, after the label of a reference
# definition, and in the ``src`` of an ``<img>``. Each is read with mistune's own href parser, never a pattern of ours
# (angle brackets, balanced parentheses, escapes). Whether it is a reference at all is mistune's call too: see
# `_live_markers`.
_LINK_OPEN = re.compile(r"\]\(")
_DEFINITION = re.compile(r"^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*\n?[ \t]*", re.MULTILINE)
_HTML_SRC = re.compile(r"""\bsrc=["']""")
_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
_MARKER = re.compile(r"usvcref(\d+)x")
# Not a file beside the post: a URL (any scheme), a protocol-relative or site-root link, an anchor, a query-only link
# such as the platform topic link ``?topic=wallet``, a placeholder.
_NOT_A_FILE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:|//|[#/$?]")
_WINDOWS_ABSOLUTE = re.compile(r"[a-zA-Z]:[\\/]")


@dataclass
class BlogPostSource:
    """One blog post folder, read from disk and checked."""

    folder: Path
    post: dict[str, Any] = field(default_factory=dict)
    content: str = ""
    #: The declared cover: a local file (resolved) or an https URL.
    banner: Path | str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def slug(self) -> str:
        return str(self.post.get("slug") or self.folder.name)


def find_post_folders(data_path: Path) -> list[Path]:
    """``data_path`` itself if it is a post folder, else every
    ``blogs/<slug>/`` below it, skipping hidden directories."""
    if (data_path / POST_FILE).is_file():
        return [data_path]
    return sorted(
        post_file.parent
        for post_file in data_path.rglob(POST_FILE)
        if post_file.parent.parent.name == BLOGS_DIR
        and not any(part.startswith(".") for part in post_file.relative_to(data_path).parts)
    )


def changed_since(ref: str, sources: list[BlogPostSource], directory: Path) -> list[BlogPostSource]:
    """The posts whose folder changed since ``HEAD`` left ``ref``, counting
    uncommitted and untracked files."""
    root, base = merge_base(ref, directory)
    listed = _git(root, "diff", "--name-only", "-z", "--no-renames", base).split(b"\0")
    listed += _git(root, "ls-files", "-z", "--others", "--exclude-standard").split(b"\0")
    changed = [root.resolve() / name.decode() for name in listed if name]
    return [s for s in sources if any(path.is_relative_to(s.folder.resolve()) for path in changed)]


def _live_markers(tagged: str) -> set[int]:
    """The markers that sit in a link, an image or raw HTML once mistune has read ``tagged``, and not in code.

    Code of every kind (indented, fenced at any indent, in a list or a quote, inline) keeps its text as a
    code token, so what is written inside it is never a reference.
    """
    live: set[int] = set()

    def walk(tokens: list[dict[str, Any]]) -> None:
        for token in tokens:
            kind = token.get("type")
            if kind in ("link", "image"):
                text = str((token.get("attrs") or {}).get("url", ""))
            elif kind in ("inline_html", "block_html"):
                text = str(token.get("raw", ""))
            else:
                text = ""
            live.update(int(number) for number in _MARKER.findall(text))
            children = token.get("children")
            if isinstance(children, list):
                walk(children)

    walk(mistune.create_markdown(renderer=None)(tagged))  # type: ignore[arg-type]
    return live


def _destinations(content: str) -> list[tuple[int, int, str]]:
    """Where each reference sits in ``content``: ``(start, end, path)``, ``path`` unescaped, the span as written."""
    found: list[tuple[int, int, str]] = []

    def destination(pos: int, block: bool = False) -> None:
        while pos < len(content) and content[pos] in " \t\n":
            pos += 1
        href, end = parse_link_href(content, pos, block=block)
        if not href or end is None:
            return
        start = pos + 1 if content[pos] == "<" else pos
        stop = end - 1 if content[pos] == "<" else end
        found.append((start, stop, _ESCAPE.sub(r"\1", href)))

    for opening in _LINK_OPEN.finditer(content):
        destination(opening.end())
    for definition in _DEFINITION.finditer(content):
        destination(definition.end(), block=True)  # inline mode misses one that ends the file (mistune 3.0)
    for attribute in _HTML_SRC.finditer(content):
        stop = content.find(content[attribute.end() - 1], attribute.end())
        if stop > attribute.end():
            found.append((attribute.end(), stop, content[attribute.end() : stop]))

    candidates: list[tuple[int, int, str]] = []
    for span in sorted(found):
        if not candidates or span[0] >= candidates[-1][1]:
            candidates.append(span)
    if not candidates:
        return []
    pieces, last = [], 0
    for number, (start, end, _) in enumerate(candidates):
        pieces += [content[last:start], f"usvcref{number}x"]
        last = end
    pieces.append(content[last:])
    live = _live_markers("".join(pieces))
    return [span for number, span in enumerate(candidates) if number in live]


def _map_references(content: str, change: Callable[[str], str | None]) -> str:
    """``content`` with every reference outside code replaced by ``change(ref)`` (None keeps it).

    Only the destination is replaced: the label, a title and the rest of the line stay as written.
    """
    out, last = [], 0
    for start, end, ref in _destinations(content):
        if start < last:  # inside a destination already handled
            continue
        out += [content[last:start], change(ref) or content[start:end]]
        last = end
    out.append(content[last:])
    return "".join(out)


def escape_destination(text: str) -> str:
    """``text`` safe to place in a Markdown destination: parentheses and backslashes escaped."""
    return re.sub(r"([()\\])", r"\\\1", text)


def reference_suffix(ref: str) -> str:
    """The fragment and query of a reference, which are not part of the file's name."""
    return re.match(r"[^#?]*(.*)", ref, re.DOTALL)[1]  # type: ignore[index]


def _resolve(folder: Path, ref: str) -> tuple[Path | None, str | None]:
    """``(file, None)`` for a local asset, ``(None, None)`` for a link that is not a file, else ``(None, error)``.

    Only files that stay inside ``folder`` once symlinks are followed are assets: nothing else is
    ever read, let alone sent to storage that anyone can read.
    """
    if _WINDOWS_ABSOLUTE.match(ref):
        return None, f"{CONTENT_FILE} references an absolute path: {ref}"
    if _NOT_A_FILE.match(ref):
        return None, None
    path = (folder / unquote(ref[: len(ref) - len(reference_suffix(ref))])).resolve()
    if not path.is_relative_to(folder.resolve()):
        return None, f"{CONTENT_FILE} references a file outside the post folder: {ref}"
    if not path.is_file():
        return None, f"{CONTENT_FILE} references a missing file: {ref}"
    return path, None


def referenced_assets(folder: Path, content: str) -> tuple[dict[str, Path], list[str]]:
    """The local files ``content`` references (by reference as written), and what is wrong with the rest."""
    assets: dict[str, Path] = {}
    errors: list[str] = []

    def visit(ref: str) -> None:
        path, error = _resolve(folder, ref)
        if error and error not in errors:
            errors.append(error)
        if path:
            assets[ref] = path

    _map_references(content, lambda ref: visit(ref))  # type: ignore[func-returns-value]
    return assets, errors


def rewrite_references(content: str, urls: dict[str, str]) -> str:
    """``content`` with each reference in ``urls`` replaced, leaving titles and everything else as written."""
    return _map_references(content, urls.get)


def _check_banner(folder: Path, declared: Any, errors: list[str]) -> Path | str | None:
    if declared is None:
        return None
    if not isinstance(declared, str) or not declared.strip():
        errors.append("banner must be a file name in the post folder or an https URL")
        return None
    if declared.startswith(("http://", "https://")):
        if not declared.startswith("https://"):
            errors.append(f"banner URL must be https: {declared}")
            return None
        return declared
    path = (folder / declared).resolve()
    if not path.is_relative_to(folder.resolve()):
        errors.append(f"banner {declared!r} is outside the post folder")
    elif not path.is_file():
        errors.append(f"banner file not found: {declared}")
    else:
        return path
    return None


def _read_inside(folder: Path, name: str, errors: list[str]) -> str | None:
    """The text of ``folder/name``, if it is a regular file that stays inside ``folder`` once symlinks are followed.

    A symlinked ``content.md`` would otherwise send whatever it points at to the backend as the post.
    """
    try:
        path = (folder / name).resolve(strict=True)
        if not path.is_relative_to(folder.resolve()) or not path.is_file():
            errors.append(f"{name} must be a regular file inside the post folder")
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        errors.append(f"{name} cannot be read: {exc}")
        return None


def load_post(folder: Path) -> BlogPostSource:
    """Read and check one post folder; problems are collected in ``errors``."""
    source = BlogPostSource(folder=folder)
    errors = source.errors

    text = _read_inside(folder, POST_FILE, errors)
    try:
        post = json.loads(text) if text is not None else {}
    except ValueError as exc:
        errors.append(f"{POST_FILE} cannot be read: {exc}")
        post = {}
    if not isinstance(post, dict):
        errors.append(f"{POST_FILE} must hold a JSON object")
        post = {}
    source.post = post

    unknown = sorted(set(post) - _ALLOWED_KEYS)
    if unknown:
        errors.append(f"unknown key(s) in {POST_FILE}: {', '.join(unknown)}")
    title = post.get("title")
    if not isinstance(title, str) or not 5 <= len(title) <= 255:
        errors.append("title is required, 5 to 255 characters")
    slug = post.get("slug")
    if not isinstance(slug, str) or not _SLUG.fullmatch(slug) or not 3 <= len(slug) <= 255:
        errors.append("slug is required: lowercase letters, digits and hyphens, at least 3 characters")
    elif slug != folder.name:
        errors.append(f"slug {slug!r} does not match the folder name {folder.name!r}")
    excerpt = post.get("excerpt")
    if excerpt is not None and (not isinstance(excerpt, str) or len(excerpt) > 500):
        errors.append("excerpt must be a string of at most 500 characters")
    tags = post.get("tags")
    if tags is not None and not (
        isinstance(tags, list) and len(tags) <= 10 and all(isinstance(t, str) and t for t in tags)
    ):
        errors.append("tags must be a list of at most 10 non-empty strings")

    content = _read_inside(folder, CONTENT_FILE, errors)
    if content is not None:
        source.content = content
        if not source.content.strip():
            errors.append(f"{CONTENT_FILE} is empty")
        if len(source.content) > 200_000:
            errors.append(f"{CONTENT_FILE} is longer than 200000 characters")
        errors.extend(referenced_assets(folder, source.content)[1])

    source.banner = _check_banner(folder, post.get("banner"), errors)
    return source
