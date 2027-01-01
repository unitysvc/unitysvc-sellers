"""Tests for ``specs expand --inplace``: a param file becomes a hand-written folder."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from unitysvc_sellers import expand_inplace
from unitysvc_sellers.expand_inplace import expand_in_place
from unitysvc_sellers.params_render import ParamRenderError
from unitysvc_sellers.specs import app as specs_app
from unitysvc_sellers.upload import _build_service_payload, catalog_layout_conflicts

from .test_params_render import LISTING_J2, OFFERING_J2, PROVIDER, _make_repo

runner = CliRunner()

SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "integer", "default": 200},
        "label": {"type": "string", "default": "OK"},
        "service_name": {"type": "string", "default": "unitysvc/x"},
    },
}


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _run(root: Path, *args: str) -> Any:
    return runner.invoke(specs_app, ["expand", *args, "--inplace", "--data-dir", str(root)])


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def test_replaces_param_file_with_a_valid_folder(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    sidecar = '{"service_id": "abc", "upstream_test_status": "success"}\n'
    (specs / "resp200.service.json").write_text(sidecar)
    (specs / "resp200.override.json").write_text(json.dumps({"parameters": {"status": 201}}))

    result = _run(root, "unitysvc/resp200")

    assert result.exit_code == 0, result.output
    folder = specs / "resp200"
    assert sorted(p.name for p in specs.iterdir()) == ["resp200"]
    assert sorted(p.name for p in folder.iterdir()) == [
        "connectivity.sh.j2",
        "listing.json",
        "offering.json",
        "provider.json",
        "service.json",
    ]
    assert (folder / "service.json").read_text() == sidecar
    assert _json(folder / "offering.json")["name"] == "resp201"
    assert not list((root / "specs").glob(".expand-*"))
    assert catalog_layout_conflicts(root) == []
    shutil.rmtree(root / "templates")  # not part of the expanded service
    validated = runner.invoke(specs_app, ["validate", str(root)])
    assert validated.exit_code == 0, validated.output
    *_, service_data = _build_service_payload(folder / "listing.json", catalog_dir=root)
    assert service_data is not None and service_data["service_id"] == "abc"


def test_parameter_schema_template_keeps_presets_and_copies_shared_files(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    tdir = root / "templates" / "resp"
    (tdir / "parameter_schema.json").write_text(json.dumps(SCHEMA))
    listing = json.loads(LISTING_J2.replace("{{ status }}", "x"))
    listing["documents"] = {
        "Preset": {"$doc_preset": "s3_connectivity_v1"},
        "Usage": {"category": "getting_started", "mime_type": "markdown", "file_path": "assets/usage.md"},
        "Check": "@check",
    }
    (tdir / "listing.json.j2").write_text(json.dumps(listing).replace('"@check"', "{{ check | tojson }}"))
    check = {"category": "connectivity_test", "mime_type": "bash", "file_path": "../../../docs/check.sh.j2"}
    schema = {**SCHEMA, "properties": {**SCHEMA["properties"], "check": {"type": "object", "default": {}}}}
    (tdir / "parameter_schema.json").write_text(json.dumps(schema))
    param = root / "specs" / "unitysvc" / "resp200.json"
    param.write_text(json.dumps({"template": "resp", "parameters": {"status": 200, "label": "OK", "check": check}}))
    (tdir / "assets").mkdir()
    (tdir / "assets" / "usage.md").write_text("![logo](logo.png)\n")
    (tdir / "assets" / "logo.png").write_bytes(b"png")
    (root / "docs").mkdir()
    (root / "docs" / "check.sh.j2").write_text("echo shared\n")

    result = _run(root, "unitysvc/resp200")

    assert result.exit_code == 0, result.output
    folder = root / "specs" / "unitysvc" / "resp200"
    documents = _json(folder / "listing.json")["documents"]
    assert documents["Preset"] == {"$doc_preset": "s3_connectivity_v1"}
    assert documents["Usage"]["file_path"] == "assets/usage.md"
    assert (folder / "assets" / "logo.png").read_bytes() == b"png"
    assert documents["Check"]["file_path"] == "check.sh.j2"
    assert (folder / "check.sh.j2").read_text() == "echo shared\n"
    assert str(root) not in (folder / "listing.json").read_text()


@pytest.mark.parametrize("with_schema", [False, True])
def test_a_service_that_does_not_render_changes_nothing(tmp_path: Path, with_schema: bool) -> None:
    root = _make_repo(tmp_path)
    tdir = root / "templates" / "resp"
    if with_schema:
        (tdir / "parameter_schema.json").write_text(json.dumps(SCHEMA))
    (tdir / "listing.json.j2").write_text("{ not json")
    before = _snapshot(root)

    result = _run(root, "unitysvc/resp200")

    assert result.exit_code == 1
    assert _snapshot(root) == before


def test_an_invalid_service_changes_nothing(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    (root / "templates" / "resp" / "connectivity.sh.j2").unlink()
    before = _snapshot(root)

    result = _run(root, "unitysvc/resp200")

    assert result.exit_code == 1
    assert "connectivity.sh.j2" in result.output
    assert _snapshot(root) == before


def test_template_using_seller_is_refused(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    tdir = root / "templates" / "resp"
    (tdir / "parameter_schema.json").write_text(json.dumps(SCHEMA))
    (tdir / "offering.json.j2").write_text(OFFERING_J2.replace("{{ label }}", "{{ seller.name }}"))

    with pytest.raises(ParamRenderError, match="seller"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json")


def test_existing_folder_is_not_overwritten(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    folder = root / "specs" / "unitysvc" / "resp200"
    folder.mkdir()
    (folder / "keep.txt").write_text("mine")
    before = _snapshot(root)

    result = _run(root, "unitysvc/resp200")

    assert result.exit_code == 1
    assert _snapshot(root) == before


def test_failure_while_replacing_restores_the_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _make_repo(tmp_path)
    (root / "specs" / "unitysvc" / "resp200.service.json").write_text('{"service_id": "abc"}')
    before = _snapshot(root)
    unlink = Path.unlink

    def failing(self: Path, missing_ok: bool = False) -> None:
        if self.name == "resp200.service.json":
            raise OSError("disk")
        unlink(self, missing_ok)

    monkeypatch.setattr(Path, "unlink", failing)
    with pytest.raises(OSError):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json")
    assert _snapshot(root) == before


@pytest.mark.parametrize("tree", ["member-services", "platform_services"])
def test_member_param_file_is_refused(tmp_path: Path, tree: str) -> None:
    root = _make_repo(tmp_path)
    param = root / tree / "llm" / "unitysvc" / "m.json"
    param.parent.mkdir(parents=True)
    param.write_text(json.dumps({"template": "resp", "parameters": {}}))
    before = _snapshot(root)

    result = _run(root, f"{tree}/llm/unitysvc/m")

    assert result.exit_code == 1
    assert "member" in result.output
    assert _snapshot(root) == before


def test_output_dir_is_rejected_with_inplace(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    result = _run(root, "unitysvc/resp200", "--flat")
    assert result.exit_code == 1
    assert (root / "specs" / "unitysvc" / "resp200.json").is_file()


def _preview(name: str) -> dict[str, dict[str, Any]]:
    return {
        "provider": {**json.loads(PROVIDER), "logo": None},
        "offering": json.loads(OFFERING_J2.replace("{{ status }}", "200").replace("{{ label }}", "OK")),
        "listing": {
            "name": name,
            "currency": "USD",
            "status": "ready",
            "list_price": {"type": "constant", "price": "0"},
            "user_access_interfaces": {"d": {"access_method": "http", "base_url": "${API_GATEWAY_BASE_URL}/" + name}},
            "documents": {"Preset": {"$doc_preset": "s3_connectivity_v1"}},
        },
    }


def test_system_template_uses_the_preview_and_takes_the_service_name(tmp_path: Path) -> None:
    param = tmp_path / "specs" / "unitysvc" / "p.json"
    param.parent.mkdir(parents=True)
    param.write_text(json.dumps({"template": "system", "parameters": {}}))

    result = expand_in_place(param, preview=lambda _: _preview("unitysvc/other"))

    assert result.renamed_to == "unitysvc/other"
    assert result.folder == tmp_path / "specs" / "unitysvc" / "other"
    assert not param.exists()
    assert "logo" not in _json(result.folder / "provider.json")
    assert _json(result.folder / "listing.json")["documents"]["Preset"] == {"$doc_preset": "s3_connectivity_v1"}


def test_populator_is_warned_about(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    (root / "templates" / "config.json").write_text('{"services_populator": {}}')
    result = expand_in_place(root / "specs" / "unitysvc" / "resp200.json")
    assert result.warnings
    assert expand_inplace._has_populator(root)
