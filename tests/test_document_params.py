"""Documents that read enrollment parameters: ``specs validate`` must agree with upload and ingest."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner
from unitysvc_core.parameter_usage import validate_required_parameter_usage

from unitysvc_sellers.specs import app
from unitysvc_sellers.storage import ContentHasher
from unitysvc_sellers.upload import _build_service_payload


def _service(root: Path, documents: dict[str, tuple[str, str]]) -> Path:
    """A service whose one channel requires ``zip``, read only by ``documents`` (file name -> category, text)."""
    folder = root / "specs" / "acme" / "alerts"
    folder.mkdir(parents=True)
    if not any(category == "connectivity_test" for category, _ in documents.values()):
        documents = {**documents, "probe.py": ("connectivity_test", "print('ok')\n")}
    time = "2026-01-01T00:00:00Z"
    params = {
        "schema": {"type": "object", "properties": {"zip": {"type": "string"}}, "required": ["zip"]},
        "testing_defaults": {"zip": "78701"},
    }
    access = {"object": "service:notify", "permissions": ["invoke"], "required": True, "justification": "Alerts you."}
    files = {
        "provider.json": {
            "name": "acme",
            "contact_email": "a@acme.example",
            "homepage": "https://acme.example",
            "status": "ready",
            "time_created": time,
        },
        "offering.json": {
            "name": "alerts",
            "summary": "Alerts",
            "description": "Alerts.",
            "status": "ready",
            "time_created": time,
            "upstream_access_config": {"default": {"customer_access_requests": [access], "params": params}},
        },
        "listing.json": {
            "name": "acme/alerts",
            "status": "ready",
            "time_created": time,
            "documents": {
                name: {"category": category, "file_path": name, "mime_type": "python"}
                for name, (category, _) in documents.items()
            },
        },
    }
    for name, data in files.items():
        (folder / name).write_text(json.dumps(data))
    for name, (_, text) in documents.items():
        (folder / name).write_text(text)
    return folder


def _validate(root: Path) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["validate", str(root)], env={"COLUMNS": "400"})
    return result.exit_code, result.output


@pytest.mark.parametrize(
    "source",
    ["# zip {{ params.zip }}\n", "# zip {{ params['zip'] }}\n"],
)
def test_upload_sends_a_script_template_that_reads_params_where_ingest_can_see_it(tmp_path, source):
    folder = _service(tmp_path, {"check.py.j2": ("connectivity_test", source)})

    _, offering, listing, _ = _build_service_payload(folder / "listing.json", client=ContentHasher())

    assert listing["documents"]["check.py.j2"]["file_content"] == source
    assert "external_url" not in listing["documents"]["check.py.j2"]
    assert validate_required_parameter_usage(listing, offering) == []
    assert _validate(tmp_path)[0] == 0


def test_a_script_template_without_params_is_still_uploaded_once_by_key(tmp_path):
    folder = _service(
        tmp_path,
        {
            "check.py.j2": ("connectivity_test", "# {{ params.zip }}\n"),
            "example.py.j2": ("code_example", "# {{ interface.base_url }}\n"),
        },
    )

    _, _, listing, _ = _build_service_payload(folder / "listing.json", client=ContentHasher())

    assert "external_url" in listing["documents"]["example.py.j2"]
    assert "file_content" not in listing["documents"]["example.py.j2"]


def test_validate_rejects_params_in_a_document_rendered_at_upload(tmp_path):
    _service(tmp_path, {"start.md.j2": ("getting_started", "Your zip is {{ params.zip }}.\n")})

    code, output = _validate(tmp_path)

    assert code == 1
    assert "start.md.j2" in output
    assert "rendered at upload" in output


def test_validate_rejects_a_reference_that_does_not_survive_rendering(tmp_path):
    _service(tmp_path, {"start.md.j2": ("getting_started", "{% if false %}{{ params.zip }}{% endif %}Hi.\n")})

    code, output = _validate(tmp_path)

    assert code == 1
    assert "used by neither the channel nor document content" in output
