"""Tests for ``unitysvc_sellers.template_populate``.

Locks in the flat ``specs/`` behaviour of ``populate_from_iterator`` (#1263):
nested folder paths matching ``listing.name``, a static ``provider.json``
copied into every folder, idempotent regeneration (``time_created`` preserved),
and recursive deprecation of services no longer offered upstream.
"""

import json
from pathlib import Path

import pytest

from unitysvc_sellers.template_populate import populate_from_iterator

OFFERING_TPL = """{
  "name": "{{ offering_name }}",
  "display_name": "{{ display_name }}",
  "service_type": "{{ service_type }}",
  "status": "{{ status | default('ready') }}"
}
"""

LISTING_TPL = """{
  "name": "{{ service_name }}",
  "status": "{{ status | default('ready') }}"
}
"""

PROVIDER_JSON = {
    "name": "acme",
    "display_name": "Acme",
    "status": "ready",
    "time_created": "2025-01-01T00:00:00Z",
}


def _setup_templates(tmp_path: Path, *, with_provider: bool = True) -> Path:
    tpl = tmp_path / "templates"
    tpl.mkdir()
    (tpl / "offering.json.j2").write_text(OFFERING_TPL)
    (tpl / "listing.json.j2").write_text(LISTING_TPL)
    if with_provider:
        (tpl / "provider.json").write_text(json.dumps(PROVIDER_JSON) + "\n")
    return tpl


def _model(name: str) -> dict:
    return {
        "service_name": name,
        "offering_name": name.split("/")[-1],
        "display_name": name.split("/")[-1].title(),
        "service_type": "llm",
    }


def test_nested_folders_and_provider_copy(tmp_path: Path) -> None:
    _setup_templates(tmp_path)
    specs = tmp_path / "specs"

    stats = populate_from_iterator(
        iter([_model("acme/foo"), _model("acme/org/bar")]),
        templates_dir=tmp_path / "templates",
        output_dir=specs,
    )

    assert stats["written"] == 2
    # '/' is preserved -> nested folder paths equal the service name
    foo = specs / "acme" / "foo"
    bar = specs / "acme" / "org" / "bar"
    assert (foo / "offering.json").exists()
    assert (bar / "listing.json").exists()
    # provider.json copied verbatim into each folder
    for d in (foo, bar):
        assert json.loads((d / "provider.json").read_text()) == PROVIDER_JSON
    # listing.name == folder path under specs/
    assert json.loads((bar / "listing.json").read_text())["name"] == "acme/org/bar"


def test_idempotent_regen_preserves_time_created(tmp_path: Path) -> None:
    _setup_templates(tmp_path)
    specs = tmp_path / "specs"

    populate_from_iterator(iter([_model("acme/foo")]), tmp_path / "templates", specs)
    listing = specs / "acme" / "foo" / "listing.json"
    stamp = json.loads(listing.read_text())["time_created"]

    # Second run: no content change -> skipped, stamp unchanged
    stats = populate_from_iterator(iter([_model("acme/foo")]), tmp_path / "templates", specs)
    assert stats["skipped"] == 1
    assert stats["written"] == 0
    assert json.loads(listing.read_text())["time_created"] == stamp


def test_deprecates_missing_nested_service(tmp_path: Path) -> None:
    _setup_templates(tmp_path)
    specs = tmp_path / "specs"

    # First run creates two services
    populate_from_iterator(
        iter([_model("acme/foo"), _model("acme/org/bar")]),
        tmp_path / "templates",
        specs,
    )
    # Second run drops bar -> bar should be deprecated (offering + listing)
    stats = populate_from_iterator(iter([_model("acme/foo")]), tmp_path / "templates", specs)
    assert stats["deprecated"] == 1

    bar = specs / "acme" / "org" / "bar"
    assert json.loads((bar / "offering.json").read_text())["status"] == "deprecated"
    assert json.loads((bar / "listing.json").read_text())["status"] == "deprecated"
    # foo untouched
    assert json.loads((specs / "acme" / "foo" / "offering.json").read_text())["status"] == "ready"


