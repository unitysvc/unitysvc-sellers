"""The element map (``docs/element-map.yaml``) proves itself against the code.

Each cell edits a copy of its pattern's example (``docs/examples/``) and checks
what ``specs validate`` and the publish rules say about it.
"""

import json

import pytest
from docs_tools.element_map import (
    COLUMNS,
    EXAMPLES,
    PAGE,
    YAML_FILE,
    copy_example,
    errors,
    has_path,
    load_map,
    remove_path,
    render,
    set_path,
    validate_errors,
)
from docs_tools.publish_rules import publish_errors
from unitysvc_core.models import ListingV1, OfferingV1, ProviderV1
from unitysvc_core.models.channel import ContainerChannel, HttpChannel

MAP = load_map(YAML_FILE)
CELLS = [
    pytest.param(element, column, element.cells[column], id=f"{element.path}-{column}")
    for element in MAP.elements
    for column in COLUMNS
]
CHANNEL_ROWS = {"base_url", "api_key", "params", "customer_access_requests", "resources"}


def _fails_for(repo, cell) -> None:
    """The repo fails for the cell's reason: in ``specs validate``, or only in the publish rules."""
    validated = validate_errors(repo)
    if cell.publish_only:
        assert validated == []
        found = publish_errors(repo)
    else:
        found = validated
    assert any(cell.error in e for e in found), found


@pytest.mark.parametrize(("element", "column", "cell"), CELLS)
def test_cell_matches_code(element, column, cell, tmp_path):
    repo = copy_example(EXAMPLES[column], tmp_path)
    for path, value in cell.context.items():
        set_path(repo, path, value)
    assert errors(repo) == [], "the example (with its context) must publish before the edit"

    if cell.state == "not_allowed":
        set_path(repo, element.path, cell.probe)
        _fails_for(repo, cell)
    elif cell.state == "required":
        assert has_path(repo, element.path), "a required element is in the example"
        remove_path(repo, element.path)
        _fails_for(repo, cell)
    elif cell.state == "typical":
        assert has_path(repo, element.path), "a typical element is in the example"
        remove_path(repo, element.path)
        assert errors(repo) == []
    else:
        present = has_path(repo, element.path)
        assert present or cell.probe is not None, "an optional element absent from the example needs a probe"
        remove_path(repo, element.path)
        assert errors(repo) == []
        if cell.probe is not None:
            set_path(repo, element.path, cell.probe)
            assert errors(repo) == []


def test_every_model_field_has_a_row():
    fields = {
        f"{kind}.{name}"
        for kind, model in (("provider", ProviderV1), ("offering", OfferingV1), ("listing", ListingV1))
        for name in model.model_fields
    }
    rows = [element.path for element in MAP.elements]
    assert len(rows) == len(set(rows))
    assert set(rows) == fields | {f"channel.{name}" for name in CHANNEL_ROWS}


def test_channel_rows_are_channel_fields():
    # ``base_url`` and ``api_key`` are lifted into the channel's one server.
    fields = set(HttpChannel.model_fields) | set(ContainerChannel.model_fields) | {"base_url", "api_key"}
    assert CHANNEL_ROWS <= fields


def test_service_me_is_optional_in_a_billed_app(tmp_path):
    """T6 and T7 request ``service:bill``; ``service:me`` may be left out."""
    repo = copy_example(EXAMPLES["t6"], tmp_path)
    path = "channel.customer_access_requests"
    (offering,) = (repo / "specs").glob("*/*/offering.json")
    requests = json.loads(offering.read_text())["upstream_access_config"]["default"][path.split(".")[1]]
    assert {r["object"] for r in requests} == {"service:me", "service:bill"}
    set_path(repo, path, [r for r in requests if r["object"] != "service:me"])
    assert errors(repo) == []


def test_container_price_floor_is_a_publish_rule(tmp_path):
    """T4's list_price is required by the backend's price floor, which ``specs validate`` does not check."""
    repo = copy_example(EXAMPLES["t4"], tmp_path)
    remove_path(repo, "listing.list_price")
    assert validate_errors(repo) == []
    assert any("list_price" in e for e in publish_errors(repo))


def test_page_is_fresh():
    assert PAGE.read_text(encoding="utf-8") == render(load_map(YAML_FILE))
