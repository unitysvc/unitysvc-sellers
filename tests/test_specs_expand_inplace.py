"""Tests for ``specs expand --inplace``: a param file becomes a hand-written folder."""

from __future__ import annotations

import json
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from unitysvc_sellers import expand_inplace
from unitysvc_sellers.expand_inplace import expand_in_place
from unitysvc_sellers.expand_output import ExpandError
from unitysvc_sellers.params_render import ParamRenderError, expand_param_file
from unitysvc_sellers.specs import app as specs_app
from unitysvc_sellers.upload import _build_service_payload, catalog_layout_conflicts, catalog_layouts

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


def _schema_repo(tmp_path: Path, **properties: Any) -> Path:
    root = _make_repo(tmp_path)
    schema = {**SCHEMA, "properties": {**SCHEMA["properties"], **properties}}
    (root / "templates" / "resp" / "parameter_schema.json").write_text(json.dumps(schema))
    return root


def test_template_and_parameter_files_of_the_same_path_stay_apart(tmp_path: Path) -> None:
    root = _schema_repo(tmp_path, check={"type": "object", "default": {}})
    tdir = root / "templates" / "resp"
    own = {"category": "connectivity_test", "mime_type": "bash", "file_path": "assets/check.sh.j2"}
    listing = json.loads(LISTING_J2.replace("{{ status }}", "x"))
    listing["documents"] = {"Template": own, "Parameter": "@check"}
    (tdir / "listing.json.j2").write_text(json.dumps(listing).replace('"@check"', "{{ check | tojson }}"))
    (tdir / "assets").mkdir()
    (tdir / "assets" / "check.sh.j2").write_text("echo template\n")
    (root / "docs").mkdir()
    (root / "docs" / "check.sh.j2").write_text("echo parameter\n")
    param = root / "specs" / "unitysvc" / "resp200.json"
    param.write_text(json.dumps({"template": "resp", "parameters": {"check": own}}))

    folder = expand_in_place(param).folder

    documents = _json(folder / "listing.json")["documents"]
    assert (folder / documents["Template"]["file_path"]).read_text() == "echo template\n"
    assert (folder / documents["Parameter"]["file_path"]).read_text() == "echo parameter\n"


@pytest.mark.parametrize(
    ("body", "default"),
    [
        ('{% if seller.name == "labs" %}a{% else %}b{% endif %}', None),
        ("{{ label }}", "{{ seller.contact_email }}"),
        ("{{ label }}", '{% if seller.name == "labs" %}a{% else %}b{% endif %}'),
    ],
)
def test_any_read_of_seller_is_refused(tmp_path: Path, body: str, default: str | None) -> None:
    root = _schema_repo(tmp_path, **({} if default is None else {"label": {"type": "string", "default": default}}))
    (root / "templates" / "resp" / "offering.json.j2").write_text(OFFERING_J2.replace("{{ label }}", body))
    param = root / "specs" / "unitysvc" / "resp200.json"
    param.write_text(json.dumps({"template": "resp", "parameters": {"status": 200}}))
    before = _snapshot(root)

    with pytest.raises(ParamRenderError, match="seller"):
        expand_in_place(param)
    assert _snapshot(root) == before


def test_a_seller_default_the_param_file_overrides_is_fine(tmp_path: Path) -> None:
    root = _schema_repo(tmp_path, label={"type": "string", "default": "{{ seller.name }}"})
    assert expand_in_place(root / "specs" / "unitysvc" / "resp200.json").folder.is_dir()


