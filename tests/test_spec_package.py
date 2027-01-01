"""Spec ZIPs: ``specs pack | unpack | upload | download`` and the fingerprint of authored files (#3372)."""

from __future__ import annotations

import io
import json
import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner
from unitysvc_core.utils import find_files_by_pattern as core_find_files

from tests.test_pooled_services import _pooled_service
from unitysvc_sellers import Client, package_commands
from unitysvc_sellers.cli import app
from unitysvc_sellers.exceptions import NotFoundError, ValidationError
from unitysvc_sellers.spec_package import (
    SpecPackageError,
    discover_spec_zips,
    pack_service,
    read_spec_zip,
    write_spec_zip,
)
from unitysvc_sellers.upload import UploadResult, catalog_layout_conflicts, upload_directory
from unitysvc_sellers.utils import find_files_by_pattern

PRODUCTION = "https://seller.unitysvc.com/v1"
STAGING = "https://seller.staging.unitysvc.com/v1"

PNG = b"\x89PNG\r\n\x1a\n\x00\xff\r\n binary"


def _write_service(repo: Path, name: str = "acme/chat", *, shared: bool = True) -> Path:
    """A service whose documents include files shared from outside its folder."""
    provider, service = name.split("/")
    folder = repo / "specs" / provider / service
    folder.mkdir(parents=True)
    time = "2026-01-01T00:00:00Z"
    (folder / "provider.toml").write_bytes(
        (
            f'name = "{provider}"\ndisplay_name = "Acme"\ncontact_email = "a@example.com"\n'
            f'homepage = "https://example.com"\nstatus = "ready"\ntime_created = "{time}"\n'
        ).encode()
    )
    offering = {
        "time_created": time,
        "name": name,
        "service_type": "llm",
        "summary": "Summary.",
        "description": "Description.",
        "details": {"context_length": 1, "parameter_count": 1},
        "upstream_access_config": {"default": {"access_method": "http", "base_url": "https://api.example.com/v1"}},
        "status": "ready",
    }
    (folder / "offering.json").write_text(json.dumps(offering, indent=4))
    documents: dict[str, Any] = {
        "Connectivity test": {"category": "connectivity_test", "mime_type": "python", "file_path": "check.py"},
    }
    if shared:
        documents["Tutorial"] = {
            "category": "getting_started",
            "mime_type": "markdown",
            "file_path": "../../../docs/tutorial.md",
            "is_public": True,
        }
    listing = {
        "time_created": time,
        "name": name,
        "status": "ready",
        "user_access_interfaces": {
            "default": {"access_method": "http", "base_url": f"${{API_GATEWAY_BASE_URL}}/{name}"}
        },
        "documents": documents,
    }
    (folder / "listing.json").write_text(json.dumps(listing, indent=2))
    (folder / "check.py").write_bytes(b"print('ok')\r\n")

    docs = repo / "docs"
    (docs / "img").mkdir(parents=True, exist_ok=True)
    (docs / "tutorial.md").write_bytes(b"# Tutorial\r\n\r\n![logo](img/logo.png)\r\n")
    (docs / "img" / "logo.png").write_bytes(PNG)
    return folder


