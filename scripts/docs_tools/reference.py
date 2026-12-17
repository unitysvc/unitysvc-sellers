"""Field tables of the reference pages, generated from the ``unitysvc-core`` models.

A reference page holds one block per model::

    <!-- fields:HttpServer -->
    ...generated table...
    <!-- /fields -->

and the text around the blocks is written by hand. A model named in another
model's table links to the heading of its own block, so the heading before each
block is the model's class name (``### HttpServer``). Regenerate the tables
with::

    python scripts/docs_tools/reference.py          # rewrite
    python scripts/docs_tools/reference.py --check  # exit 1 if a table is stale

The tables describe one release of ``unitysvc-core``, ``CORE_VERSION``, which
the pages state wherever they write ``<!-- core-version -->...<!-- /core-version -->``.
It is the only place the version is written: the script refuses to run against
any other installed release, the tests that compare the tables with the models
skip, and the docs CI job installs exactly this release. To move to a new
release, change ``CORE_VERSION``, install it, and rerun the script.
"""

from __future__ import annotations

import enum
import importlib.metadata
import re
import sys
import types
import typing
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, EmailStr, HttpUrl, RootModel
from pydantic_core import PydanticUndefined
from unitysvc_core.models.listing_v1 import ListingV1
from unitysvc_core.models.offering_v1 import OfferingV1
from unitysvc_core.models.promotion_data import PromotionV1
from unitysvc_core.models.provider_v1 import ProviderV1
from unitysvc_core.models.service_group_data import ServiceGroupV1

# The unitysvc-core release the reference pages describe. The docs CI job reads
# it from this line, so keep it a plain string literal.
CORE_VERSION = "0.3.28"

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
REFERENCE = DOCS / "reference"

# The files a seller writes, one model each. Every model reachable from their
# fields is a spec model too, and has one table.
FILE_MODELS: tuple[type[BaseModel], ...] = (ProviderV1, OfferingV1, ListingV1, ServiceGroupV1, PromotionV1)

_VERSION = re.compile(r"(<!-- core-version -->)[^<]*(<!-- /core-version -->)")
_BLOCK = re.compile(r"(<!-- fields:(?P<name>\w+) -->\n)(?P<body>.*?)(<!-- /fields -->)", re.DOTALL)
# A union of more models than this is named by count, with a link to its page.
_MAX_LISTED = 4


# --- Which models -----------------------------------------------------------


def _models_in(annotation: Any) -> Iterator[type[BaseModel]]:
    """The models an annotation names, at any depth (a ``RootModel``'s content too)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if issubclass(annotation, RootModel):
            yield from _models_in(annotation.model_fields["root"].annotation)
        else:
            yield annotation
        return
    for arg in typing.get_args(annotation):
        yield from _models_in(arg)


def spec_models() -> list[type[BaseModel]]:
    """Every model a seller writes: the file models and the models their fields name."""
    found: list[type[BaseModel]] = []

    def visit(model: type[BaseModel]) -> None:
        if model in found:
            return
        found.append(model)
        for info in model.model_fields.values():
            for inner in _models_in(info.annotation):
                visit(inner)

    for model in FILE_MODELS:
        visit(model)
    return found


# --- One table --------------------------------------------------------------

_SCALARS: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    datetime: "date-time",
    HttpUrl: "URL",
    EmailStr: "email",
    Any: "any",
}


def _code(value: Any) -> str:
    if isinstance(value, bool):
        return "`true`" if value else "`false`"
    if isinstance(value, enum.Enum):
        value = value.value
    return f"`{value}`"


def _model_link(model: type[BaseModel], links: Mapping[str, str]) -> str:
    target = links.get(model.__name__)
    return f"[{model.__name__}]({target})" if target else f"`{model.__name__}`"


def _type(annotation: Any, links: Mapping[str, str]) -> str:
    """How a field's annotation reads in the Type column."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Annotated:
        return _type(args[0], links)
    if origin in (typing.Union, types.UnionType):
        members = [a for a in args if a is not type(None)]
        models = [m for a in members for m in _models_in(a)]
        if len(models) > _MAX_LISTED and len(models) == len(members):
            pages = {links.get(m.__name__, "").split("#", 1)[0] for m in models}
            page = pages.pop() if len(pages) == 1 else ""
            where = f", see [{page.removesuffix('.md') or 'below'}]({page or '#'})" if page else " below"
            return f"one of {len(models)} types{where}"
        literals = [v for a in members if typing.get_origin(a) is typing.Literal for v in typing.get_args(a)]
        others = [a for a in members if typing.get_origin(a) is not typing.Literal]
        parts = ["one of " + ", ".join(_code(v) for v in literals)] if literals else []
        parts += [_type(a, links) for a in others]
        return " or ".join(dict.fromkeys(parts))
    if origin is typing.Literal:
        return "one of " + ", ".join(_code(v) for v in args) if len(args) > 1 else _code(args[0])
    if origin is list:
        return f"list of {_type(args[0], links)}" if args else "list"
    if origin is dict:
        return f"object of {_type(args[1], links)}" if args and args[1] is not Any else "object"
    if isinstance(annotation, type):
        if issubclass(annotation, enum.Enum):
            return "one of " + ", ".join(_code(m) for m in annotation)
        if issubclass(annotation, RootModel):
            return _type(annotation.model_fields["root"].annotation, links)
        if issubclass(annotation, BaseModel):
            return _model_link(annotation, links)
    return _SCALARS.get(annotation, getattr(annotation, "__name__", str(annotation)))


