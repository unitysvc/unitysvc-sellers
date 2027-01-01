"""Write what ``specs expand`` rendered, without silently replacing anything.

A destination that already holds the same content is left untouched. One that
holds something else is only replaced with ``--force``. Nothing is written
through a symlink, with or without it: the catalog's own directories
(``services/``, ``specs/``, ``expanded/``) may not be links, though the
repository itself may be reached through one, and an ``--output-dir`` named by
the user may be one.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ExpandError(ValueError):
    """An expansion that cannot be written. Nothing was changed."""


@dataclass
class Plan:
    #: ``(rendered file, destination)`` of the files to create or replace.
    writes: list[tuple[Path, Path]] = field(default_factory=list)
    #: What exists and would be replaced or removed, which needs ``force``.
    conflicts: list[Path] = field(default_factory=list)

    def check(self, *, force: bool) -> None:
        if self.conflicts and not force:
            listed = "\n  ".join(str(path) for path in self.conflicts)
            raise ExpandError(
                f"nothing was changed; this would overwrite or remove:\n  {listed}\nPass --force to do so."
            )


def rendered_files(built: Path) -> list[str]:
    return sorted(p.relative_to(built).as_posix() for p in built.rglob("*") if p.is_file())


def _without_time(path: Path) -> Any:
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    return {k: v for k, v in data.items() if k != "time_created"} if isinstance(data, dict) else None


def same_content(new: Path, old: Path) -> bool:
    """Whether *old* already holds *new*. A spec file that differs only in ``time_created`` does:
    the time it has is kept."""
    if not old.is_file():
        return False
    if new.read_bytes() == old.read_bytes():
        return True
    if new.suffix != ".json":
        return False
    data = _without_time(new)
    return data is not None and data == _without_time(old)


def refuse_linked_catalog_dir(directory: Path) -> None:
    """Refuse a ``specs/`` or ``expanded/`` that is a link, or is in a linked ``services/``."""
    directory = Path(os.path.abspath(directory))
    services = [directory.parent] if directory.parent.name == "services" else []
    for path in (directory, *services):
        if path.is_symlink():
            raise ExpandError(f"{path} is a symlink; nothing was changed.")


def refuse_symlinks(root: Path, path: Path) -> None:
    """Refuse a destination that leaves *root*, or is reached through a symlinked directory below it."""
    root, path = Path(os.path.abspath(root)), Path(os.path.abspath(path))
    if not path.is_relative_to(root):
        raise ExpandError(f"{path} is outside {root}; nothing was changed.")
    for parent in path.parents:
        if parent == root:
            return
        if parent.is_symlink():
            raise ExpandError(f"{path} is reached through a symlinked directory; nothing was changed.")


def plan_writes(built: Path, folder: Path, root: Path) -> Plan:
    """What writing the files of *built* into *folder*, which is at or below *root*, would do."""
    plan = Plan()
    root, folder = Path(os.path.abspath(root)), Path(os.path.abspath(folder))
    if folder != root and folder.is_symlink():
        raise ExpandError(f"{folder} is a symlink; nothing was changed.")
    for rel in rendered_files(built):
        source, dest = built / rel, folder / rel
        refuse_symlinks(root, dest)
        # A file where a directory is needed.
        in_the_way = [p for p in dest.parents if p.is_relative_to(root) and p.is_file()]
        if dest.is_dir() and not dest.is_symlink():
            raise ExpandError(f"{dest} is a directory, where a file is to be written; nothing was changed.")
        if same_content(source, dest):
            continue
        plan.writes.append((source, dest))
        for path in [*in_the_way, *([dest] if dest.exists() or dest.is_symlink() else [])]:
            if path not in plan.conflicts:
                plan.conflicts.append(path)
    return plan


def apply(plan: Plan, staging_parent: Path, *, remove: list[Path] | None = None) -> None:
    """Carry out *plan* and remove *remove*; on any failure, put everything back.

    What is replaced or removed is moved, not deleted, into a hidden directory
    of *staging_parent* (or the nearest directory above it) until all of it has succeeded.
    """
    created_dirs: list[Path] = []

    def make_dirs(path: Path) -> None:
        missing = [p for p in (path, *path.parents) if not p.exists()]
        for directory in reversed(missing):
            directory.mkdir()
            created_dirs.append(directory)

    moved: list[tuple[Path, Path]] = []  # (where it was, where it is kept)
    written: list[Path] = []
    staging: Path | None = None
    try:
        base = next(p for p in (staging_parent, *staging_parent.parents) if p.is_dir())
        staging = Path(tempfile.mkdtemp(prefix=".expand-", dir=base))
        for path in dict.fromkeys([*plan.conflicts, *(remove or [])]):
            if path.exists() or path.is_symlink():
                kept = staging / str(len(moved))
                os.rename(path, kept)
                moved.append((path, kept))
        for source, dest in plan.writes:
            make_dirs(dest.parent)
            written.append(dest)
            shutil.copy(source, dest)
    except BaseException as error:
        _roll_back(error, written, created_dirs, moved, staging)
        raise
    shutil.rmtree(staging, ignore_errors=True)


def _roll_back(
    error: BaseException,
    written: list[Path],
    created_dirs: list[Path],
    moved: list[tuple[Path, Path]],
    staging: Path | None,
) -> None:
    """Undo a failed :func:`apply`. It raises nothing, so that *error* is what is reported."""
    # What is new goes first: a new directory may stand where an original file was.
    for dest in written:
        with contextlib.suppress(OSError):
            dest.unlink()
    for directory in reversed(created_dirs):
        with contextlib.suppress(OSError):
            directory.rmdir()
    stranded: list[str] = []
    for path, kept in reversed(moved):
        try:
            os.rename(kept, path)
        except OSError as exc:
            stranded.append(f"could not restore {path} ({exc}); it is at {kept}")
    if stranded:
        for note in stranded:
            error.add_note(note)
    elif staging is not None:
        shutil.rmtree(staging, ignore_errors=True)


def write_expansion(built: Path, folder: Path, root: Path, *, force: bool) -> None:
    """Write an inspection render into *folder*; other files there are left alone."""
    plan = plan_writes(built, folder, root)
    plan.check(force=force)
    apply(plan, folder)


def free_name(folder: Path, source: Path) -> str:
    """The name to copy *source* into *folder* as, which no other content there has."""
    stem, dot, suffix = source.name.partition(".")
    name, number = source.name, 1
    while (folder / name).exists() and (folder / name).read_bytes() != source.read_bytes():
        number += 1
        name = f"{stem}-{number}{dot}{suffix}"
    return name
