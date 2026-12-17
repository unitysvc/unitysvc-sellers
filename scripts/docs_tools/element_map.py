"""The element map: which spec elements each service pattern needs.

``docs/element-map.yaml`` holds the data; ``docs/choose/element-map.md`` is
rendered from it. ``tests/test_docs_element_map.py`` proves each cell against
the code by editing a copy of the pattern's example. Regenerate the page with::

    python scripts/docs_tools/element_map.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import unitysvc_core
import yaml
from unitysvc_core.validator import DataValidator

from unitysvc_sellers.specs_layout import find_service_folders, resolve_specs_root, validate_service_folder

try:  # run as a script, ``scripts/`` is not on the path
    from docs_tools.publish_rules import publish_errors
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from docs_tools.publish_rules import publish_errors

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
YAML_FILE = DOCS / "element-map.yaml"
PAGE = DOCS / "choose" / "element-map.md"

_EXAMPLES = DOCS / "examples"
# One column per pattern, in page order; ``t2_customer_key`` is a variant of T2.
EXAMPLES: dict[str, Path] = {
    "t1": _EXAMPLES / "external-listing/specs/acme/notes-app",
    "t2": _EXAMPLES / "metered-gateway/specs/acme/chat-api",
    "t2_customer_key": _EXAMPLES / "metered-gateway/specs/acme/chat-api-byok",
    "t3": _EXAMPLES / "per-customer-gateway/specs/acme/file-drop",
    "t4": _EXAMPLES / "hosted-app/specs/acme/web-app",
    "t5": _EXAMPLES / "me-services-app/specs/acme/digest",
    "t6": _EXAMPLES / "billed-app/specs/acme/reports",
    "t7": _EXAMPLES / "human-services/specs/acme/consulting",
}
COLUMNS = tuple(EXAMPLES)
STATES = ("required", "typical", "optional", "not_allowed")
FILES = ("provider", "offering", "listing")
# ``channel.<field>`` is a field of the offering's one channel.
CHANNEL = ("upstream_access_config", "default")


@dataclass(frozen=True)
class Cell:
    """One element in one pattern. See the comment at the top of ``element-map.yaml``."""

    state: str
    source: str
    probe: Any = None
    error: str | None = None
    publish_only: bool = False
    context: dict[str, Any] = field(default_factory=dict)
    note: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class Element:
    path: str
    reference: str
    cells: dict[str, Cell]

    @property
    def file(self) -> str:
        kind = self.path.split(".", 1)[0]
        return "offering" if kind == "channel" else kind


@dataclass(frozen=True)
class Pattern:
    column: str
    label: str
    name: str
    features: str
    note: str | None = None


@dataclass(frozen=True)
class ElementMap:
    patterns: list[Pattern]
    elements: list[Element] = field(default_factory=list)


def load_map(path: Path = YAML_FILE) -> ElementMap:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    patterns = [Pattern(**p) for p in data["patterns"]]
    elements = []
    for raw in data["elements"]:
        # A cell without its own probe uses the element's.
        cells = {column: Cell(**{"probe": raw.get("probe"), **cell}) for column, cell in raw["cells"].items()}
        if set(cells) != set(COLUMNS):
            raise ValueError(f"{raw['path']}: needs a cell for each of {', '.join(COLUMNS)}")
        for column, cell in cells.items():
            where = f"{raw['path']} {column}"
            if cell.state not in STATES:
                raise ValueError(f"{where}: unknown state {cell.state!r}")
            if cell.state in ("required", "not_allowed") and not cell.error:
                raise ValueError(f"{where}: a {cell.state} cell names the error it expects")
            if cell.state == "not_allowed" and cell.probe is None:
                raise ValueError(f"{where}: a not_allowed cell needs a probe")
        elements.append(Element(path=raw["path"], reference=raw["reference"], cells=cells))
    if [p.column for p in patterns] != list(COLUMNS):
        raise ValueError(f"patterns must be in column order: {', '.join(COLUMNS)}")
    return ElementMap(patterns=patterns, elements=elements)


# --- Editing a copy of an example -------------------------------------------


def copy_example(service_folder: Path, tmp_path: Path) -> Path:
    """Copy one service folder into a fresh repo under ``tmp_path``, its TOML files as JSON.

    Returns the repo root. JSON lets a test edit the data without a TOML writer;
    ``$doc_preset`` sentinels are kept, so validation expands them as before.
    """
    folder = tmp_path / "specs" / service_folder.parent.name / service_folder.name
    shutil.copytree(service_folder, folder)
    for toml in folder.glob("*.toml"):
        data = tomllib.loads(toml.read_text(encoding="utf-8"))
        toml.with_suffix(".json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        toml.unlink()
    return tmp_path


def _target(repo: Path, path: str) -> tuple[Path, list[str]]:
    """The JSON file an element lives in and the keys inside it."""
    (folder,) = find_service_folders(resolve_specs_root(repo))
    kind, rest = path.split(".", 1)
    if kind == "channel":
        return folder / "offering.json", [*CHANNEL, rest]
    return folder / f"{kind}.json", [rest]


def set_path(repo: Path, path: str, value: Any) -> None:
    file, keys = _target(repo, path)
    data = json.loads(file.read_text(encoding="utf-8"))
    node = data
    for key in keys[:-1]:
        node = node.setdefault(key, {})
    node[keys[-1]] = value
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def remove_path(repo: Path, path: str) -> None:
    """Delete the element; a no-op when it is absent."""
    file, keys = _target(repo, path)
    data = json.loads(file.read_text(encoding="utf-8"))
    node = data
    for key in keys[:-1]:
        node = node.get(key) if isinstance(node, dict) else None
    if isinstance(node, dict):
        node.pop(keys[-1], None)
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def has_path(repo: Path, path: str) -> bool:
    file, keys = _target(repo, path)
    node: Any = json.loads(file.read_text(encoding="utf-8"))
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return True


def validate_errors(repo: Path) -> list[str]:
    """What ``usvc seller specs validate`` reports for the repo's service folders."""
    root = resolve_specs_root(repo)
    validator = DataValidator(root, Path(unitysvc_core.__file__).parent / "schema")
    return [e for folder in find_service_folders(root) for e in validate_service_folder(validator, root, folder)]