def _default(info: Any) -> str:
    if info.is_required():
        return ""
    if info.default_factory is not None:
        value = info.default_factory()
        if isinstance(value, RootModel):
            value = value.root
        return "`{}`" if isinstance(value, dict) else "`[]`" if isinstance(value, list) else _code(value)
    if info.default is None or info.default is PydanticUndefined:
        return ""
    return _code(info.default)


def _cell(text: str | None) -> str:
    """Description text as one table cell: one line, no pipes, no stray HTML or emphasis."""
    if not text:
        return ""
    parts = re.split(r"(`+[^`]*`+)", " ".join(text.split()))
    for index in range(0, len(parts), 2):  # outside code spans
        parts[index] = parts[index].replace("<", "&lt;").replace(">", "&gt;").replace("*", r"\*").replace("|", r"\|")
    return "".join(parts)


def render_fields(model: type[BaseModel], links: Mapping[str, str] | None = None) -> str:
    """The Field | Type | Required | Default | Description table of ``model``.

    ``links`` maps a model's class name to where its table is, for the models
    its fields name; without it they are named only.
    """
    links = links or {}
    rows = ["| Field | Type | Required | Default | Description |", "|---|---|---|---|---|"]
    for name, info in model.model_fields.items():
        rows.append(
            f"| `{info.alias or name}` | {_cell(_type(info.annotation, links))} | "
            f"{'yes' if info.is_required() else ''} | {_default(info)} | {_cell(info.description)} |"
        )
    return "\n".join(rows) + "\n"


# --- The pages --------------------------------------------------------------


def _pages(docs: Path) -> list[Path]:
    return sorted((docs / "reference").glob("*.md"))


def blocks(docs: Path) -> dict[str, list[Path]]:
    """Each model name in a ``fields`` block, with the pages that hold one for it."""
    found: dict[str, list[Path]] = {}
    for page in _pages(docs):
        for match in _BLOCK.finditer(page.read_text(encoding="utf-8")):
            found.setdefault(match["name"], []).append(page)
    return found


def sync_reference(docs: Path, *, check: bool) -> list[Path]:
    """Fill every ``fields`` block under ``docs/reference/`` from the models.

    Returns the pages that were rewritten, or with ``check`` that would be,
    without writing them. A block naming a model that is not a spec model is
    an error.
    """
    models = {model.__name__: model for model in spec_models()}
    where = blocks(docs)
    if unknown := sorted(set(where) - set(models)):
        raise ValueError(f"fields blocks name models that are not spec models: {unknown}")
    stale: list[Path] = []
    for page in _pages(docs):
        links = {name: (p[0].name if p[0] != page else "") + f"#{name.lower()}" for name, p in where.items()}
        text = page.read_text(encoding="utf-8")
        new = _BLOCK.sub(lambda m, links=links: m[1] + render_fields(models[m["name"]], links) + m[4], text)
        new = _VERSION.sub(lambda m: m[1] + CORE_VERSION + m[2], new)
        if new != text:
            stale.append(page)
            if not check:
                page.write_text(new, encoding="utf-8")
    return stale


def installed_core_version() -> str:
    """The installed ``unitysvc-core`` release (the package has no ``__version__``)."""
    return importlib.metadata.version("unitysvc-core")


def installed_core_is_described() -> bool:
    """Whether the installed ``unitysvc-core`` is the release the pages describe."""
    return installed_core_version() == CORE_VERSION


def main(argv: list[str]) -> int:
    check = argv == ["--check"]
    if argv and not check:
        print("usage: reference.py [--check]", file=sys.stderr)
        return 2
    if not installed_core_is_described():
        print(
            f"unitysvc-core {installed_core_version()} is installed, but the reference pages describe "
            f"{CORE_VERSION} (CORE_VERSION in {Path(__file__).name}). Install that release, or change "
            "CORE_VERSION to move the pages to the installed one.",
            file=sys.stderr,
        )
        return 2
    stale = sync_reference(DOCS, check=check)
    for page in stale:
        print(f"{'stale' if check else 'wrote'}: {page.relative_to(ROOT)}")
    return 1 if check and stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