@pytest.fixture(autouse=True)
def _no_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Direct JSON uploads store their attachments first."""
    monkeypatch.setattr("unitysvc_sellers.storage.upload_bytes", lambda client, data, name, mime: f"key-{name}")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class _Platform:
    """The seller API as far as ``upload_directory`` uses it, keeping what each ZIP upload holds."""

    def __init__(self, base_url: str = PRODUCTION) -> None:
        self._base_url = base_url
        self._client = object()
        self.services = self
        self.tasks = self
        self.zips: list[tuple[str, dict[str, bytes], dict[str, Any] | None]] = []
        self.direct: list[dict[str, Any]] = []
        self.results: dict[str, dict[str, Any]] = {}
        self.extra_result: dict[str, Any] = {}
        self.names: set[str] = set()

    def _queue(self, name: str) -> SimpleNamespace:
        task_id = f"task-{len(self.results) + 1}"
        self.names.add(name)
        self.results[task_id] = {"service_id": f"id-{name}", "status": "created", **self.extra_result}
        return SimpleNamespace(task_id=task_id)

    def upload_specs(
        self, specs: bytes, *, service_status: dict[str, Any] | None, auto_submit: bool
    ) -> SimpleNamespace:
        files = read_spec_zip(specs)
        name = json.loads(files["listing.json"])["name"]
        self.zips.append((name, files, service_status))
        return self._queue(name)

    def upload(self, payload: dict[str, Any], *, auto_submit: bool) -> SimpleNamespace:
        self.direct.append(payload)
        return self._queue(payload["data"]["listing_data"]["name"])

    def upload_pooled_service(self, payload: dict[str, Any]) -> SimpleNamespace:
        return self._queue(payload["service_data"]["listing_data"]["name"])

    def iter_all(self, limit: int = 200) -> list[SimpleNamespace]:
        return [SimpleNamespace(name=name) for name in self.names]

    def wait(self, *task_ids: str, **_: Any) -> dict[str, dict[str, Any]]:
        return {task_id: {"status": "completed", "result": self.results[task_id]} for task_id in task_ids}


def _upload(platform: _Platform, root: Path, **kwargs: Any) -> Any:
    result = upload_directory(platform, root, **kwargs)  # type: ignore[arg-type]
    assert not result.services.errors, result.services.errors
    return result


# ---------------------------------------------------------------------------
# Packing
# ---------------------------------------------------------------------------


class TestPack:
    def test_takes_only_dependencies_and_leaves_the_originals(self, repo: Path) -> None:
        folder = _write_service(repo)
        (folder / "service.json").write_text('{"service_id": "id-1"}')
        (folder / ".env").write_text("SECRET=1")
        (folder / "update_services.py").write_text("# generator")
        before = _snapshot(repo)

        files = pack_service(folder)

        assert set(files) == {
            "provider.toml",
            "offering.json",
            "listing.json",
            "check.py",
            "shared/docs/tutorial.md",
            "shared/docs/img/logo.png",
        }
        assert _snapshot(repo) == before
        # Only the reference changes, in the copy; every other byte is as authored.
        assert files["listing.json"] == (folder / "listing.json").read_bytes().replace(
            b"../../../docs/tutorial.md", b"shared/docs/tutorial.md"
        )
        assert files["check.py"] == b"print('ok')\r\n"
        assert files["shared/docs/tutorial.md"] == (repo / "docs" / "tutorial.md").read_bytes()

    def test_rewrites_links_between_a_folder_file_and_shared_files(self, repo: Path) -> None:
        folder = _write_service(repo, shared=False)
        listing = json.loads((folder / "listing.json").read_text())
        listing["documents"]["Notes"] = {"category": "getting_started", "mime_type": "markdown", "file_path": "n.md"}
        (folder / "listing.json").write_text(json.dumps(listing))
        (folder / "n.md").write_text("![logo](../../../docs/img/logo.png)\n[site](/pricing)\n")

        files = pack_service(folder)

        assert files["n.md"] == b"![logo](shared/docs/img/logo.png)\n[site](/pricing)\n"
        assert files["shared/docs/img/logo.png"] == PNG

    def test_an_unrelated_shared_folder_is_not_overwritten(self, repo: Path) -> None:
        folder = _write_service(repo)
        (folder / "shared").mkdir()
        (folder / "shared" / "own.txt").write_text("own")
        listing = json.loads((folder / "listing.json").read_text())
        listing["documents"]["Own"] = {
            "category": "getting_started",
            "mime_type": "text",
            "file_path": "shared/own.txt",
        }
        (folder / "listing.json").write_text(json.dumps(listing))

        files = pack_service(folder)

        assert files["shared/own.txt"] == b"own"
        assert "shared-2/docs/tutorial.md" in files

    @pytest.mark.parametrize("target", [".env", "server.pem", "service.json"])
    def test_a_reference_to_a_private_file_is_refused(self, repo: Path, target: str) -> None:
        folder = _write_service(repo, shared=False)
        (folder / target).write_text("{}")
        listing = json.loads((folder / "listing.json").read_text())
        listing["documents"]["X"] = {"category": "getting_started", "mime_type": "text", "file_path": target}
        (folder / "listing.json").write_text(json.dumps(listing))

        with pytest.raises(SpecPackageError, match="never packed"):
            pack_service(folder)

    def test_recompressing_gives_the_same_files(self) -> None:
        files = {"b/c.txt": b"1" * 1000, "a.txt": b"2"}
        assert write_spec_zip(files) == write_spec_zip(dict(reversed(list(files.items()))))
        assert read_spec_zip(write_spec_zip(files)) == files

    @pytest.mark.parametrize("entry", ["../x", "/x", "a//b", "a\\b"])
    def test_unsafe_entries_are_refused(self, entry: str) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(zipfile.ZipInfo(entry), b"x")
        with pytest.raises(SpecPackageError):
            read_spec_zip(buffer.getvalue())


# ---------------------------------------------------------------------------
# Discovery and layouts
# ---------------------------------------------------------------------------


class TestDiscovery:
    def test_ignores_other_zips_and_stops_inside_a_service(self, repo: Path) -> None:
        folder = _write_service(repo)
        specs = repo / "specs"
        for path in (
            specs / "acme" / "other.spec.zip",
            specs / "acme" / "data.zip",
            folder / "inner.spec.zip",
            repo / "packed" / "acme" / "chat.spec.zip",
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")
        (folder / "fixtures").mkdir()
        (folder / "fixtures" / "listing.json").write_text('{"name": "not/a-service"}')

        assert discover_spec_zips(repo) == [specs / "acme" / "other.spec.zip"]
        assert [p for p, _, _ in find_files_by_pattern(repo, "listing_v1")] == [folder / "listing.json"]

    @pytest.mark.parametrize("second", ["zip", "param"])
    def test_two_layouts_fail_before_anything_is_sent(self, repo: Path, second: str) -> None:
        folder = _write_service(repo)
        _write_service(repo, "acme/other")
        if second == "zip":
            (repo / "specs" / "acme" / "chat.spec.zip").write_bytes(write_spec_zip(pack_service(folder)))
        else:
            (repo / "specs" / "acme" / "chat.json").write_text('{"template": "llm", "parameters": {}}')
        platform = _Platform()

        with pytest.raises(ValueError, match="two layouts"):
            upload_directory(platform, repo, name="acme/other")  # type: ignore[arg-type]

        assert platform.zips == [] and platform.direct == []


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------


class TestUpload:
    def test_folders_go_as_zip_unless_no_source(self, repo: Path) -> None:
        folder = _write_service(repo)
        platform = _Platform()

        result = _upload(platform, repo, no_source=True)
        assert len(platform.direct) == 1 and platform.zips == [] and result.notes == []

        _upload(platform, repo)
        (name, files, status) = platform.zips[0]
        assert name == "acme/chat" and files == pack_service(folder)
        assert status == {"service_id": "id-acme/chat", "status": "created"}

    def test_a_zip_is_sent_as_it_is_and_its_id_written_beside_it(self, repo: Path, tmp_path: Path) -> None:
        folder = _write_service(repo)
        content = write_spec_zip(pack_service(folder))
        shutil.rmtree(folder)
        archive = repo / "specs" / "acme" / "chat.spec.zip"
        archive.write_bytes(content)
        platform = _Platform()

        _upload(platform, repo)

        assert platform.zips[0][1] == read_spec_zip(content)
        sidecar = archive.with_name("chat.service.json")
        assert json.loads(sidecar.read_text())["service_id"] == "id-acme/chat"
        assert archive.read_bytes() == content

    def test_one_zip_reaches_two_targets_through_two_sidecars(self, repo: Path) -> None:
        archive = repo / "chat.spec.zip"
        archive.write_bytes(write_spec_zip(pack_service(_write_service(repo))))
        production, staging = archive.with_name("chat.service.json"), repo / "staging.service.json"
        production.write_text('{"service_id": "prod-id"}')
        platform = _Platform(STAGING)

        _upload(platform, repo, bundle=archive, sidecar=staging)
        assert platform.zips[-1][2] is None
        assert json.loads(staging.read_text())["service_id"] == "id-acme/chat"
        assert json.loads(production.read_text()) == {"service_id": "prod-id"}

        _upload(_Platform(), repo, bundle=archive)
        assert json.loads(production.read_text())["service_id"] == "id-acme/chat"

    @pytest.mark.parametrize("no_source", [False, True])
    def test_staging_never_writes_over_a_committed_id(self, repo: Path, no_source: bool) -> None:
        folder = _write_service(repo)
        sidecar = folder / "service.json"
        sidecar.write_text('{"service_id": "prod-id"}')
        platform = _Platform(STAGING)

        result = _upload(platform, repo, no_source=no_source)

        assert result.services.success == 1
        assert sidecar.read_text() == '{"service_id": "prod-id"}'

    def test_a_failure_after_the_save_is_reported_not_counted(self, repo: Path) -> None:
        _write_service(repo)
        platform = _Platform()
        platform.extra_result = {"post_commit_errors": ["routing cache unavailable"]}

        result = _upload(platform, repo)

        assert result.services.success == 1 and result.services.failed == 0
        assert "routing cache unavailable" in result.notes[0]
        sidecar = json.loads((repo / "specs" / "acme" / "chat" / "service.json").read_text())
        assert "post_commit_errors" not in sidecar

    def test_files_the_platform_refuses_fail_their_task(self, repo: Path) -> None:
        folder = _write_service(repo)
        platform = _Platform()
        problem = "Invalid spec files: listing: name: Field required"
        platform.wait = lambda *ids, **kwargs: {i: {"status": "failed", "error": problem} for i in ids}

        result = upload_directory(platform, repo)  # type: ignore[arg-type]

        assert (result.services.success, result.services.failed) == (0, 1)
        assert result.services.errors[0]["error"] == problem
        assert not (folder / "service.json").exists()

    def test_a_zip_holding_an_identity_file_is_not_sent(self, repo: Path) -> None:
        files = pack_service(_write_service(repo))
        archive = repo / "chat.spec.zip"
        archive.write_bytes(write_spec_zip({**files, "service.json": b"{}"}))
        platform = _Platform()

        result = upload_directory(platform, repo, bundle=archive)  # type: ignore[arg-type]

        assert platform.zips == []
        assert "service.json" in result.services.errors[0]["error"]


class TestNoSource:
    def test_a_zip_is_refused_before_anything_is_sent(self, repo: Path) -> None:
        _write_service(repo, "acme/other")
        archive = repo / "specs" / "acme" / "chat.spec.zip"
        archive.write_bytes(write_spec_zip(pack_service(_write_service(repo))))
        shutil.rmtree(repo / "specs" / "acme" / "chat")
        platform = _Platform()

        for kwargs in ({}, {"bundle": archive}):
            with pytest.raises(ValueError, match="--no-source cannot send a spec ZIP"):
                upload_directory(platform, repo, no_source=True, **kwargs)  # type: ignore[arg-type]

        assert platform.zips == [] and platform.direct == []

    def test_param_files_are_sent_as_before_and_said_so(self, repo: Path) -> None:
        params = repo / "specs" / "acme" / "gen.json"
        params.parent.mkdir(parents=True)
        params.write_text('{"template": "llm", "parameters": {}}')

        result = upload_directory(_Platform(), repo, no_source=True)  # type: ignore[arg-type]

        assert "template and parameters" in result.notes[0] and "acme/gen" in result.notes[0]

    @pytest.mark.parametrize("flags", [[], ["--no-source"]])
    def test_the_flag_reaches_the_upload_and_since(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
    ) -> None:
        seen: dict[str, Any] = {}

        def upload(self: Client, data_dir: Path, **kwargs: Any) -> Any:
            seen["upload"] = kwargs["no_source"]
            return UploadResult()

        def since(ref: str, directory: Path, *, no_source: bool) -> tuple[dict[str, Any], str]:
            seen["since"] = no_source
            return {}, "0" * 40

        monkeypatch.setattr(Client, "upload", upload)
        monkeypatch.setattr("unitysvc_sellers.since.fingerprints_since", since)
        monkeypatch.chdir(repo)

        result = CliRunner().invoke(app, ["specs", "upload", "--since", "main", "--api-key", "k", *flags])

        assert result.exit_code == 0, result.output
        assert seen == {"upload": bool(flags), "since": bool(flags)}

    def test_zip_option_is_gone(self) -> None:
        result = CliRunner().invoke(app, ["specs", "upload", "--zip", "--api-key", "k"])
        assert result.exit_code == 2

    @pytest.mark.parametrize("over", ["MAX_FILE_BYTES", "MAX_ENTRIES"])
    def test_a_folder_over_the_zip_limits_fails_and_is_not_sent_as_json(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, over: str
    ) -> None:
        _write_service(repo)
        monkeypatch.setattr(f"unitysvc_sellers.spec_package.{over}", 3)
        platform = _Platform()

        result = upload_directory(platform, repo)  # type: ignore[arg-type]

        assert result.services.failed == 1 and "3" in result.services.errors[0]["error"]
        assert platform.zips == [] and platform.direct == []


class TestFingerprint:
    @pytest.mark.parametrize("no_source", [False, True])
    def test_authored_bytes_decide(self, repo: Path, tmp_path: Path, no_source: bool) -> None:
        folder = _write_service(repo)
        state = tmp_path / "state.json"
        platform = _Platform()

        def sent() -> int:
            before = len(platform.zips) + len(platform.direct)
            _upload(platform, repo, state_path=state, no_source=no_source)
            return len(platform.zips) + len(platform.direct) - before

        assert sent() == 1
        (folder / "service.json").write_text('{"service_id": "another"}')
        assert sent() == 0, "generated ids do not count"
        (folder / "unrelated.txt").write_text("x")
        assert sent() == 0, "a file nothing refers to does not count"

        listing = folder / "listing.json"
        listing.write_text(json.dumps(json.loads(listing.read_text()), indent=8))
        assert sent() == 1, "formatting counts"
        (repo / "docs" / "img" / "logo.png").write_bytes(PNG + b"!")
        assert sent() == 1, "a file a shared document links counts"

    def test_switching_no_source_on_or_off_sends_again(self, repo: Path, tmp_path: Path) -> None:
        _write_service(repo)
        platform, state = _Platform(), tmp_path / "state.json"

        _upload(platform, repo, state_path=state, no_source=True)  # as the previous version recorded it
        _upload(platform, repo, state_path=state)
        assert (len(platform.direct), len(platform.zips)) == (1, 1)
        _upload(platform, repo, state_path=state)
        assert len(platform.zips) == 1

        result = _upload(platform, repo, state_path=state, no_source=True)
        assert len(platform.direct) == 2
        assert "keeps those files" in result.notes[0] and "acme/chat" in result.notes[0]

    @pytest.mark.parametrize("ingest", ["not sent", "skipped"])
    def test_nothing_is_said_to_be_stored_unless_the_zip_was_ingested(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ingest: str
    ) -> None:
        _write_service(repo)
        platform, state = _Platform(), tmp_path / "state.json"
        with monkeypatch.context() as patch:
            if ingest == "not sent":
                patch.setattr("unitysvc_sellers.spec_package.MAX_ENTRIES", 3)
            else:
                platform.extra_result = {"status": "skipped"}
            upload_directory(platform, repo, state_path=state)  # type: ignore[arg-type]
        platform.extra_result = {}

        result = _upload(platform, repo, state_path=state, no_source=True)

        assert len(platform.direct) == 1
        assert result.notes == []

    def test_recompressing_a_zip_does_not_count(self, repo: Path, tmp_path: Path) -> None:
        files = pack_service(_write_service(repo))
        shutil.rmtree(repo / "specs" / "acme" / "chat")
        archive = repo / "specs" / "acme" / "chat.spec.zip"
        archive.write_bytes(write_spec_zip(files))
        platform, state = _Platform(), tmp_path / "state.json"
        _upload(platform, repo, state_path=state)

        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as recompressed:
            for path in reversed(sorted(files)):
                recompressed.writestr(path, files[path])
        _upload(platform, repo, state_path=state)

        assert len(platform.zips) == 1


# ---------------------------------------------------------------------------
# The HTTP client
# ---------------------------------------------------------------------------


def _client(handler: Any) -> Client:
    client = Client(api_key="svcpass_test", base_url=PRODUCTION)
    client._client.set_httpx_client(httpx.Client(base_url=PRODUCTION, transport=httpx.MockTransport(handler)))
    return client


class TestClient:
    def test_upload_specs_request(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            request.read()
            seen.append(request)
            return httpx.Response(202, json={"task_id": "t", "status": "queued", "message": "ok"})

        response = _client(handler).services.upload_specs(b"ZIPBYTES", idempotency_key="key-1")

        assert response.task_id == "t"
        request = seen[0]
        assert request.url.path == "/v1/services/upload"
        assert request.headers["Idempotency-Key"] == "key-1"
        assert b'name="specs"' in request.content and b"ZIPBYTES" in request.content
        assert b'name="service_status"' not in request.content

        _client(handler).services.upload_specs(b"z", service_status={"service_id": "id-1"}, auto_submit=True)
        assert b'{"service_id": "id-1"}' in seen[1].content and b'name="auto_submit"' in seen[1].content

    def test_refusals_and_downloads(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/upload"):
                detail = {"message": "Invalid spec files", "problems": ["listing: bad"]}
                return httpx.Response(422, json={"detail": detail})
            if request.url.path == "/v1/services/abc/download":
                return httpx.Response(200, content=b"PK\x00\xff", headers={"content-type": "application/zip"})
            return httpx.Response(404, json={"detail": "This service has no stored spec files"})

        services = _client(handler).services
        with pytest.raises(ValidationError, match="listing: bad"):
            services.upload_specs(b"z")
        assert services.download("abc") == b"PK\x00\xff"
        with pytest.raises(NotFoundError):
            services.download("other")


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


class _DownloadClient:
    content = b""

    def __init__(self, **_: Any) -> None:
        self.services = self

    def __enter__(self) -> _DownloadClient:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def list(self, *, name: str, limit: int) -> SimpleNamespace:
        return SimpleNamespace(data=[SimpleNamespace(id="id-1", name=name, revision_of=None)])

    def download(self, service_id: str) -> bytes:
        return self.content


class TestCli:
    def test_pack_download_unpack_round_trip(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        folder = _write_service(repo)
        before = _snapshot(folder)
        monkeypatch.chdir(repo)
        runner = CliRunner()

        packed = runner.invoke(app, ["specs", "pack"])
        assert packed.exit_code == 0, packed.output
        archive = repo / "packed" / "acme" / "chat.spec.zip"
        files = read_spec_zip(archive.read_bytes())
        assert _snapshot(folder) == before

        # The platform answers with the files it was given.
        _DownloadClient.content = archive.read_bytes()
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        monkeypatch.chdir(repo / "specs")
        refused = runner.invoke(app, ["services", "download-specs", "acme/chat", "--api-key", "k"])
        assert refused.exit_code == 1 and "already holds" in refused.output
        shutil.rmtree(folder)
        downloaded = runner.invoke(app, ["services", "download-specs", "acme/chat", "--api-key", "k"])
        assert downloaded.exit_code == 0, downloaded.output
        saved = repo / "specs" / "acme" / "chat.spec.zip"
        assert read_spec_zip(saved.read_bytes()) == files
        assert json.loads(saved.with_name("chat.service.json").read_text()) == {"service_id": "id-1"}

        monkeypatch.chdir(repo)
        unpacked = runner.invoke(app, ["specs", "unpack", "specs/acme/chat.spec.zip"])
        assert unpacked.exit_code == 0, unpacked.output
        assert _snapshot(folder) == {**files, "service.json": saved.with_name("chat.service.json").read_bytes()}

    def test_download_unpacks_into_the_service_folder(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        folder = _write_service(repo)
        files = pack_service(folder)
        _DownloadClient.content = write_spec_zip(files)
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        shutil.rmtree(folder)
        monkeypatch.chdir(repo / "specs")

        def download(*extra: str) -> Any:
            args = ["services", "download-specs", "acme/chat", "--unpack", "--api-key", "k", *extra]
            return CliRunner().invoke(app, args)

        first = download()
        assert first.exit_code == 0, first.output
        written = _snapshot(folder)
        assert json.loads(written.pop("service.json")) == {"service_id": "id-1"}
        assert written == files
        assert list((repo / "specs" / "acme").glob("*.spec.zip")) == []

        # A repeat changes nothing; an edited file is kept unless forced, and other files are left alone.
        assert download().exit_code == 0
        (folder / "listing.json").write_text("edited")
        (folder / "notes.txt").write_text("mine")
        refused = download()
        assert refused.exit_code == 1 and "listing.json" in refused.output and "--force" in refused.output
        assert (folder / "listing.json").read_text() == "edited"
        assert download("--force").exit_code == 0
        assert (folder / "listing.json").read_bytes() == files["listing.json"]
        assert (folder / "notes.txt").read_text() == "mine"

    @pytest.mark.parametrize("other", ["chat.json", "chat.spec.zip", "link"])
    def test_download_unpack_refuses_another_layout_and_never_writes_through_a_link(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, other: str
    ) -> None:
        folder = _write_service(repo)
        _DownloadClient.content = write_spec_zip(pack_service(folder))
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        shutil.rmtree(folder)
        outside = tmp_path / "outside.json"
        if other == "link":
            folder.mkdir()
            (folder / "listing.json").symlink_to(outside)
        else:
            folder.parent.mkdir(parents=True, exist_ok=True)
            (folder.parent / other).write_text("{}")
        monkeypatch.chdir(repo / "specs")

        args = ["services", "download-specs", "acme/chat", "--unpack", "--force", "--api-key", "k"]
        result = CliRunner().invoke(app, args)

        if other == "link":
            assert result.exit_code == 0 and not (folder / "listing.json").is_symlink(), result.output
        else:
            assert result.exit_code == 1 and not (folder / "provider.toml").exists(), result.output
        assert not outside.exists()

    def _unpack(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, bytes], *extra: str, name: str = "acme/chat"
    ) -> Any:
        _DownloadClient.content = write_spec_zip(files)
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        args = ["services", "download-specs", name, "--unpack", "--api-key", "k", "--base-url", PRODUCTION, *extra]
        return CliRunner().invoke(app, args)

    def _downloaded(self, repo: Path) -> dict[str, bytes]:
        folder = _write_service(repo)
        files = pack_service(folder)
        shutil.rmtree(folder)
        return files

    @pytest.mark.parametrize("link", ["folder", "parent", "shared"])
    def test_unpack_refuses_a_linked_directory(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link: str
    ) -> None:
        files = self._downloaded(repo)
        outside = tmp_path / "outside"
        outside.mkdir()
        monkeypatch.chdir(repo / "specs")
        target = {"folder": Path("acme/chat"), "parent": Path("acme"), "shared": Path("acme/chat/shared")}[link]
        if link == "parent":
            shutil.rmtree(target, ignore_errors=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(outside, target_is_directory=True)

        result = self._unpack(repo, monkeypatch, files, "--force")

        assert result.exit_code == 1 and "symlink" in result.output, result.output
        assert list(outside.iterdir()) == []

    @pytest.mark.parametrize("existing", ['{"service_id": "mine"}', "not json"])
    def test_unpack_keeps_an_identity_file_unless_forced(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, existing: str
    ) -> None:
        files = self._downloaded(repo)
        folder = repo / "specs" / "acme" / "chat"
        folder.mkdir(parents=True)
        (folder / "service.json").write_text(existing)
        monkeypatch.chdir(repo / "specs")

        refused = self._unpack(repo, monkeypatch, files)
        assert refused.exit_code == 1 and "service.json" in refused.output, refused.output
        assert _snapshot(folder) == {"service.json": existing.encode()}
        assert self._unpack(repo, monkeypatch, files, "--force").exit_code == 0
        assert json.loads((folder / "service.json").read_text()) == {"service_id": "id-1"}

    def test_unpack_keeps_the_production_id_when_downloading_from_staging(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        files = self._downloaded(repo)
        folder = repo / "specs" / "acme" / "chat"
        folder.mkdir(parents=True)
        (folder / "service.json").write_text('{"service_id": "mine"}')
        monkeypatch.chdir(repo / "specs")

        result = self._unpack(repo, monkeypatch, files, "--base-url", STAGING)

        assert result.exit_code == 0, result.output
        assert json.loads((folder / "service.json").read_text()) == {"service_id": "mine"}

    def test_unpack_writes_all_or_nothing(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        files = self._downloaded(repo)
        folder = repo / "specs" / "acme" / "chat"
        folder.mkdir(parents=True)
        (folder / "shared").write_text("a file where a directory is needed")
        monkeypatch.chdir(repo / "specs")

        refused = self._unpack(repo, monkeypatch, files)
        assert refused.exit_code == 1 and "shared" in refused.output, refused.output
        assert list(_snapshot(folder)) == ["shared"]

        def fail(*_: Any) -> None:
            raise OSError("disk full")

        monkeypatch.setattr("unitysvc_sellers.expand_output.shutil.copy", fail)
        failed = self._unpack(repo, monkeypatch, files, "--force")
        assert failed.exit_code == 1 and "disk full" in failed.output, failed.output
        assert _snapshot(folder) == {"shared": b"a file where a directory is needed"}

    def test_unpack_to_a_named_folder_checks_the_layouts_beside_it(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        files = self._downloaded(repo)
        (repo / "specs" / "acme").mkdir(parents=True, exist_ok=True)
        (repo / "specs" / "acme" / "chat.json").write_text("{}")
        monkeypatch.chdir(repo / "specs")

        result = self._unpack(repo, monkeypatch, files, "-o", "acme/chat")

        assert result.exit_code == 1 and "already" in result.output, result.output
        assert not (repo / "specs" / "acme" / "chat").exists()

    def test_a_pooled_service_unpacks_where_upload_finds_it(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = _pooled_service(tmp_path / "source")
        files = pack_service(source, pooled=True)
        monkeypatch.chdir(repo)

        elsewhere = self._unpack(repo, monkeypatch, files, "-o", "somewhere", name="labs/llm-fast")
        assert elsewhere.exit_code == 1 and "pooled-services" in elsewhere.output, elsewhere.output

        result = self._unpack(repo, monkeypatch, files, name="labs/llm-fast")
        assert result.exit_code == 0, result.output
        folder = repo / "pooled-services" / "labs" / "llm-fast"
        assert json.loads((folder / "llm-fast.service.json").read_text()) == {"service_id": "id-1"}
        assert not (folder / "service.json").exists()

        platform = _Platform()
        _upload(platform, repo, name="labs/llm-fast")
        ((_, sent, status),) = platform.zips
        assert "member-template/template.json" in sent and status and status["service_id"] == "id-1"

    def test_a_zip_download_keeps_another_id_unless_forced(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _DownloadClient.content = write_spec_zip(self._downloaded(repo))
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        here = repo / "specs" / "acme"
        here.mkdir(parents=True, exist_ok=True)
        (here / "chat.service.json").write_text('{"service_id": "mine"}')
        monkeypatch.chdir(repo / "specs")

        def download(*extra: str, url: str = PRODUCTION) -> Any:
            args = ["services", "download-specs", "acme/chat", "--api-key", "k", "--base-url", url, *extra]
            return CliRunner().invoke(app, args)

        refused = download()
        assert refused.exit_code == 1 and "chat.service.json" in refused.output, refused.output
        assert not (here / "chat.spec.zip").exists()
        assert download(url=STAGING).exit_code == 0
        assert json.loads((here / "chat.service.json").read_text()) == {"service_id": "mine"}
        assert download("--force").exit_code == 0
        assert json.loads((here / "chat.service.json").read_text()) == {"service_id": "id-1"}

    def _download(self, monkeypatch: pytest.MonkeyPatch, files: dict[str, bytes], name: str, *extra: str) -> Any:
        _DownloadClient.content = write_spec_zip(files)
        monkeypatch.setattr(package_commands, "Client", _DownloadClient)
        args = ["services", "download-specs", name, "--api-key", "k", "--base-url", PRODUCTION, *extra]
        return CliRunner().invoke(app, args)

    @pytest.mark.parametrize("extra", [("--unpack", "-o", "acme/chat"), ("-o", "acme/chat.spec.zip")])
    def test_a_named_output_is_not_reached_through_a_linked_parent(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...]
    ) -> None:
        files = self._downloaded(repo)
        outside = tmp_path / "outside"
        outside.mkdir()
        here = tmp_path / "here"
        here.mkdir()
        (here / "acme").symlink_to(outside, target_is_directory=True)
        monkeypatch.chdir(here)

        result = self._download(monkeypatch, files, "acme/chat", "--force", *extra)

        assert result.exit_code == 1 and "symlink" in result.output, result.output
        assert list(outside.iterdir()) == []

    @pytest.mark.parametrize("first, second", [((), ("--unpack",)), (("--unpack",), ())])
    def test_a_pooled_service_is_not_downloaded_in_both_layouts(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: tuple[str, ...], second: tuple[str, ...]
    ) -> None:
        files = pack_service(_pooled_service(tmp_path / "source"), pooled=True)
        here = tmp_path / "here"
        here.mkdir()
        monkeypatch.chdir(here)

        assert self._download(monkeypatch, files, "labs/llm-fast", *first).exit_code == 0
        refused = self._download(monkeypatch, files, "labs/llm-fast", "--force", *second)

        assert refused.exit_code == 1 and "already" in refused.output, refused.output
        assert catalog_layout_conflicts(here) == []

    def test_a_named_zip_is_not_written_as_a_second_layout(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        folder = _write_service(repo)
        files = pack_service(folder)
        monkeypatch.chdir(repo)

        for output in ("specs/acme/chat.spec.zip", "specs/other.spec.zip"):
            refused = self._download(monkeypatch, files, "acme/chat", "-o", output)
            assert refused.exit_code == 1 and "already" in refused.output, refused.output
            assert not (repo / output).exists()
        # Where upload does not look, a copy is only a copy.
        for output in ("packed/acme/chat.spec.zip", "backup.spec.zip"):
            result = self._download(monkeypatch, files, "acme/chat", "-o", output)
            assert result.exit_code == 0, result.output

    def test_unpack_into_dot(self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        files = self._downloaded(repo)
        here = tmp_path / "chat"
        here.mkdir()
        monkeypatch.chdir(here)

        result = self._download(monkeypatch, files, "acme/chat", "--unpack", "-o", ".")

        assert result.exit_code == 0, result.output
        written = _snapshot(here)
        assert json.loads(written.pop("service.json")) == {"service_id": "id-1"}
        assert written == files

    def test_validate_checks_folders_and_zips(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        folder = _write_service(repo)
        other = _write_service(repo, "acme/other")
        (repo / "specs" / "acme" / "other.spec.zip").write_bytes(write_spec_zip(pack_service(other)))
        monkeypatch.chdir(repo)
        runner = CliRunner()

        result = runner.invoke(app, ["specs", "validate"])
        assert result.exit_code == 1 and "two layouts" in result.output.replace("\n", " ")

        shutil.rmtree(other)
        # core remembers a directory's listing for the life of a process.
        core_find_files.cache_clear()
        result = runner.invoke(app, ["specs", "validate"])
        assert result.exit_code == 0, result.output
        assert "1 spec ZIP(s)" in result.output

        result = runner.invoke(app, ["specs", "validate", "specs/acme/other.spec.zip"])
        assert result.exit_code == 0, result.output

        files = pack_service(folder)
        listing = json.loads(files["listing.json"]) | {"name": "acme/wrong"}
        (repo / "specs" / "acme" / "other.spec.zip").write_bytes(
            write_spec_zip({**files, "listing.json": json.dumps(listing).encode()})
        )
        result = runner.invoke(app, ["specs", "validate"])
        assert result.exit_code == 1 and "does not match the ZIP's path" in result.output.replace("\n", " ")

    def test_upload_of_a_zip_argument(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        archive = repo / "out.spec.zip"
        archive.write_bytes(write_spec_zip(pack_service(_write_service(repo))))
        platform = _Platform(STAGING)
        monkeypatch.chdir(repo)

        def upload(self: Client, data_dir: Path, **kwargs: Any) -> Any:
            kwargs["state_path"] = kwargs.pop("state")
            return upload_directory(platform, data_dir, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(Client, "upload", upload)
        result = CliRunner().invoke(
            app, ["specs", "upload", "out.spec.zip", "--sidecar", "staging.json", "--api-key", "k"]
        )

        assert result.exit_code == 0, result.output
        assert [name for name, _, _ in platform.zips] == ["acme/chat"] and platform.direct == []
        assert json.loads((repo / "staging.json").read_text())["service_id"] == "id-acme/chat"


class TestLocalTemplates:
    """A folder rendered from a local template is not hand-written: it is never packed into a ZIP."""

    def _repo(self, repo: Path) -> Path:
        folder = _write_service(repo, shared=False)
        templates = repo / "templates"
        templates.mkdir()
        for kind, name in (("provider", "provider.toml"), ("offering", "offering.json"), ("listing", "listing.json")):
            content = (folder / name).read_text().replace("acme/chat", "{{ name }}")
            suffix = "provider.toml" if kind == "provider" else f"{kind}.json.j2"
            (templates / suffix).write_text(content)
        shutil.copy(folder / "check.py", templates / "check.py")
        shutil.rmtree(folder)
        params = repo / "specs" / "acme" / "chat.json"
        params.write_text('{"parameters": {}}')
        return params

    def test_a_rendered_folder_and_its_fingerprint(
        self, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unitysvc_sellers.params_render import materialized_param_specs

        params = self._repo(repo)
        monkeypatch.chdir(repo)
        platform, state = _Platform(), tmp_path / "state.json"

        def run() -> None:
            with materialized_param_specs(repo):
                _upload(platform, Path.cwd(), state_path=state)

        run()
        run()
        assert platform.zips == [] and len(platform.direct) == 1, "sent once, as JSON"

        # A ZIP named on the command line writes its real sidecar; leaving the render must not undo it.
        (repo / "specs" / "acme" / "z.spec.zip").write_bytes(b"")
        real = repo / "specs" / "acme" / "z.service.json"
        real.write_text('{"service_id": "old"}')
        with materialized_param_specs(repo):
            real.write_text('{"service_id": "new"}')
        assert json.loads(real.read_text()) == {"service_id": "new"}
        (repo / "specs" / "acme" / "z.spec.zip").unlink()

        params.write_text('{"parameters": {}}\n')
        run()
        assert len(platform.direct) == 2, "the param file's bytes count"

        check = repo / "templates" / "check.py"
        check.write_bytes(check.read_bytes() + b"# changed\n")
        run()
        assert len(platform.direct) == 3, "a template file counts"

    @pytest.mark.parametrize("no_source", [False, True])
    def test_a_pooled_service_keeps_its_ids(self, repo: Path, monkeypatch: pytest.MonkeyPatch, no_source: bool) -> None:
        from unitysvc_sellers.params_render import materialized_param_specs

        self._repo(repo)
        folder = _pooled_service(repo)
        sidecar = folder / "llm-fast.service.json"
        template_id = folder / "member-template" / "template_id.json"
        monkeypatch.chdir(repo)
        platform = _Platform()
        platform.extra_result = {"member_template_id": "template-1"}

        with materialized_param_specs(repo):
            result = _upload(platform, Path.cwd(), name="labs/llm-fast", no_source=no_source)

        assert result.services.success == 1, result.services.errors
        assert json.loads(sidecar.read_text()) == {"service_id": "id-labs/llm-fast"}
        assert json.loads(template_id.read_text()) == {"id": "template-1", "name": "llm-fast"}
