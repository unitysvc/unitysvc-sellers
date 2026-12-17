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


def _requests(repo):
    (offering,) = (repo / "specs").glob("*/*/offering.json")
    return json.loads(offering.read_text())["upstream_access_config"]["default"]["customer_access_requests"]


@pytest.mark.parametrize("dropped", ["service:me", "service:bill"])
def test_billed_app_requests_are_not_enforced(dropped, tmp_path):
    """T6 requests ``service:me`` and ``service:bill``; the code demands neither (note on T6/T7)."""
    repo = copy_example(EXAMPLES["t6"], tmp_path)
    requests = _requests(repo)
    assert {r["object"] for r in requests} == {"service:me", "service:bill"}
    set_path(repo, "channel.customer_access_requests", [r for r in requests if r["object"] != dropped])
    assert errors(repo) == []


def test_instance_spec_may_be_a_document(tmp_path):
    """T4's instance spec: the ``instance_spec`` shortcut or one document of that category."""
    repo = copy_example(EXAMPLES["t4"], tmp_path)
    remove_path(repo, "offering.instance_spec")
    document = {"category": "instance_spec", "mime_type": "text", "file_path": "compose.yaml"}
    set_path(repo, "offering.documents", {"Instance spec": document})
    assert errors(repo) == []
    set_path(repo, "offering.instance_spec", "compose.yaml")
    assert any("one instance spec, found 2" in e for e in validate_errors(repo))


def test_me_services_app_without_an_access_request_is_t1(tmp_path):
    """A T5 that requests no access has no channel and no test, and needs T1's homepage link."""
    repo = copy_example(EXAMPLES["t5"], tmp_path)
    remove_path(repo, "offering.upstream_access_config")
    remove_path(repo, "listing.documents")
    assert any("details.links.homepage" in e for e in validate_errors(repo))
    set_path(repo, "offering.details", {"links": {"homepage": "https://example.com"}})
    assert errors(repo) == []


@pytest.mark.parametrize("column", ["t2", "t2_customer_key", "t3", "t4", "t5", "t6", "t7"])
def test_listing_documents_need_a_connectivity_test(column, tmp_path):
    repo = copy_example(EXAMPLES[column], tmp_path)
    guide = {"category": "getting_started", "mime_type": "url", "external_url": "https://example.com/guide"}
    set_path(repo, "listing.documents", {"Guide": guide})
    assert any("connectivity_test" in e for e in errors(repo))


@pytest.mark.parametrize("kind", ["provider", "offering", "listing"])
def test_draft_status_is_refused(kind, tmp_path):
    repo = copy_example(EXAMPLES["t1"], tmp_path)
    set_path(repo, f"{kind}.status", "draft")
    assert validate_errors(repo) == []
    assert any(f"{kind} status is 'draft'" in e for e in publish_errors(repo))


def test_per_customer_channel_reading_no_parameter_needs_no_params(tmp_path):
    repo = copy_example(EXAMPLES["t3"], tmp_path)
    remove_path(repo, "channel.params")
    set_path(repo, "channel.base_url", "https://files.example.com/ops")
    assert errors(repo) == []


@pytest.mark.parametrize("column", ["t5", "t6", "t7"])
def test_endpoint_on_a_grants_only_channel_needs_interfaces(column, tmp_path):
    """``channel.base_url`` is "not used" in T5 to T7: with it, the listing needs interfaces."""
    repo = copy_example(EXAMPLES[column], tmp_path)
    set_path(repo, "channel.base_url", "https://api.example.com/v1")
    assert validate_errors(repo) == []
    assert any("need user_access_interfaces" in e for e in publish_errors(repo))


def test_container_price_floor_is_a_publish_rule(tmp_path):
    """T4's list_price is required by the backend's price floor, which ``specs validate`` does not check."""
    repo = copy_example(EXAMPLES["t4"], tmp_path)
    remove_path(repo, "listing.list_price")
    assert validate_errors(repo) == []
    assert any("list_price" in e for e in publish_errors(repo))


def test_page_is_fresh():
    assert PAGE.read_text(encoding="utf-8") == render(load_map(YAML_FILE))
