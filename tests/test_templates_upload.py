"""``usvc seller templates upload`` and the service-model templates under ``docs/examples/templates/``."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from unitysvc_sellers.cli import app
from unitysvc_sellers.commands import templates as templates_cmd
from unitysvc_sellers.local_templates import read_parameter_schema
from unitysvc_sellers.template_files import check_rendered, prepare_template

TEMPLATES = Path(__file__).resolve().parents[1] / "docs" / "examples" / "templates"
NAMES = [
    "t1-ads-only",
    "t2-byoe",
    "t2-byok",
    "t2-metered-gateway",
    "t3-per-customer-gateway",
    "t4-hosted-app",
    "t5-me-services-app",
    "t6-billed-app",
    "t7-human-services",
]
TID = "11111111-1111-1111-1111-111111111111"
PRODUCTION = "https://seller.unitysvc.com/v1"


def test_one_template_per_model_and_variant():
    assert sorted(p.name for p in TEMPLATES.iterdir()) == NAMES


@pytest.mark.parametrize("name", NAMES)
def test_template_validates_in_a_repository(name, tmp_path, monkeypatch):
    shutil.copytree(TEMPLATES / name, tmp_path / "templates" / name)
    param = tmp_path / "specs" / "acme" / "one.json"
    param.parent.mkdir(parents=True)
    param.write_text(json.dumps({"template": name, "parameters": {}}))

    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["specs", "validate"])

    assert result.exit_code == 0, result.output
    assert "1 service folder(s) are valid" in " ".join(result.output.split())


@pytest.mark.parametrize(
    ("name", "parameters"),
    [
        ("t2-metered-gateway", {"upstream_api_key_secret": "", "price_per_million_tokens": "0.5"}),
        ("t2-byoe", {"customer_api_key_secret": ""}),
        ("t4-hosted-app", {"margin_factor": "1.2", "compose_url": "https://example.com/compose.yaml"}),
        ("t6-billed-app", {"read_address": False}),
    ],
)
def test_optional_branches_render(name, parameters):
    folder = TEMPLATES / name
    check_rendered(prepare_template(folder, read_parameter_schema(folder)), parameters)


class _Client:
    uploads: list[dict[str, Any]]
    stored: list[str]

    def __init__(self, **_: Any) -> None:
        self._client = object()
        self.templates = self

    def __enter__(self) -> "_Client":
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def upload(self, **body: Any) -> SimpleNamespace:
        self.uploads.append(body)
        return SimpleNamespace(template_id=TID, version="v1", created=True)


@pytest.fixture
def client(monkeypatch):
    _Client.uploads, _Client.stored = [], []

    def store(_client: Any, attachment: Any) -> str:
        _Client.stored.append(attachment.file_name)
        return f"key-{len(_Client.stored)}"

    monkeypatch.setattr(templates_cmd, "Client", _Client)
    monkeypatch.setattr(templates_cmd, "_upload_attachment", store)
    return _Client


def _upload(*folders: Path):
    args = ["templates", "upload", *map(str, folders), "--api-key", "k", "--base-url", PRODUCTION]
    result = CliRunner().invoke(app, args)
    return result, " ".join(result.output.split())


def test_upload_publishes_and_records_ids(client, tmp_path):
    folders = [Path(shutil.copytree(TEMPLATES / n, tmp_path / n)) for n in ("t1-ads-only", "t5-me-services-app")]

    result, output = _upload(*folders)

    assert result.exit_code == 0, result.output
    assert [u["name"] for u in client.uploads] == ["t1-ads-only", "t5-me-services-app"]
    assert client.stored == ["connectivity.py.j2"]
    assert "key-1" in client.uploads[1]["listing_template"]
    assert "file_path" not in client.uploads[1]["listing_template"]
    assert "new version v1" in output
    for folder in folders:
        assert json.loads((folder / "template_id.json").read_text()) == {"id": TID, "name": folder.name}


def test_upload_sends_nothing_when_a_folder_is_refused(client, tmp_path):
    good = Path(shutil.copytree(TEMPLATES / "t1-ads-only", tmp_path / "good"))
    bad = Path(shutil.copytree(TEMPLATES / "t1-ads-only", tmp_path / "bad"))
    (bad / "listing.json.j2").write_text("{% for x in y %}{% endfor %}")

    result, output = _upload(good, bad, tmp_path / "missing")

    assert result.exit_code == 1
    assert "For is not allowed" in output
    assert "not a directory" in output
    assert "Nothing was uploaded" in output
    assert not client.uploads
    assert not (good / "template_id.json").exists()


def test_upload_refuses_two_folders_with_one_name(client, tmp_path):
    folders = [Path(shutil.copytree(TEMPLATES / "t1-ads-only", tmp_path / p / "same")) for p in ("a", "b")]

    result, output = _upload(*folders)

    assert result.exit_code == 1 and "same template name" in output
    assert not client.uploads
