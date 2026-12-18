"""The reference pages cover the spec models and the SDK, and their tables are fresh."""

import importlib
import inspect
import re
from pathlib import Path

import pytest
from docs_tools.reference import (
    CORE_VERSION,
    DOCS,
    ROOT,
    blocks,
    installed_core_is_described,
    installed_core_version,
    render_fields,
    spec_models,
    sync_reference,
)
from pydantic import BaseModel, Field

import unitysvc_sellers
from unitysvc_sellers import AsyncClient, Client

SDK_PAGE = DOCS / "sdk" / "reference.md"
WRAPPERS = [
    "unitysvc_sellers.services.Service",
    "unitysvc_sellers.services.ServiceList",
    "unitysvc_sellers.promotions.Promotion",
    "unitysvc_sellers.promotions.PromotionList",
    "unitysvc_sellers.groups.Group",
    "unitysvc_sellers.groups.GroupList",
    "unitysvc_sellers.aservices.AsyncService",
    "unitysvc_sellers.aservices.AsyncServiceList",
    "unitysvc_sellers.apromotions.AsyncPromotion",
    "unitysvc_sellers.apromotions.AsyncPromotionList",
    "unitysvc_sellers.agroups.AsyncGroup",
    "unitysvc_sellers.agroups.AsyncGroupList",
]


# The tables describe CORE_VERSION. Against another installed release they would
# differ for reasons no change here made, so these tests skip; the docs CI job
# installs CORE_VERSION and runs ``reference.py --check``.
describes_installed_core = pytest.mark.skipif(
    not installed_core_is_described(),
    reason=f"the pages describe unitysvc-core {CORE_VERSION}; {installed_core_version()} is installed",
)


@describes_installed_core
def test_tables_are_fresh():
    assert sync_reference(DOCS, check=True) == [], "run: python scripts/docs_tools/reference.py"


@describes_installed_core
def test_every_spec_model_has_exactly_one_table():
    found = blocks(DOCS)
    names = [model.__name__ for model in spec_models()]
    assert sorted(found) == sorted(names)
    assert {name: pages for name, pages in found.items() if len(pages) != 1} == {}


def test_sync_rewrites_a_stale_table_and_check_does_not(tmp_path: Path):
    page = tmp_path / "reference" / "p.md"
    page.parent.mkdir()
    page.write_text("# P\n\n### PriceTier\n\n<!-- fields:PriceTier -->\nold\n<!-- /fields -->\n")
    assert sync_reference(tmp_path, check=True) == [page]
    assert "old" in page.read_text()
    assert sync_reference(tmp_path, check=False) == [page]
    assert "| `up_to` |" in page.read_text()
    assert sync_reference(tmp_path, check=True) == []


def test_sync_writes_the_core_version(tmp_path: Path):
    page = tmp_path / "reference" / "p.md"
    page.parent.mkdir()
    page.write_text("Core <!-- core-version -->0.0.1<!-- /core-version -->.\n")
    assert sync_reference(tmp_path, check=False) == [page]
    assert page.read_text() == f"Core <!-- core-version -->{CORE_VERSION}<!-- /core-version -->.\n"


def test_ci_installs_the_core_version_the_pages_describe():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "CORE_VERSION" in ci and "reference.py --check" in ci


def test_sync_refuses_a_block_for_an_unknown_model(tmp_path: Path):
    page = tmp_path / "reference" / "p.md"
    page.parent.mkdir()
    page.write_text("<!-- fields:NotAModel -->\n<!-- /fields -->\n")
    with pytest.raises(ValueError, match="NotAModel"):
        sync_reference(tmp_path, check=True)


class _Inner(BaseModel):
    x: int


class _Sample(BaseModel):
    name: str = Field(description="The name | with a pipe\nand a newline")
    kind: str = "a"
    inner: _Inner | None = None
    items: list[str] = Field(default_factory=list)


def test_render_fields_columns():
    table = render_fields(_Sample, {"_Inner": "#_inner"}).splitlines()
    assert table[0] == "| Field | Type | Required | Default | Description |"
    assert table[2] == "| `name` | string | yes |  | The name \\| with a pipe and a newline |"
    assert table[3] == "| `kind` | string |  | `a` |  |"
    assert table[4] == "| `inner` | [_Inner](#_inner) |  |  |  |"
    assert table[5] == "| `items` | list of string |  | `[]` |  |"


# --- The SDK reference -------------------------------------------------------


def _documented() -> set[str]:
    return set(re.findall(r"^::: (\S+)", SDK_PAGE.read_text(encoding="utf-8"), re.MULTILINE))


def _resolve(path: str) -> object:
    module, _, name = path.rpartition(".")
    return getattr(importlib.import_module(module), name)


def _namespace_classes() -> set[type]:
    """The class behind each public property of both clients (built locally; nothing is sent)."""
    found: set[type] = set()
    for client_class in (Client, AsyncClient):
        client = client_class(api_key="svcpass_test", base_url="http://localhost")
        for name, member in inspect.getmembers(client_class):
            if isinstance(member, property) and not name.startswith("_"):
                found.add(type(getattr(client, name)))
    return found


def test_sdk_reference_entries_resolve():
    for path in _documented():
        _resolve(path)


def test_sdk_reference_covers_the_public_api():
    objects = {_resolve(path) for path in _documented()}
    public = {
        getattr(unitysvc_sellers, name)
        for name in unitysvc_sellers.__all__
        if inspect.isclass(getattr(unitysvc_sellers, name)) or inspect.isfunction(getattr(unitysvc_sellers, name))
    }
    wrappers = {_resolve(path) for path in WRAPPERS}
    assert public - objects == set()
    assert wrappers - objects == set()


def test_sdk_reference_covers_every_client_namespace():
    namespaces = _namespace_classes()
    assert len(namespaces) >= 18
    assert namespaces - {_resolve(path) for path in _documented()} == set()