def test_seller_read_in_an_included_file_is_refused(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)  # no schema: Jinja's include is available
    tdir = root / "templates" / "resp"
    (tdir / "who.j2").write_text("{% if seller %}a{% endif %}")
    (tdir / "offering.json.j2").write_text(OFFERING_J2.replace("{{ label }}", '{% include "who.j2" %}'))
    before = _snapshot(root)

    with pytest.raises(ParamRenderError, match="seller"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json")
    assert _snapshot(root) == before


@pytest.mark.parametrize("inside", [False, True])
def test_symlinked_parent_directory_is_refused(tmp_path: Path, inside: bool) -> None:
    root = _make_repo(tmp_path / "repo")
    specs = root / "specs"
    real = specs / "real" if inside else tmp_path / "outside"
    (specs / "unitysvc").rename(real)
    (specs / "unitysvc").symlink_to(real, target_is_directory=True)
    before = _snapshot(tmp_path)

    with pytest.raises(ExpandError, match="symlink"):
        expand_in_place(specs / "unitysvc" / "resp200.json")
    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("layout", ["zip", "folder", "param"])
def test_service_already_written_another_way_is_refused(tmp_path: Path, layout: str) -> None:
    root = _make_repo(tmp_path)
    taken = "unitysvc/other"
    if layout == "zip":
        with zipfile.ZipFile(root / "specs" / f"{taken}.spec.zip", "w") as archive:
            archive.writestr("listing.json", json.dumps({"name": taken}))
    elif layout == "folder":
        folder = root / "specs" / "elsewhere"
        folder.mkdir()
        (folder / "listing.json").write_text(json.dumps({"name": taken}))
    else:
        listing = root / "specs" / "unitysvc" / "other.json"
        listing.write_text(json.dumps({"template": "resp", "parameters": {}}))
    (root / "templates" / "resp" / "listing.json.j2").write_text(LISTING_J2.replace("{{ service_name }}", taken))
    before = _snapshot(root)

    with pytest.raises(ExpandError, match="overwrite or remove"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json")
    assert _snapshot(root) == before


def test_failed_replacement_keeps_symlinked_files_as_links(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    (root / "shared.json").write_text('{"parameters": {}}')
    (specs / "resp200.override.json").symlink_to(root / "shared.json")
    (specs / "resp200.service.json").write_text('{"service_id": "abc"}')
    rename = os.rename

    def failing(source: Any, target: Any) -> None:
        if Path(source).name == "resp200.service.json" and Path(source).parent == specs:
            raise OSError("disk")
        rename(source, target)

    monkeypatch.setattr(os, "rename", failing)
    with pytest.raises(OSError):
        expand_in_place(specs / "resp200.json")
    assert (specs / "resp200.override.json").is_symlink()
    assert sorted(p.name for p in specs.iterdir()) == [
        "resp200.json",
        "resp200.override.json",
        "resp200.service.json",
    ]


@pytest.mark.parametrize("force", [False, True])
def test_a_differing_file_needs_force_and_extra_files_stay(tmp_path: Path, force: bool) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    folder = specs / "resp200"
    folder.mkdir()
    (folder / "connectivity.sh.j2").write_text("mine\n")
    (folder / "notes.txt").write_text("keep\n")
    before = _snapshot(root)

    result = _run(root, "unitysvc/resp200", *(["--force"] if force else []))

    if not force:
        assert result.exit_code == 1
        assert "connectivity.sh.j2" in result.output and "notes.txt" not in result.output
        assert _snapshot(root) == before
        return
    assert result.exit_code == 0, result.output
    assert (folder / "connectivity.sh.j2").read_text() == "echo ok\n"
    assert (folder / "notes.txt").read_text() == "keep\n"
    assert not (specs / "resp200.json").exists()


def test_identical_files_are_left_untouched_without_force(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    param = (specs / "resp200.json").read_bytes()
    folder = expand_in_place(specs / "resp200.json").folder
    (specs / "resp200.json").write_bytes(param)
    # Only the time differs from what would be written now.
    listing = _json(folder / "listing.json")
    listing["time_created"] = "2000-01-01T00:00:00Z"
    (folder / "listing.json").write_text(json.dumps(listing, indent=2, sort_keys=True) + "\n")
    kept = {p.name: (p.stat().st_ino, p.read_bytes()) for p in folder.iterdir()}

    result = expand_in_place(specs / "resp200.json")

    assert {p.name: (p.stat().st_ino, p.read_bytes()) for p in folder.iterdir()} == kept
    assert result.warnings == []
    assert not (specs / "resp200.json").exists()


def test_extra_identity_that_changes_the_upload_is_reported(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    folder = root / "specs" / "unitysvc" / "resp200"
    folder.mkdir()
    (folder / "service.json").write_text('{"service_id": "abc"}\n')

    result = expand_in_place(root / "specs" / "unitysvc" / "resp200.json")

    assert any("service.json" in warning for warning in result.warnings)


def test_a_differing_service_json_needs_force(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    (specs / "resp200.service.json").write_text('{"service_id": "mine"}\n')
    (specs / "resp200").mkdir()
    (specs / "resp200" / "service.json").write_text('{"service_id": "theirs"}\n')
    before = _snapshot(root)

    with pytest.raises(ExpandError, match="service.json"):
        expand_in_place(specs / "resp200.json")
    assert _snapshot(root) == before
    folder = expand_in_place(specs / "resp200.json", force=True).folder
    assert _json(folder / "service.json") == {"service_id": "mine"}


@pytest.mark.parametrize("layout", ["zip", "folder", "param"])
def test_force_replaces_another_layout_under_specs(tmp_path: Path, layout: str) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs"
    taken = "unitysvc/other"
    if layout == "zip":
        other = specs / f"{taken}.spec.zip"
        with zipfile.ZipFile(other, "w") as archive:
            archive.writestr("listing.json", json.dumps({"name": taken}))
    elif layout == "folder":
        other = specs / "elsewhere"
        other.mkdir()
        (other / "listing.json").write_text(json.dumps({"name": taken}))
    else:
        other = specs / f"{taken}.json"
        other.write_text(json.dumps({"template": "resp", "parameters": {}}))
    (root / "templates" / "resp" / "listing.json.j2").write_text(LISTING_J2.replace("{{ service_name }}", taken))

    folder = expand_in_place(specs / "unitysvc" / "resp200.json", force=True).folder

    assert folder == specs / taken
    assert not other.exists()
    assert catalog_layout_conflicts(root) == []


def test_force_never_removes_a_layout_outside_specs(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    member = root / "member-services" / "unitysvc" / "resp200.json"
    member.parent.mkdir(parents=True)
    member.write_text(json.dumps({"template": "resp", "parameters": {}}))
    before = _snapshot(root)

    with pytest.raises(ParamRenderError, match="already written"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json", force=True)
    assert _snapshot(root) == before


def test_failed_forced_write_restores_everything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    (specs / "resp200").mkdir()
    (specs / "resp200" / "connectivity.sh.j2").write_text("mine\n")
    before = _snapshot(root)
    copy = shutil.copy

    def failing(source: Any, target: Any) -> None:
        if Path(target).name == "provider.json":
            raise OSError("disk")
        copy(source, target)

    monkeypatch.setattr(shutil, "copy", failing)
    with pytest.raises(OSError):
        expand_in_place(specs / "resp200.json", force=True)
    assert _snapshot(root) == before


def test_two_files_of_one_name_stay_distinct(tmp_path: Path) -> None:
    root = _make_repo(tmp_path)
    (root / "docs").mkdir()
    (root / "docs" / "connectivity.sh.j2").write_text("echo shared\n")
    listing = json.loads(LISTING_J2.replace("{{ status }}", "x"))
    own = listing["documents"]["Connectivity test"]
    listing["documents"]["Shared"] = {**own, "file_path": "../../../docs/connectivity.sh.j2"}
    (root / "templates" / "resp" / "listing.json.j2").write_text(json.dumps(listing))
    param = root / "specs" / "unitysvc" / "resp200.json"

    for folder in (expand_param_file(param), expand_in_place(param).folder):
        documents = _json(folder / "listing.json")["documents"]
        texts = {(folder / document["file_path"]).read_text() for document in documents.values()}
        assert texts == {"echo ok\n", "echo shared\n"}


@pytest.mark.parametrize("mode", [[], ["--flat"]])
def test_plain_expand_overwrites_only_with_force(tmp_path: Path, mode: list[str]) -> None:
    root = _make_repo(tmp_path / "repo")
    out = tmp_path / "out"
    args = ["expand", "unitysvc/resp200", "--data-dir", str(root), "--output-dir", str(out), *mode]
    assert runner.invoke(specs_app, args).exit_code == 0
    folder = out if mode else out / "unitysvc" / "resp200"
    (folder / "extra.txt").write_text("keep")
    unchanged = _snapshot(out)
    assert runner.invoke(specs_app, args).exit_code == 0  # identical: nothing to overwrite
    assert _snapshot(out) == unchanged

    (folder / "connectivity.sh.j2").write_text("edited")
    refused = runner.invoke(specs_app, args)
    assert refused.exit_code == 1
    assert "connectivity.sh.j2" in refused.output
    assert (folder / "connectivity.sh.j2").read_text() == "edited"

    assert runner.invoke(specs_app, [*args, "--force"]).exit_code == 0
    assert (folder / "connectivity.sh.j2").read_text() == "echo ok\n"
    assert (folder / "extra.txt").read_text() == "keep"


def test_force_does_not_write_through_a_symlink(tmp_path: Path) -> None:
    root = _make_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "expanded").mkdir()
    (root / "expanded" / "unitysvc").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ExpandError, match="symlink"):
        expand_param_file(root / "specs" / "unitysvc" / "resp200.json", force=True)
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("inplace", [False, True])
def test_a_file_where_the_folder_goes_needs_force(tmp_path: Path, inplace: bool) -> None:
    root = _make_repo(tmp_path)
    param = root / "specs" / "unitysvc" / "resp200.json"
    write = expand_in_place if inplace else expand_param_file
    blocker = param.with_suffix("") if inplace else root / "expanded" / "unitysvc" / "resp200"
    blocker.parent.mkdir(parents=True, exist_ok=True)
    blocker.write_text("a file")
    before = _snapshot(root)

    with pytest.raises(ExpandError, match="resp200"):
        write(param)
    assert _snapshot(root) == before
    write(param, force=True)
    assert (blocker / "listing.json").is_file()
    assert not list(root.rglob(".expand-*"))


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("linked", ["specs", "services"])
def test_a_symlinked_catalog_directory_is_refused(tmp_path: Path, linked: str, force: bool) -> None:
    root = _make_repo(tmp_path / "repo")
    if linked == "services":
        (root / "services").mkdir()
        (root / "specs").rename(root / "services" / "specs")
        (root / "templates").rename(root / "services" / "templates")
    directory = root / linked
    external = tmp_path / "external"
    directory.rename(external)
    directory.symlink_to(external, target_is_directory=True)
    before = _snapshot(external)

    result = _run(root, "unitysvc/resp200", *(["--force"] if force else []))

    assert result.exit_code == 1
    assert "symlink" in result.output
    assert _snapshot(external) == before


def test_a_repository_reached_through_a_symlink_works(tmp_path: Path) -> None:
    root = _make_repo(tmp_path / "repo")
    link = tmp_path / "link"
    link.symlink_to(root, target_is_directory=True)

    result = _run(link, "unitysvc/resp200")

    assert result.exit_code == 0, result.output
    assert (root / "specs" / "unitysvc" / "resp200" / "listing.json").is_file()


def test_plain_expand_refuses_a_symlinked_services_directory(tmp_path: Path) -> None:
    root = _make_repo(tmp_path / "repo")
    external = tmp_path / "external"
    external.mkdir()
    (root / "specs").rename(external / "specs")
    (root / "templates").rename(external / "templates")
    (root / "services").symlink_to(external, target_is_directory=True)
    before = _snapshot(external)

    with pytest.raises(ExpandError, match="symlink"):
        expand_param_file(root / "services" / "specs" / "unitysvc" / "resp200.json", force=True)
    assert _snapshot(external) == before


def _nested_service(folder: Path, layout: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if layout == "zip":
        with zipfile.ZipFile(folder / "child.spec.zip", "w") as archive:
            archive.writestr("listing.json", json.dumps({"name": "unitysvc/resp200/child"}))
    elif layout == "param":
        (folder / "child.json").write_text(json.dumps({"template": "resp", "parameters": {}}))
    else:
        below = {"folder": folder / "child", "toml": folder / "child", "pooled": folder / "pooled-services" / "a" / "b"}
        below[layout].mkdir(parents=True)
        if layout == "toml":
            (below[layout] / "listing.toml").write_text('name = "unitysvc/resp200/child"\n')
        else:
            (below[layout] / "listing.json").write_text(json.dumps({"name": "unitysvc/resp200/child"}))


@pytest.mark.parametrize("layout", ["zip", "param", "folder", "toml", "pooled"])
def test_nested_services_are_not_hidden(tmp_path: Path, layout: str) -> None:
    root = _make_repo(tmp_path)
    _nested_service(root / "specs" / "unitysvc" / "resp200", layout)
    before = _snapshot(root)
    discovered = catalog_layouts(root)

    with pytest.raises(ParamRenderError, match="other services"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json", force=True)
    assert _snapshot(root) == before
    assert catalog_layouts(root) == discovered


@pytest.mark.parametrize("output", ["specs", "."])
def test_plain_expand_does_not_write_over_the_catalog(tmp_path: Path, output: str) -> None:
    root = _make_repo(tmp_path)
    before = _snapshot(root)

    with pytest.raises(ParamRenderError, match="nothing was written"):
        expand_param_file(
            root / "specs" / "unitysvc" / "resp200.json", output_dir=root / output, flat=output == ".", force=True
        )
    assert _snapshot(root) == before


@pytest.mark.parametrize("fail_on", ["provider.json", "service.json"])
def test_rollback_restores_a_file_that_became_a_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_on: str
) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    (specs / "resp200.service.json").write_text('{"service_id": "abc"}\n')
    (specs / "resp200").write_text("a file\n")
    before = _snapshot(root)
    copy = shutil.copy

    def failing(source: Any, target: Any) -> None:
        if Path(target).name == fail_on:
            raise OSError("the copy failed")
        copy(source, target)

    monkeypatch.setattr(shutil, "copy", failing)
    with pytest.raises(OSError, match="the copy failed"):
        expand_in_place(specs / "resp200.json", force=True)
    assert _snapshot(root) == before
    assert not list(root.rglob(".expand-*"))


def test_a_restore_that_fails_keeps_the_originals_and_the_first_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_repo(tmp_path)
    specs = root / "specs" / "unitysvc"
    (specs / "resp200.service.json").write_text('{"service_id": "abc"}\n')
    rename = os.rename

    def failing(source: Any, target: Any) -> None:
        if Path(source).name == "resp200.service.json" or Path(target) == specs / "resp200.json":
            raise OSError("disk")
        rename(source, target)

    monkeypatch.setattr(os, "rename", failing)
    with pytest.raises(OSError, match="disk") as caught:
        expand_in_place(specs / "resp200.json")
    (kept,) = (root / "specs").glob(".expand-*/*")
    assert "parameters" in kept.read_text()
    assert str(kept.parent) in "".join(caught.value.__notes__)


@pytest.mark.parametrize("what", ["directory", "broken link"])
@pytest.mark.parametrize("suffix", ["service", "override"])
def test_an_unreadable_companion_file_is_not_removed(tmp_path: Path, suffix: str, what: str) -> None:
    root = _make_repo(tmp_path)
    companion = root / "specs" / "unitysvc" / f"resp200.{suffix}.json"
    if what == "directory":
        companion.mkdir()
        (companion / "keep").write_text("mine")
    else:
        companion.symlink_to(root / "nowhere")
    before = _snapshot(root)

    with pytest.raises(ParamRenderError, match="not a file"):
        expand_in_place(root / "specs" / "unitysvc" / "resp200.json", force=True)
    assert _snapshot(root) == before
    assert companion.is_symlink() or companion.is_dir()
