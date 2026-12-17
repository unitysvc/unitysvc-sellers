"""The JSON copies of the example specs, and the labels in their TOML.

``docs/examples/<recipe>/specs/`` is written by hand;
``docs/examples/<recipe>/json/specs/`` is generated from it. Regenerate with::

    python scripts/docs_tools/examples.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from unitysvc_sellers.utils import dump_canonical_json

try:  # run as a script, ``scripts/`` is not on the path
    from docs_tools.element_map import CHANNEL, DOCS, ROOT, ElementMap
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from docs_tools.element_map import CHANNEL, DOCS, ROOT, ElementMap

EXAMPLES_ROOT = DOCS / "examples"

# --- JSON copies ------------------------------------------------------------


def _json_files(specs: Path) -> dict[Path, bytes]:
    """What the JSON copy of a ``specs/`` tree holds, by path inside it."""
    files: dict[Path, bytes] = {}
    for source in specs.rglob("*"):
        path = source.relative_to(specs)
        if not source.is_file() or _ignored(path):
            continue
        if source.suffix == ".toml":
            data = tomllib.loads(source.read_text(encoding="utf-8"))
            files[path.with_suffix(".json")] = dump_canonical_json(data).encode("utf-8")
        else:
            files[path] = source.read_bytes()
    return files


def _ignored(path: Path) -> bool:
    return any(part.startswith(".") or part == "__pycache__" for part in path.parts)


def sync_json(examples_root: Path, *, check: bool) -> list[Path]:
    """Bring every ``<recipe>/json/specs`` in line with ``<recipe>/specs``.

    Returns the files rewritten or removed, or with ``check`` those that would be.
    A recipe with no TOML spec has nothing to convert and is left alone.
    """
    changed: list[Path] = []
    for recipe in sorted(p for p in examples_root.iterdir() if p.is_dir()):
        specs = recipe / "specs"
        if not any(specs.rglob("*.toml")):
            continue
        out = recipe / "json" / "specs"
        wanted = {out / path: content for path, content in _json_files(specs).items()}
        present = {p for p in out.rglob("*") if p.is_file() and not _ignored(p.relative_to(out))}
        for target in sorted(present | set(wanted)):
            content = wanted.get(target)
            if content is not None and target in present and target.read_bytes() == content:
                continue
            changed.append(target)
            if check:
                continue
            if content is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
    return changed


# --- Labels -----------------------------------------------------------------

_LABEL = re.compile(r"\s# (required|typical|optional)(?: \(\d+\))?\s*$")
# A bare or quoted TOML key, possibly dotted, before ``=``.
_KEY = re.compile(r"""^\s*((?:"[^"]*"|'[^']*'|[A-Za-z0-9_.\- ])+?)\s*=""")


def _keys(snippet: str) -> list[str]:
    """The key path a table header, or ``key = 0``, spells out."""
    node: Any = tomllib.loads(snippet)
    keys: list[str] = []
    while node:
        if isinstance(node, list):
            node = node[0]
            continue
        if not isinstance(node, dict):
            break
        ((key, node),) = node.items()
        keys.append(key)
    return keys


def _toml_lines(text: str) -> Iterator[tuple[int, str, list[str], bool]]:
    """Each table and key line: ``(number, line, key path, is a table header)``."""
    table: list[str] = []
    value = ""  # an unfinished multi-line value
    for number, line in enumerate(text.splitlines(), 1):
        if value:
            value += "\n" + line
        elif line.lstrip().startswith("["):
            table = _keys(line)
            yield number, line, table, True
            continue
        elif match := _KEY.match(line):
            yield number, line, table + _keys(f"{match[1]} = 0"), False
            value = line
        else:
            continue
        try:
            tomllib.loads(value)
            value = ""
        except tomllib.TOMLDecodeError:
            pass


def _element_path(kind: str, keys: list[str]) -> str:
    """The element map's name for a key of ``<kind>.toml``."""
    if kind == "offering" and len(keys) > len(CHANNEL) and tuple(keys[: len(CHANNEL)]) == CHANNEL:
        return "channel." + ".".join(keys[len(CHANNEL) :])
    return ".".join([kind, *keys])


def _labelled_lines(kind: str, text: str, rows: set[str]) -> Iterator[tuple[int, str, str | None]]:
    """Each table and key line with the map row it must be labelled from, if any.

    A line that names a row takes it. An element written only as sub-tables
    (``[documents."x"]``) has no such line, so its first table header takes it.
    Of an array of tables only the first block is labelled: the map says the
    array is needed, not each of its entries.
    """
    lines = list(_toml_lines(text))
    seen = {_element_path(kind, keys) for _, _, keys, _ in lines} & rows
    arrays: set[str] = set()
    for number, line, keys, header in lines:
        path = _element_path(kind, keys)
        if header and line.lstrip().startswith("[["):
            if path in arrays:
                yield number, line, None
                continue
            arrays.add(path)
        if path in rows:
            yield number, line, path
            continue
        row = None
        if header:
            for end in range(len(keys), 0, -1):
                parent = _element_path(kind, keys[:end])
                if parent in rows:
                    if parent not in seen:
                        seen.add(parent)
                        row = parent
                    break
        yield number, line, row


def label_errors(folder: Path, column: str, element_map: ElementMap) -> list[str]:
    """Where the labels of a service folder's TOML differ from the map's ``column``."""
    states = {e.path: e.cells[column].state for e in element_map.elements}
    errors: list[str] = []
    for toml in sorted(folder.glob("*.toml")):
        for number, line, row in _labelled_lines(toml.stem, toml.read_text(encoding="utf-8"), set(states)):
            match = _LABEL.search(line)
            found = match[1] if match else None
            where = f"{toml.name}:{number}"
            if row is None:
                if found:
                    errors.append(f"{where}: labelled {found}, but the line takes no label (no map row)")
            elif found != states[row]:
                errors.append(f"{where}: {row} is {states[row]} in {column}, labelled {found or 'nothing'}")
    return errors


def main() -> int:
    for path in sync_json(EXAMPLES_ROOT, check=False):
        print(f"updated {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