LISTING_TPL_DOCS = """{
  "service_name": "{{ name }}",
  "status": "ready",
  "documents": {
    "Example": {"file_path": "../../docs/example-{{ kind }}.py.j2"}
  }
}
"""


def test_localizes_escaping_doc_refs(tmp_path: Path) -> None:
    tpl = _setup_templates(tmp_path)
    (tpl / "listing.json.j2").write_text(LISTING_TPL_DOCS)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "example-flux.py.j2").write_text("print('flux')\n")
    specs = tmp_path / "specs"

    m = _model("acme/foo")
    m["kind"] = "flux"
    populate_from_iterator(iter([m]), tpl, specs)  # docs_dir auto-resolves to ../docs

    foo = specs / "acme" / "foo"
    # source copied in as a basename sibling
    assert (foo / "example-flux.py.j2").read_text() == "print('flux')\n"
    # file_path rewritten to the basename (self-contained)
    doc = json.loads((foo / "listing.json").read_text())["documents"]["Example"]
    assert doc["file_path"] == "example-flux.py.j2"


def test_missing_doc_source_left_untouched(tmp_path: Path) -> None:
    tpl = _setup_templates(tmp_path)
    (tpl / "listing.json.j2").write_text(LISTING_TPL_DOCS)
    (tmp_path / "docs").mkdir()  # empty -> source missing
    specs = tmp_path / "specs"

    m = _model("acme/foo")
    m["kind"] = "missing"
    populate_from_iterator(iter([m]), tpl, specs)

    doc = json.loads((specs / "acme" / "foo" / "listing.json").read_text())["documents"]["Example"]
    assert doc["file_path"] == "../../docs/example-missing.py.j2"  # untouched


def test_no_provider_template_is_graceful(tmp_path: Path) -> None:
    _setup_templates(tmp_path, with_provider=False)
    specs = tmp_path / "specs"

    stats = populate_from_iterator(iter([_model("acme/foo")]), tmp_path / "templates", specs)
    assert stats["written"] == 1
    assert not (specs / "acme" / "foo" / "provider.json").exists()


def test_service_name_is_required_here_too(tmp_path: Path) -> None:
    """Both writers in this package take the same contract, so a populator can
    choose its output shape without touching its iterator. A key that is
    required by one and optional in the other is not a contract."""
    _setup_templates(tmp_path)
    m = _model("acme/foo")
    del m["service_name"]
    m["name"] = "acme/foo"  # the pre-contract key is no longer honoured

    with pytest.raises(ValueError, match="service_name"):
        populate_from_iterator(
            iter([m]),
            templates_dir=tmp_path / "templates",
            output_dir=tmp_path / "specs",
        )


def test_name_that_would_be_sanitised_is_rejected_here_too(tmp_path: Path) -> None:
    _setup_templates(tmp_path)
    with pytest.raises(ValueError, match="llama3:8b"):
        populate_from_iterator(
            iter([_model("acme/llama3:8b")]),
            templates_dir=tmp_path / "templates",
            output_dir=tmp_path / "specs",
        )


def test_templates_may_use_the_merge_filter(tmp_path: Path) -> None:
    """``merge`` is part of the platform's template language, not of Jinja."""
    tpl = _setup_templates(tmp_path)
    (tpl / "offering.json.j2").write_text(
        '{"name": "{{ offering_name }}", "details": {{ (details or {}) | merge({"b": 2, "c": 2}) | tojson }}}'
    )

    stats = populate_from_iterator(
        iter([_model("acme/foo") | {"details": {"a": 1, "b": 1}}]),
        templates_dir=tpl,
        output_dir=tmp_path / "specs",
    )

    assert stats["errors"] == 0
    offering = json.loads((tmp_path / "specs/acme/foo/offering.json").read_text())
    assert offering["details"] == {"a": 1, "b": 2, "c": 2}
