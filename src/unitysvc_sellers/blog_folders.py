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

from .since import _git, merge_base

POST_FILE = "post.json"
CONTENT_FILE = "content.md"
BLOGS_DIR = "blogs"

_ALLOWED_KEYS = frozenset(("title", "slug", "excerpt", "tags", "banner"))
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# ``![alt](path)``, ``[text](path)`` and ``<img src="path">``.
# The path of ``![alt](path "title")``, ``[text](<path>)`` and ``<img src="path">``, without what follows it,
# so a title is never part of the path. The one parser for validation and for upload.
_REFERENCE = re.compile(r"""(?P<lead>!?\[[^\]]*\]\(\s*<?|\bsrc=["'])(?P<ref>[^)\s>"']+)""")
_CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]*`", re.MULTILINE | re.DOTALL)
# Not a file beside the post: a URL (any scheme), a protocol-relative or site-root link, an anchor, a placeholder.
_NOT_A_FILE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:|//|[#/$]")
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


def _map_references(content: str, change: Callable[[str], str | None]) -> str:
    """``content`` with every reference outside code replaced by ``change(ref)`` (None keeps it)."""

    def prose(chunk: str) -> str:
        return _REFERENCE.sub(lambda m: m["lead"] + (change(m["ref"]) or m["ref"]), chunk)

    out, last = [], 0
    for code in _CODE.finditer(content):
        out += [prose(content[last : code.start()]), code.group()]
        last = code.end()
    out.append(prose(content[last:]))
    return "".join(out)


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


def load_post(folder: Path) -> BlogPostSource:
    """Read and check one post folder; problems are collected in ``errors``."""
    source = BlogPostSource(folder=folder)
    errors = source.errors

    try:
        post = json.loads((folder / POST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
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

    try:
        source.content = (folder / CONTENT_FILE).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        errors.append(f"{CONTENT_FILE} cannot be read: {exc}")
    else:
        if not source.content.strip():
            errors.append(f"{CONTENT_FILE} is empty")
        if len(source.content) > 200_000:
            errors.append(f"{CONTENT_FILE} is longer than 200000 characters")
        errors.extend(referenced_assets(folder, source.content)[1])

    source.banner = _check_banner(folder, post.get("banner"), errors)
    return source
