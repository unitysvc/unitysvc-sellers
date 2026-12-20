"""Blog post folders: ``blogs/<slug>/post.json`` with ``content.md``.

The checks mirror what the backend refuses, plus what only the repository can
know: the folder is named by the slug and every referenced file exists. A post
is found on the server by its slug, which cannot change once it is created.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .since import _git, merge_base

POST_FILE = "post.json"
CONTENT_FILE = "content.md"
BLOGS_DIR = "blogs"

_ALLOWED_KEYS = frozenset(("title", "slug", "excerpt", "tags", "banner"))
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# ``![alt](path)``, ``[text](path)`` and ``<img src="path">``.
_REFERENCE = re.compile(r"""!?\[[^\]]*\]\(\s*<?([^)\s>]+)|\bsrc=["']([^"']+)["']""")
_FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")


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


def _missing_references(content: str, folder: Path) -> list[str]:
    prose = _INLINE_CODE.sub("", _FENCE.sub("", content))
    missing = []
    for match in _REFERENCE.finditer(prose):
        ref = match.group(1) or match.group(2)
        # URLs, placeholders, anchors and site links are not files beside the post.
        if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:|[#/$]", ref):
            continue
        if not (folder / ref).exists():
            missing.append(ref)
    return missing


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
        for ref in _missing_references(source.content, folder):
            errors.append(f"{CONTENT_FILE} references a missing file: {ref}")

    source.banner = _check_banner(folder, post.get("banner"), errors)
    return source