def errors(repo: Path) -> list[str]:
    """Why the repo would not publish: ``specs validate`` failures plus ``publish_errors``."""
    return validate_errors(repo) + publish_errors(repo)


# --- The page ---------------------------------------------------------------

_LABELS = {"required": "required", "typical": "typical", "optional": "optional", "not_allowed": "not allowed"}


def _reference(target: str, docs_dir: Path) -> str:
    """A link when the reference page exists, else its name as plain text."""
    page = target.split("#", 1)[0]
    if (docs_dir / page).is_file():
        return f"[{target}](../{target})"
    return f"`{target}`"


def render(element_map: ElementMap, docs_dir: Path = DOCS) -> str:
    out = [
        "<!-- Generated from docs/element-map.yaml by scripts/docs_tools/element_map.py; do not edit. -->",
        "",
        "# Element map",
        "",
        "Which file each spec element goes in, and whether each service pattern needs it.",
        "",
        "## Patterns",
        "",
        "The patterns are typical ways of using the platform's features, not types the spec declares.",
        "",
        "| | Pattern | Features used |",
        "|---|---|---|",
    ]
    out += [f"| {p.label} | {p.name} | {p.features} |" for p in element_map.patterns]
    out += [
        "",
        "## Elements",
        "",
        "- **required**: a service of this pattern is not published without it.",
        "- **typical**: the pattern's example sets it, but nothing refuses a service without it.",
        "- **optional**: allowed, not needed.",
        "- **not allowed**: a service of this pattern that sets it is refused.",
        "- **not used**: allowed, but the pattern does without it; the note says what adding it changes.",
        "- **(publish)**: `usvc seller specs validate` passes; upload or submit refuses.",
        "",
        "`channel.<field>` is a field of one channel, in the offering's `upstream_access_config`.",
        "A spec that passes `usvc seller specs validate` and fits this map may still be refused on upload,",
        "for example by rules that need platform data.",
        "",
    ]
    notes: list[str] = []

    def marker(note: str | None) -> str:
        if not note:
            return ""
        if note not in notes:
            notes.append(note)
        return f" ({notes.index(note) + 1})"

    headers = [p.label + marker(p.note) for p in element_map.patterns]
    out.append("| Element | File | " + " | ".join(headers) + " | Reference |")
    out.append("|---|---|" + "---|" * len(COLUMNS) + "---|")
    for element in element_map.elements:
        cells = []
        for column in COLUMNS:
            cell = element.cells[column]
            text = (cell.label or _LABELS[cell.state]) + (" (publish)" if cell.publish_only else "")
            cells.append(text + marker(cell.note))
        reference = _reference(element.reference, docs_dir)
        out.append(f"| `{element.path}` | {element.file} | " + " | ".join(cells) + f" | {reference} |")
    if notes:
        out += ["", "Notes:", ""]
        out += [f"{i}. {note}" for i, note in enumerate(notes, 1)]
    return "\n".join(out) + "\n"


def main() -> int:
    PAGE.parent.mkdir(parents=True, exist_ok=True)
    PAGE.write_text(render(load_map(YAML_FILE)), encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
