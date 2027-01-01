"""``specs upload`` sends local templates and parameters (unitysvc#3379), driven by a fake client."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from typer.testing import CliRunner
from unitysvc_core.preparation import content_key

from unitysvc_sellers import Client
from unitysvc_sellers.cli import app
from unitysvc_sellers.exceptions import NotFoundError
from unitysvc_sellers.local_templates import TemplateResolver, list_templates
from unitysvc_sellers.params_render import expand_param_file, materialized_param_specs, template_inputs
from unitysvc_sellers.specs import app as specs_app
from unitysvc_sellers.upload import catalog_fingerprints, upload_directory

PRODUCTION = "https://seller.unitysvc.com/v1"
STAGING = "https://seller.staging.test/v1"
TID = "11111111-1111-1111-1111-111111111111"
OTHER_TID = "22222222-2222-2222-2222-222222222222"

# Rendered by the platform only: the local renderer has no ``merge`` filter and no ``seller``.
OFFERING = (
    '{"name": "{{ model }}", "service_type": "llm", "summary": "A model", "description": "A model",'
    ' "status": "ready", "time_created": "2026-12-17T00:00:00Z",'
    ' "details": {{ {"context_length": none, "parameter_count": none, "links": {"homepage": "https://example.com"}}'
    ' | merge({"by": seller.name}) | tojson }}}'
)
LISTING = '{"name": "{{ service_name }}", "status": "ready", "time_created": "2026-12-17T00:00:00Z"}'
PROVIDER = (
    '{"name": "acme", "contact_email": "a@example.com", "homepage": "https://example.com",'
    ' "time_created": "2026-12-17T00:00:00Z"}'
)
SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string", "default": "m"},
        "service_name": {"type": "string", "default": "a/b"},
        "provider_name": {"type": "string", "default": "a"},
    },
}


class _Templates:
    def __init__(self) -> None:
        self.uploads: list[dict[str, Any]] = []
        self.gets: list[str] = []
        self.ids: dict[str, str] = {}
        self.next_id = TID
        self.created = True
        self.owned: list[dict[str, Any]] = []

    def upload(self, **body: Any) -> SimpleNamespace:
        self.uploads.append(body)
        return SimpleNamespace(template_id=self.next_id, version="v2", created=self.created)

    def get(self, reference: str) -> dict[str, Any]:
        self.gets.append(reference)
        if reference not in self.ids:
            raise NotFoundError("Service template not found", status_code=404)
        return {"id": self.ids[reference], "parameter_schema": SCHEMA}

    def list(self, skip: int = 0, limit: int = 500, owned: bool = False) -> dict[str, Any]:
        return {"data": self.owned[skip : skip + limit] if owned else []}


class _Services:
    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []
        self.direct: list[str] = []
        self.remote: list[SimpleNamespace] = []

    def create_from_template(self, template_id: str, **body: Any) -> SimpleNamespace:
        self.created.append({"template_id": template_id, **body})
        return SimpleNamespace(task_id=f"t{len(self.created)}")

    def upload(self, payload: dict[str, Any], auto_submit: bool = False) -> SimpleNamespace:
        self.direct.append(payload["data"]["listing_data"]["name"])
        return SimpleNamespace(task_id=f"d{len(self.direct)}")

    def iter_all(self, limit: int = 50) -> list[SimpleNamespace]:
        return self.remote


class _Client:
    def __init__(self, base_url: str = PRODUCTION) -> None:
        self._base_url = base_url
        self._client = object()
        self.templates = _Templates()
        self.services = _Services()
        self.tasks = self

    def wait(self, *task_ids: str, **kwargs: Any) -> dict[str, Any]:
        return {t: {"status": "completed", "result": {"service_id": f"svc-{t}"}} for t in task_ids}


def _write(path: Path, content: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def _repo(root: Path, *, services: tuple[str, ...] = ("acme/one", "acme/two"), listing: str = LISTING) -> Path:
    tdir = root / "templates" / "llm"
    _write(tdir / "offering.json.j2", OFFERING)
    _write(tdir / "listing.json.j2", listing)
    _write(tdir / "provider.json", PROVIDER)
    _write(tdir / "parameter_schema.json", SCHEMA)
    for name in services:
        _write(root / "specs" / f"{name}.json", {"template": "llm", "parameters": {"model": name.split("/")[1]}})
    return root


def _upload(client: _Client, root: Path, **kwargs: Any) -> Any:
    return upload_directory(client, root, task_poll_interval=0, **kwargs)


def _json(path: Path) -> Any:
    return json.loads(path.read_text())


def test_one_template_many_services(tmp_path: Path) -> None:
    root, client = _repo(tmp_path), _Client()
    _write(root / "specs" / "acme" / "one.override.json", {"parameters": {"model": "fixed"}})

    result = _upload(client, root)

    assert (result.services.success, result.services.failed) == (2, 0)
    [template] = client.templates.uploads
    assert template["name"] == "llm"
    assert template["offering_template"] == OFFERING
    assert template["provider_template"] == PROVIDER
    assert template["parameter_schema"] == SCHEMA
    assert template["template_id"] is None
    one = client.services.created[0]
    assert one["template_id"] == TID
    # Only declared path-derived values are sent ("name" is not declared).
    assert one["parameters"] == {"service_name": "acme/one", "provider_name": "acme", "model": "fixed"}
    assert _json(root / "templates" / "llm" / "template_id.json") == {"id": TID, "name": "llm"}
    assert _json(root / "specs" / "acme" / "one.service.json") == {"service_id": "svc-t1"}


def test_render_copy_uploads_without_rendering_and_keeps_the_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client = _repo(tmp_path), _Client()
    monkeypatch.chdir(root)
    with materialized_param_specs(root, for_upload=True) as rendered:
        assert rendered == []
        result = _upload(client, Path.cwd())

    assert result.services.success == 2
    assert _json(root / "templates" / "llm" / "template_id.json") == {"id": TID, "name": "llm"}
    assert _json(root / "specs" / "acme" / "two.service.json") == {"service_id": "svc-t2"}


@pytest.mark.parametrize(("base_url", "kept"), [(STAGING, TID), (PRODUCTION, OTHER_TID)])
def test_only_production_replaces_committed_ids(tmp_path: Path, base_url: str, kept: str) -> None:
    root, client = _repo(tmp_path, services=("acme/one",)), _Client(base_url)
    sidecar = _write(root / "templates" / "llm" / "template_id.json", {"id": TID, "name": "llm"})
    _write(root / "specs" / "acme" / "one.service.json", {"service_id": "committed"})
    client.templates.next_id = OTHER_TID

    _upload(client, root)

    assert client.templates.uploads[0]["template_id"] == TID
    assert client.services.created[0]["template_id"] == OTHER_TID
    assert client.services.created[0]["service_id"] == "committed"
    assert _json(sidecar)["id"] == kept


@pytest.mark.parametrize(
    ("schema", "message"),
    [(None, "missing parameter_schema.json"), ({"properties": {"model": {}}}, "needs a 'default'")],
)
def test_schema_with_defaults_is_required(tmp_path: Path, schema: Any, message: str) -> None:
    root, client = _repo(tmp_path), _Client()
    path = root / "templates" / "llm" / "parameter_schema.json"
    path.unlink() if schema is None else _write(path, schema)

    result = _upload(client, root)

    assert result.services.failed == 2
    assert all(message in e["error"] for e in result.services.errors)
    assert not client.templates.uploads and not client.services.created and not client.services.direct


def test_state_follows_the_authored_files(tmp_path: Path) -> None:
    root, client = _repo(tmp_path), _Client()
    state = tmp_path / "state.json"

    def sent() -> int:
        before = len(client.services.created)
        _upload(client, root, state_path=state, verify_remote=False)
        return len(client.services.created) - before

    assert sent() == 2
    assert sent() == 0  # the template_id.json the first run wrote is not a change
    _write(root / "specs" / "acme" / "one.override.json", {"parameters": {"model": "x"}})
    assert sent() == 1
    _write(root / "templates" / "llm" / "listing.json.j2", LISTING + "\n")
    assert sent() == 2
    _write(root / "templates" / "llm" / "parameter_schema.json", json.dumps(SCHEMA, indent=4))
    assert sent() == 2


def test_fingerprints_are_those_of_the_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, client = _repo(tmp_path), _Client()
    monkeypatch.chdir(root)
    with materialized_param_specs(root, for_upload=True):
        baseline = catalog_fingerprints(Path.cwd())
        result = _upload(client, Path.cwd(), baseline=baseline)
    assert result.services.skipped == 2
    assert not client.templates.uploads


@pytest.mark.parametrize("pinned", [False, True])
def test_external_reference(tmp_path: Path, pinned: bool) -> None:
    reference = f"other/llm:{TID}" if pinned else "other/llm"
    (tmp_path / "templates").mkdir()
    _write(tmp_path / "specs" / "acme" / "one.json", {"template": reference, "parameters": {}})
    client, state = _Client(), tmp_path / "state.json"
    client.templates.ids[reference] = TID

    for _ in range(2):
        _upload(client, tmp_path, state_path=state, verify_remote=False)
    assert [c["template_id"] for c in client.services.created] == [TID]
    assert client.services.created[0]["parameters"] == {"service_name": "acme/one", "provider_name": "acme"}

    client.templates.ids[reference] = OTHER_TID  # a newer version of the unpinned name
    _upload(client, tmp_path, state_path=state, verify_remote=False)
    assert len(client.services.created) == (1 if pinned else 2)


def test_unknown_reference_fails(tmp_path: Path) -> None:
    (tmp_path / "templates").mkdir()
    _write(tmp_path / "specs" / "acme" / "one.json", {"template": "other/llm", "parameters": {}})

    result = _upload(_Client(), tmp_path)

    assert "was not found" in result.services.errors[0]["error"]


@pytest.mark.parametrize("created", [True, False])
def test_warns_about_services_left_on_an_older_version(tmp_path: Path, created: bool) -> None:
    root, client = _repo(tmp_path), _Client()
    client.templates.created = created
    client.templates.owned = [{"name": "llm", "version": "v1"}, {"name": "llm", "version": "v2"}]
    client.services.remote = [
        SimpleNamespace(name="acme/one", managed_by_template="llm v1"),  # in this run
        SimpleNamespace(name="acme/old", managed_by_template="llm v1"),
        SimpleNamespace(name="acme/new", managed_by_template="llm v2"),
        SimpleNamespace(name="acme/direct", managed_by_template=None),
    ]

    result = _upload(client, root, name="acme/one")

    warnings = [n for n in result.notes if "older" in n]
    if created:
        assert len(warnings) == 1 and warnings[0].endswith(": acme/old")
    else:
        assert not warnings


@respx.mock
def test_templates_upload_request() -> None:
    route = respx.post(f"{PRODUCTION}/templates").mock(
        return_value=httpx.Response(
            200, json={"template_id": TID, "name": "llm", "version": "v", "status": "active", "created": True}
        )
    )
    with Client(api_key="svcpass_test", base_url=PRODUCTION) as client:
        response = client.templates.upload(
            name="llm", offering_template="{}", listing_template="{}", provider_template="{}", parameter_schema={}
        )

    assert str(response.template_id) == TID
    assert json.loads(route.calls.last.request.content) == {
        "name": "llm",
        "offering_template": "{}",
        "listing_template": "{}",
        "provider_template": "{}",
        "parameter_schema": {},
        "constants": {},
        "template_id": None,
    }


@respx.mock
def test_qualified_reference_and_owned_list_over_the_wire() -> None:
    template = {
        "id": TID,
        "name": "llm",
        "version": "v1",
        "display_name": "LLM",
        "service_type": "llm",
        "status": "active",
        "account_name": "other",
        "parameter_schema": SCHEMA,
    }
    get = respx.get(url__regex=rf"{PRODUCTION}/templates/other.*").mock(return_value=httpx.Response(200, json=template))
    listing = respx.get(f"{PRODUCTION}/templates").mock(
        return_value=httpx.Response(200, json={"data": [template], "count": 1})
    )
    with Client(api_key="svcpass_test", base_url=PRODUCTION) as client:
        resolved = TemplateResolver(client).resolve("other/llm")
        [owned] = list_templates(client, owned=True)

    assert (resolved.id, resolved.parameter_schema) == (TID, SCHEMA)
    assert get.calls.last.request.url.path.endswith("/templates/other/llm")
    assert owned["version"] == "v1"
    assert listing.calls.last.request.url.params["owned"] == "true"


@respx.mock
def test_cli_upload_sends_the_template_and_parameters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path, services=("acme/one",))
    monkeypatch.chdir(root)
    respx.post(f"{PRODUCTION}/templates").mock(
        return_value=httpx.Response(
            200, json={"template_id": TID, "name": "llm", "version": "v", "status": "active", "created": False}
        )
    )
    create = respx.post(f"{PRODUCTION}/services/from-template").mock(
        return_value=httpx.Response(202, json={"task_id": "t1", "status": "queued", "message": "q"})
    )
    done = {"task_id": "t1", "state": "SUCCESS", "status": "completed", "result": {"service_id": OTHER_TID}}
    respx.get(url__startswith=f"{PRODUCTION}/tasks/").mock(return_value=httpx.Response(200, json={"t1": done}))
    respx.post(f"{PRODUCTION}/tasks/batch-status").mock(return_value=httpx.Response(200, json={"t1": done}))

    result = CliRunner().invoke(
        specs_app, ["upload", "--api-key", "svcpass_test", "--base-url", PRODUCTION], catch_exceptions=False
    )

    assert result.exit_code == 0, result.output
    assert json.loads(create.calls.last.request.content)["template_id"] == TID
    assert _json(root / "templates" / "llm" / "template_id.json") == {"id": TID, "name": "llm"}
    assert _json(root / "specs" / "acme" / "one.service.json") == {"service_id": OTHER_TID}


S3 = "${UNITYSVC_S3_BASE_URL}"
OFFERING_JSON = {
    "name": "{{ model }}",
    "service_type": "llm",
    "summary": "A model",
    "description": "A model",
    "details": {"context_length": None, "parameter_count": None, "links": {"homepage": "https://example.com"}},
    "status": "ready",
    "time_created": "2026-12-17T00:00:00Z",
}
PROVIDER_JSON = {
    "name": "acme",
    "contact_email": "a@example.com",
    "homepage": "https://example.com",
    "logo": "logo.png",
    "time_created": "2026-12-17T00:00:00Z",
}


def _files_repo(root: Path, *, extra: str = "", parameters: dict[str, Any] | None = None) -> Path:
    """A template naming files in a body literal, in provider.json and in a parameter."""
    listing = (
        '{"name": "{{ service_name }}", "status": "ready", "time_created": "2026-12-17T00:00:00Z",'
        ' "documents": {{ ({"Usage": {"category": "getting_started", "mime_type": "markdown",'
        ' "file_path": "usage.md"}} | merge(docs | default({}, true))) | tojson }}' + extra + "}"
    )
    schema = {
        "type": "object",
        "properties": {**SCHEMA["properties"], "docs": {"type": ["object", "null"], "default": None}},
    }
    tdir = root / "templates" / "llm"
    _write(tdir / "offering.json.j2", OFFERING_JSON)
    _write(tdir / "listing.json.j2", listing)
    _write(tdir / "provider.json", PROVIDER_JSON)
    _write(tdir / "parameter_schema.json", schema)
    _write(tdir / "usage.md", "![i](logo.png)")
    _write(tdir / "logo.png", "png")
    _write(tdir / "check.sh.j2", "echo {{ service_base_url }}")
    probe = {"category": "connectivity_test", "file_path": "check.sh.j2", "mime_type": "bash"}
    _write(
        root / "specs" / "acme" / "one.json",
        {"template": "llm", "parameters": {"model": "one", **(parameters or {"docs": {"Check": probe}})}},
    )
    return root


def _fake_storage(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    stored: dict[str, Any] = {}

    def upload(client: Any, attachment: Any) -> str:
        key = content_key(attachment)
        stored[key] = attachment
        return key

    monkeypatch.setattr("unitysvc_sellers.upload._upload_attachment", upload)
    return stored


def _snapshot(root: Path) -> dict[Path, bytes]:
    return {
        p: p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.name.endswith(("_id.json", ".service.json"))
    }


def test_local_files_are_sent_by_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, client = _files_repo(tmp_path), _Client()
    stored = _fake_storage(monkeypatch)
    before = _snapshot(root)
    monkeypatch.chdir(root)

    validated = CliRunner().invoke(app, ["specs", "validate"], env={"COLUMNS": "300"})
    assert validated.exit_code == 0, validated.output
    with materialized_param_specs(root, for_upload=True) as rendered:
        assert rendered == []
        result = _upload(client, Path.cwd())

    assert (result.services.success, result.services.failed) == (1, 0), result.services.errors
    assert not client.services.direct
    assert _snapshot(root) == before
    keys = {a.file_name: key for key, a in stored.items()}
    assert set(keys) == {"usage.md", "logo.png", "check.sh.j2"}
    # The Markdown is stored with its asset's URL; a Jinja template keeps the ``.j2`` that marks it.
    assert stored[keys["usage.md"]].content == f"![i]({S3}/{keys['logo.png']})".encode()
    assert keys["check.sh.j2"].endswith(".j2")
    [template] = client.templates.uploads
    assert f'"external_url": "{S3}/{keys["usage.md"]}"' in template["listing_template"]
    assert "file_path" not in "".join(template[k] for k in ("listing_template", "provider_template"))
    logo = json.loads(template["provider_template"])["documents"]["Company Logo"]
    assert logo["external_url"] == f"{S3}/{keys['logo.png']}"
    sent = client.services.created[0]["parameters"]["docs"]["Check"]
    assert sent == {"category": "connectivity_test", "mime_type": "bash", "external_url": f"{S3}/{keys['check.sh.j2']}"}


def test_local_render_keeps_the_files(tmp_path: Path) -> None:
    root = _files_repo(tmp_path)

    folder = expand_param_file(root / "specs" / "acme" / "one.json")

    documents = _json(folder / "listing.json")["documents"]
    assert documents["Usage"]["file_path"] == "usage.md"
    assert documents["Check"]["file_path"] == "check.sh.j2"
    assert (folder / "check.sh.j2").is_file()


def test_editing_a_named_file_changes_what_is_sent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, client = _files_repo(tmp_path), _Client()
    _fake_storage(monkeypatch)
    _write(root / "docs" / "shared.sh.j2", "echo shared")
    probe = {"category": "connectivity_test", "file_path": "../../docs/shared.sh.j2"}
    _write(
        root / "specs" / "acme" / "one.json", {"template": "llm", "parameters": {"model": "one", "docs": {"C": probe}}}
    )
    state = tmp_path / "state.json"

    def sent() -> int:
        before = len(client.services.created)
        result = _upload(client, root, state_path=state, verify_remote=False)
        assert not result.services.failed, result.services.errors
        return len(client.services.created) - before

    assert (sent(), sent()) == (1, 0)
    _write(root / "docs" / "shared.sh.j2", "echo changed")
    assert sent() == 1
    body = client.templates.uploads[-1]["listing_template"]
    _write(root / "templates" / "llm" / "usage.md", "changed")
    assert sent() == 1
    assert client.templates.uploads[-1]["listing_template"] != body


@pytest.mark.parametrize(
    ("extra", "parameters", "message"),
    [
        ("", {"docs": {"d": {"category": "connectivity_test", "file_path": "missing.sh"}}}, "File not found"),
        ("", {"docs": {"d": {"category": "connectivity_test", "file_path": "../../../../etc/passwd"}}}, "outside"),
        ("", {"docs": {"d": {"category": "connectivity_test", "file_path": "/etc/passwd"}}}, "Absolute"),
        ("", {"docs": {"d": {"category": "other", "file_path": "check.sh.j2"}}}, "can be Jinja templates"),
        (', "x": {"file_path": "{{ model }}.md"}', None, "cannot attach files"),
        (', "x": {"file_content": "text"}', None, "cannot attach files"),
        (', "logo": "logo.png"', None, "cannot attach files"),
    ],
)
def test_what_cannot_be_represented_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: str, parameters: Any, message: str
) -> None:
    root, client = _files_repo(tmp_path, extra=extra, parameters=parameters), _Client()
    stored = _fake_storage(monkeypatch)
    monkeypatch.chdir(root)

    validated = CliRunner().invoke(app, ["specs", "validate"], env={"COLUMNS": "400"})
    with materialized_param_specs(root, for_upload=True):
        result = _upload(client, Path.cwd())

    assert validated.exit_code != 0 and message in validated.output, validated.output
    assert message in result.services.errors[0]["error"]
    assert not stored and not client.templates.uploads and not client.services.created


@pytest.mark.parametrize("location", ["body", "default", "logo"])
@pytest.mark.parametrize("kind", ["absolute", "traversal", "escape"])
def test_template_paths_are_confined(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, location: str, kind: str) -> None:
    root = _files_repo(tmp_path)
    tdir = root / "templates" / "llm"
    outside = _write(root / "docs" / "other.png", "outside")
    (tdir / "link.png").symlink_to("../../docs/other.png")
    ref = {"absolute": str(outside), "traversal": "assets/../logo.png", "escape": "link.png"}[kind]
    if location == "logo":
        _write(tdir / "provider.json", {**PROVIDER_JSON, "logo": ref})
    elif location == "body":
        body = tdir / "listing.json.j2"
        _write(body, body.read_text().replace("usage.md", ref))
    else:
        schema = tdir / "parameter_schema.json"
        data = _json(schema)
        data["properties"]["docs"]["default"] = {"Other": {"file_path": ref}}
        _write(schema, data)

    stored = _fake_storage(monkeypatch)
    monkeypatch.chdir(root)
    validated = CliRunner().invoke(app, ["specs", "validate"], env={"COLUMNS": "400"})
    with materialized_param_specs(root, for_upload=True):
        result = _upload(_Client(), Path.cwd())
    message = "outside" if kind == "escape" else "relative path inside"
    assert validated.exit_code == 1 and message in validated.output, validated.output
    assert result.services.failed == 1 and message in result.services.errors[0]["error"]
    assert not stored


def test_shared_preparation_and_schema_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from unitysvc_sellers import upload

    root, client = _files_repo(tmp_path), _Client()
    tdir = root / "templates" / "llm"
    _write(root / "specs" / "acme" / "two.json", {"template": "llm", "parameters": {"model": "two"}})
    _write(root / "docs" / "default.sh.j2", "wrong")
    _write(tdir / "assets" / "real.sh.j2", "echo default")
    (tdir / "assets" / "default.sh.j2").symlink_to(tdir / "assets" / "real.sh.j2")
    schema = tdir / "parameter_schema.json"
    data = _json(schema)
    data["properties"]["docs"]["default"] = {
        "Check": {"category": "connectivity_test", "mime_type": "bash", "file_path": "assets/default.sh.j2"}
    }
    _write(schema, data)
    original = upload.prepare_template
    prepared = []
    stored = []

    def prepare(directory: Path, schema: dict[str, Any]) -> Any:
        prepared.append(directory)
        return original(directory, schema)

    def store(client: Any, attachment: Any) -> str:
        stored.append(attachment)
        return "docs/" + content_key(attachment)

    monkeypatch.setattr(upload, "prepare_template", prepare)
    monkeypatch.chdir(root)
    before = _snapshot(root)
    validated = CliRunner().invoke(app, ["specs", "validate"], env={"COLUMNS": "400"})
    assert validated.exit_code == 0, validated.output
    expanded = expand_param_file(root / "specs" / "acme" / "two.json")
    assert (expanded / "assets" / "default.sh.j2").read_text() == "echo default"
    monkeypatch.setattr(upload, "_upload_attachment", store)
    result = _upload(client, root, state_path=root / "state.json", verify_remote=False)
    assert result.services.success == 2, result.services.errors
    assert prepared == [tdir]
    assert len(stored) == 4
    keys = {a.file_name: f"{S3}/docs/{content_key(a)}" for a in stored}
    [template] = client.templates.uploads
    default = template["parameter_schema"]["properties"]["docs"]["default"]["Check"]
    assert default["external_url"] == keys["default.sh.j2"]
    assert "file_path" not in default and any(a.content == b"echo default" for a in stored)
    assert any(a.content == f"![i]({keys['logo.png']})".encode() for a in stored)
    assert keys["usage.md"] in template["listing_template"]
    sent = {service["name"]: service["parameters"] for service in client.services.created}
    assert sent["acme/one"]["docs"]["Check"]["external_url"] == keys["check.sh.j2"]
    assert "docs" not in sent["acme/two"]
    assert all(p.read_bytes() == content for p, content in before.items())
    _write(tdir / "assets" / "real.sh.j2", "echo changed")
    result = _upload(client, root, state_path=root / "state.json", verify_remote=False)
    assert result.services.success == 2


def test_symlinked_template_bodies_are_part_of_the_fingerprint(tmp_path: Path) -> None:
    """Templates split by service type link their bodies to one shared copy."""
    shared = tmp_path / "templates"
    linked = shared / "embedding"
    linked.mkdir(parents=True)
    for name in ("offering.json.j2", "listing.json.j2", "provider.json"):
        (shared / name).write_text(f"{name} v1", encoding="utf-8")
        (linked / name).symlink_to(Path("..") / name)
    (linked / "parameter_schema.json").write_text("{}", encoding="utf-8")

    before = template_inputs(linked)
    (shared / "offering.json.j2").write_text("offering.json.j2 v2", encoding="utf-8")

    assert {p.name for p in before} == {"offering.json.j2", "listing.json.j2", "provider.json", "parameter_schema.json"}
    assert template_inputs(linked) != before
