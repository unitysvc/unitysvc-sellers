"""High-level catalog uploader.

Walks a seller's local catalog directory and ships the contents to the
backend by composing the lower-level resource methods exposed on
:class:`unitysvc_sellers.Client`. The directory layout it expects is the
flat ``specs/`` layout (unitysvc#1263) — one self-contained folder per
service, named by the (namespaced) service name::

    <specs_dir>/
    └── <provider>/<service-name...>/
        ├── provider.{json,toml}
        ├── offering.{json,toml}
        ├── listing.{json,toml}
        └── service.json              (optional: backend service_id)
    promotions/       ← all *.json/*.toml files here are promotions
    groups/           ← all *.json/*.toml files here are service groups

Each service folder (pooled ones too) is packed into a spec ZIP
(:mod:`unitysvc_sellers.spec_package`; only files inside the catalog's
repository are read) and POSTed to ``/v1/seller/services/upload``; the platform
prepares it and keeps the files. A ``<name>.spec.zip`` is sent as it is, and a
param file as its template and parameters. The backend's returned
``service_id`` is written to the service's identity file (``service.json``) so
subsequent uploads update the same service in place.

With ``no_source``, folders are instead prepared here with
:mod:`unitysvc_core.preparation` and sent as direct JSON (``/v1/seller/services``,
``/v1/seller/platform-services``), so no spec files are stored.

Promotions and service groups are uploaded via PUT (idempotent upsert
keyed on the ``name`` field).  They are discovered by scanning the
``promotions/`` and ``groups/`` top-level directories directly — every
``*.json`` / ``*.toml`` file under those directories is assumed to be a
promotion or service group, respectively.

This module deliberately ships a minimal subset of the original
``unitysvc-services`` upload pipeline:

* No draft-status skipping — the backend now applies its own
  publish-readiness checks.
* No concurrency / retry — calls are sequential. Add a wrapper if you
  need parallelism.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import posixpath
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from unitysvc_core.preparation import Attachment, DiskReader, prepare_service

from .exceptions import APIError, SellerSDKError
from .local_templates import (
    TemplateResolver,
    declared_parameters,
    is_pinned,
    older_version_services,
    read_parameter_schema,
)
from .params_render import (
    authored_inputs,
    discover_local_param_files,
    discover_param_files,
    discover_system_param_files,
    load_param_data,
    local_template_dir,
    override_file_for,
    read_service_id_for_param,
    rendered_inputs,
    service_name_for_param,
    specs_root_for_param,
    template_inputs,
    write_service_id_for_param,
)
from .pooled_services import (
    build_pooled_service_payload,
    find_pooled_service_folders,
    pooled_service_sidecar,
    read_pooled_service_id,
    write_member_template_id,
    write_pooled_service_id,
)
from .spec_package import (
    SPEC_ZIP_SUFFIX,
    bundle_service_name,
    check_root_entries,
    discover_spec_zips,
    find_layout_conflicts,
    input_digest,
    is_pooled_bundle,
    pack_service,
    read_service_inputs,
    read_spec_zip,
    resolved_presets,
    sidecar_for_zip,
    write_spec_zip,
    zip_service_name,
)
from .state import (
    KIND_POOLED,
    KIND_SERVICE,
    KIND_SPECS,
    KIND_SYSTEM,
    KIND_TEMPLATE,
    TEST_PASSED,
    TEST_SKIPPED,
    UploadState,
)
from .template_files import PreparedTemplate, check_rendered, prepare_parameters, prepare_template, store_files
from .utils import (
    MEMBER_SERVICES_DIRNAMES,
    find_files_by_pattern,
    is_production,
    load_data_file,
    read_service_data,
    repository_root,
    service_name_matches,
    write_sidecar,
)

if TYPE_CHECKING:
    from .client import Client


@dataclass
class UploadCounts:
    """Per-resource upload tally."""

    total: int = 0
    success: int = 0
    failed: int = 0
    skipped: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)


@dataclass
class TestOutcome:
    """The platform's decision on one submitted service, read with ``wait_for_test``.

    ``status`` is ``passed`` (the service became ``active`` or ``review``, or the check run on it again passed),
    ``rejected`` (the tests ran and the platform turned the service down), ``failed`` (the check run on an
    already accepted service failed), ``error`` (the test task failed or could not run) or ``timeout`` (no
    decision in time) or ``skipped`` (not tested on purpose: the service is deprecated or suspended). ``detail``
    is the platform's message for a failure: the failed documents and their errors. It never holds a run's
    environment or script.
    """

    __test__ = False  # not a pytest class

    name: str
    status: str
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.status == TEST_PASSED

    @property
    def failed(self) -> bool:
        """Not accepted and not left untested on purpose."""
        return self.status not in (TEST_PASSED, TEST_SKIPPED)


@dataclass
class UploadResult:
    services: UploadCounts = field(default_factory=UploadCounts)
    # With ``wait_for_test``: one outcome per service whose submission queued activation tests.
    tests: list[TestOutcome] = field(default_factory=list)
    # Things the run did that are not a per-service outcome (an unusable state file ignored, the target's
    # services not being listed), for the caller to show.
    notes: list[str] = field(default_factory=list)

    @property
    def total_failed(self) -> int:
        return self.services.failed

    @property
    def tests_failed(self) -> int:
        return sum(1 for t in self.tests if t.failed)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


# Keys of an ingest result that say what the run did, not which service it is.
_OUTPUT_ONLY_KEYS = frozenset({"test_task_id", "post_commit_errors", "instance_spec_warnings"})


def _sync_identity(sidecar: Path, service_record: dict[str, Any], *, authoritative: bool = True) -> None:
    """Write the canonical service_id into ``sidecar`` after a completed ingest.

    For a REVISION the canonical id is ``revision_of`` (the original active
    service), NOT the revision's own ``service_id`` — so the next upload targets
    the same service. When the local sidecar had diverged (a different/stale id),
    the backend resolves by ``(seller, name)`` and returns that ``revision_of``,
    so writing it here self-heals the sidecar. For a non-revision ingest the full
    returned record is persisted as before. An empty record is a no-op. A target
    other than production (``authoritative=False``) never replaces the ids of a
    sidecar that has one.
    """
    service_record = {k: v for k, v in service_record.items() if k not in _OUTPUT_ONLY_KEYS}
    if not service_record:
        return
    revision_of = service_record.get("revision_of")
    if revision_of:
        service_record = {"service_id": str(revision_of)}
    write_sidecar(sidecar, service_record, authoritative=authoritative)


def _sync_sidecar(service_dir: Path, service_record: dict[str, Any], *, authoritative: bool = True) -> None:
    """:func:`_sync_identity` for a service folder's ``service.json``."""
    _sync_identity(service_dir / "service.json", service_record, authoritative=authoritative)


def _sync_pooled(folder: Path, record: dict[str, Any], *, authoritative: bool) -> None:
    """Write a pooled service's id and its member template's back into its folder.

    As for any sidecar, only production replaces an id that is already there.
    """
    if record.get("service_id") and (authoritative or not read_pooled_service_id(folder)):
        write_pooled_service_id(folder, str(record["service_id"]))
    template_sidecar = folder / "member-template" / "template_id.json"
    if record.get("member_template_id") and (authoritative or not template_sidecar.is_file()):
        write_member_template_id(folder, str(record["member_template_id"]))


def _format_polling_error(exc: APIError) -> str:
    """Translate an APIError raised during task polling into a user-friendly hint.

    The most common failure mode is a 404 / 405 on ``/tasks/`` when the
    seller points ``UNITYSVC_SELLER_API_URL`` at a composite deployment
    (``.../v1/seller``) that predates the commit exposing
    ``/seller/tasks/*``. Generic "404 Not Found" tells them nothing
    useful; an explicit hint saves them a trip to the backend logs.
    """
    status_code = getattr(exc, "status_code", 0)
    if status_code in (404, 405):
        return (
            "task polling endpoint is missing on the backend. This usually "
            "means your backend is on a composite layout (base URL ends in "
            "/v1/seller) that does not yet expose /seller/tasks/*. Either "
            "update the backend to include unitysvc/unitysvc@39da6b97 or "
            "later ('Mount tasks router under /seller'), or switch the SDK "
            "to the dedicated seller subdomain layout by setting "
            "UNITYSVC_SELLER_API_URL to something like "
            "'http://localhost:8000/v1' and running the backend with "
            f"DEPLOYMENT_TYPE=seller. Raw error: {exc}"
        )
    if status_code in (401, 403):
        return (
            "task polling was rejected by the backend with an auth error. "
            "The /tasks/* endpoint uses the same API-key auth as "
            "/services, so this usually indicates a key rotation or a "
            f"misconfigured role context. Raw error: {exc}"
        )
    if status_code >= 500:
        return f"task polling hit a backend error ({status_code}): {exc}"
    return f"task polling failed: {exc}"


def _as_dict(value: Any) -> dict[str, Any]:
    """Coerce generated SDK models and dict responses into plain dicts."""
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "additional_properties"):
        return dict(value.additional_properties)
    return {}


def _extract_service_id(status_dict: dict[str, Any]) -> str | None:
    task_result = status_dict.get("result") or {}
    if not isinstance(task_result, dict):
        return None
    return task_result.get("revision_of") or task_result.get("service_id")


def _normalize_service_selector(name: str) -> str:
    """Accept service-name selectors and common local ``services/specs`` paths."""
    normalized = name.removeprefix("./")
    specs_marker = "/services/specs/"
    member_prefixes = tuple(f"{d}/" for d in MEMBER_SERVICES_DIRNAMES)
    member_markers = tuple(f"/{d}/" for d in MEMBER_SERVICES_DIRNAMES)
    if normalized.startswith("services/specs/"):
        normalized = normalized[len("services/specs/") :]
    elif normalized.startswith(member_prefixes):
        normalized = normalized.split("/", 1)[1]
    elif normalized.startswith("specs/"):
        normalized = normalized[len("specs/") :]
    elif specs_marker in normalized:
        normalized = normalized.split(specs_marker, 1)[1]
    elif any(marker in normalized for marker in member_markers):
        marker = next(m for m in member_markers if m in normalized)
        normalized = normalized.split(marker, 1)[1]
    if normalized.endswith(".json") and not normalized.endswith(".service.json"):
        normalized = normalized[: -len(".json")]
    return normalized


@dataclass
class _TemplateInputs:
    """One run's shared template preparations and authored bytes, including fingerprint-only runs."""

    prepared: dict[Path, PreparedTemplate] = field(default_factory=dict)
    authored: dict[Path, dict[Path, bytes]] = field(default_factory=dict)
    stored: dict[str, str] = field(default_factory=dict)

    def get(self, directory: Path) -> PreparedTemplate:
        if directory not in self.prepared:
            self.prepared[directory] = prepare_template(directory, read_parameter_schema(directory))
        return self.prepared[directory]


def _instantiate_param_file(
    client: Client,
    param_file: Path,
    *,
    templates: TemplateResolver,
    inputs: _TemplateInputs,
    auto_submit: bool,
) -> str | None:
    """Create or update a param file's service from its template; returns the ingest task id."""
    data = load_param_data(param_file)
    template_ref = data.get("template")
    parameters = data.get("parameters") or {}
    if not isinstance(parameters, dict):
        raise ValueError(f"{param_file}: parameters must be a JSON object.")
    service_name = service_name_for_param(param_file)
    template_dir = local_template_dir(param_file)
    if template_dir is not None:
        shared = inputs.get(template_dir)
        prepared = prepare_parameters(
            shared,
            template_dir,
            specs_root=specs_root_for_param(param_file),
            service_name=service_name,
            parameters=parameters,
        )
        check_rendered(prepared, declared_parameters(shared.parameter_schema, service_name, prepared.parameters))
        stored = store_files(
            prepared.attachments, lambda attachment: _upload_attachment(client, attachment), inputs.stored
        )
        parameters = json.loads(stored(json.dumps(prepared.parameters)))
        template = templates.publish(template_dir, shared, stored, is_root=not template_ref)
    else:
        if not template_ref:
            raise ValueError(f"{param_file}: system-template param file must include a template name or id.")
        template = templates.resolve(str(template_ref))
    # A seller's template (local, or named <account>/<name>) may declare the values the path gives.
    if template_dir is not None or "/" in str(template_ref):
        parameters = declared_parameters(template.parameter_schema, service_name, parameters)
    resp = client.services.create_from_template(
        template.id,
        parameters=parameters,
        name=service_name,
        auto_submit=auto_submit,
        service_id=read_service_id_for_param(param_file),
    )
    return getattr(resp, "task_id", None)


# Content-hash -> object_key for files already uploaded during this process.
# A seller catalog generated from one template ships the SAME code examples and
# connectivity probe for every service: measured on a 100-service catalog, 1646
# document instances collapse to 25 distinct blobs (98.5% duplicates). Object
# keys are content-addressed, so re-uploading identical bytes is a no-op that
# still costs a full round-trip -- and a failed one fails the whole publish.
# Cache positives only: a miss is uploaded, which then makes it a positive.
_UPLOADED_OBJECT_KEYS: dict[tuple[str, str], str] = {}


def _upload_attachment(client: Any, attachment: Attachment) -> str:
    """Upload one referenced file via ``POST /seller/upload``, once per distinct content."""
    from .storage import ContentHasher, upload_bytes

    low_level = client._client

    def _upload() -> str:
        return str(upload_bytes(low_level, attachment.content, attachment.file_name, attachment.mime_type))

    if isinstance(low_level, ContentHasher):
        # Fingerprinting only: the hash is the key, and the process-wide cache holds real object keys.
        return _upload()

    cache_key = (hashlib.sha256(attachment.content).hexdigest(), Path(attachment.file_name).suffix.lower())
    if cache_key not in _UPLOADED_OBJECT_KEYS:
        _UPLOADED_OBJECT_KEYS[cache_key] = _upload()
    return _UPLOADED_OBJECT_KEYS[cache_key]


def _build_service_payload(
    listing_file: Path, *, client: Any | None = None, catalog_dir: Path | None = None
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    """Prepare the service of one listing file with the shared preparation in core.

    Returns ``(provider_data, offering_data, listing_data, service_data)``. The
    first three are the authored content that drops into ``ServiceDataInput``;
    ``service_data`` is the backend-assigned identity record (from
    ``service.json``), not listing content, so it is returned separately and
    travels as the upload body's standalone ``service_status`` field — never
    embedded in ``listing_data`` or ``ServiceDataInput``.

    With a ``client``, referenced files are uploaded and sent by URL; without
    one they are inlined. References are read only from within
    :func:`~unitysvc_sellers.utils.repository_root`.
    """
    service_dir = Path(os.path.abspath(listing_file.parent))
    root = repository_root(service_dir, catalog_dir)
    prepared = prepare_service(
        DiskReader(root),
        service_dir.relative_to(root).as_posix(),
        listing_file=listing_file.name,
        key_for=lambda attachment: _upload_attachment(client, attachment),
        inline=client is None,
        # The content checks are ``specs validate``'s job here, and the server's.
        validate=False,
    )
    return prepared.provider, prepared.offering, prepared.listing, read_service_data(listing_file.parent)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def _remote_service_names(client: Client) -> set[str] | None:
    """The names of the services the target holds for this seller, or None when they cannot be listed.

    One paginated listing (about a second for a thousand services). It is how a state file learns that a
    service it remembers is gone from the target (a reset, a deletion): that one is sent again.
    """
    try:
        names: set[str] = set()
        for service in client.services.iter_all(limit=200):
            name = service.get("name") if isinstance(service, dict) else getattr(service, "name", None)
            if name:
                names.add(str(name))
        return names
    except Exception:
        return None


# How a service is sent; part of its fingerprint. ``sdk`` and ``pooled`` are direct JSON.
_METHOD_SDK = "sdk"
_METHOD_SPECS = "specs"
_METHOD_LOCAL_TEMPLATE = "local_template"
_METHOD_SYSTEM_TEMPLATE = "system_template"
_METHOD_SELLER_TEMPLATE = "seller_template"
_METHOD_POOLED = "pooled"


def _folder_digest(
    folder: Path,
    catalog_dir: Path | None = None,
    *,
    method: str = _METHOD_SDK,
    listing_file: str | None = None,
    pooled: bool = False,
) -> tuple[str, str]:
    """``(service name, fingerprint)`` of a service folder, with no request.

    The fingerprint is over the files as authored: the entry files, what they refer to, and the member
    template of a pooled service, by their paths relative to the folder and their bytes. A folder rendered
    from a local template is authored as the param and template files, not as what was rendered.
    """
    inputs = read_service_inputs(folder, catalog_dir=catalog_dir, listing_file=listing_file, pooled=pooled)
    base = inputs.service_dir or "."
    files = {posixpath.relpath(path, base): content for path, content in inputs.files.items()}
    # The server expands the presets of a ZIP; otherwise what they expand to here is what gets sent.
    presets = None if method == _METHOD_SPECS else resolved_presets(files)
    template = rendered_inputs(folder)
    if template is not None:
        method = _METHOD_LOCAL_TEMPLATE
        files = {path: content for path, content in files.items() if path.startswith("../")}
        here = folder.resolve()
        files.update({Path(os.path.relpath(path, here)).as_posix(): content for path, content in template.items()})
    return inputs.name, input_digest(method, files, presets=presets)


def _service_digest(listing_file: Path, catalog_dir: Path | None = None) -> tuple[str, str]:
    """:func:`_folder_digest` of an ordinary service sent as direct JSON."""
    return _folder_digest(listing_file.parent, catalog_dir, listing_file=listing_file.name)


def _param_digest(param_file: Path, resolved: str | None = None) -> str:
    """The fingerprint of a system-template param file and its override.

    ``resolved`` is the version an unpinned reference stands for now.
    """
    files = {param_file.name: param_file.read_bytes()}
    override = override_file_for(param_file)
    if override.is_file():
        files[override.name] = override.read_bytes()
    return input_digest(_METHOD_SYSTEM_TEMPLATE, files, presets=[resolved] if resolved else None)


def _template_digest(param_file: Path, template_dir: Path, inputs: _TemplateInputs) -> str:
    """The fingerprint of a service sent as a local template and parameters."""
    # Paths are relative to where the service's folder would be.
    shared = inputs.get(template_dir)
    if template_dir not in inputs.authored:
        inputs.authored[template_dir] = template_inputs(template_dir)
    base = param_file.with_suffix("").resolve()
    files = {
        Path(os.path.relpath(path, base)).as_posix(): content
        for path, content in authored_inputs(template_dir, param_file, inputs.authored[template_dir]).items()
    }
    # And the files they name, which may be outside the template.
    prepared = prepare_parameters(
        shared,
        template_dir,
        specs_root=specs_root_for_param(param_file),
        service_name=service_name_for_param(param_file),
        parameters=load_param_data(param_file).get("parameters") or {},
    )
    files.update({f"attachment/{key}": attachment.content for key, attachment in prepared.attachments.items()})
    return input_digest(_METHOD_SELLER_TEMPLATE, files)


def _uploadable_param_files(data_dir: Path) -> dict[Path, Path]:
    """``{param file: template directory}`` of the services sent as a local template and parameters."""
    found: dict[Path, Path] = {}
    for param_file in discover_local_param_files(data_dir):
        template_dir = local_template_dir(param_file)
        if template_dir is not None:
            found[param_file] = template_dir
    return found


@dataclass
class _ZipJob:
    """A service to be sent as a spec ZIP: a ``.spec.zip``, or a folder to pack."""

    name: str
    path: Path
    sidecar: Path
    #: None for a ZIP file.
    folder: Path | None = None
    pooled: bool = False

    def digest(self, catalog_dir: Path) -> str:
        if self.folder is None:
            return input_digest(_METHOD_SPECS, read_spec_zip(self.path.read_bytes()))
        return _folder_digest(self.folder, catalog_dir, method=_METHOD_SPECS, pooled=self.pooled)[1]

    def content(self, catalog_dir: Path) -> bytes:
        """The ZIP to send; a ZIP file is sent as it is."""
        if self.folder is None:
            content = self.path.read_bytes()
            check_root_entries(read_spec_zip(content))  # refuse what the platform would before sending it
            return content
        return write_spec_zip(pack_service(self.folder, catalog_dir=catalog_dir, pooled=self.pooled))

    def status(self) -> dict[str, Any] | None:
        """The sidecar, sent beside the ZIP."""
        if not self.sidecar.is_file():
            return None
        data = json.loads(self.sidecar.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{self.sidecar}: expected a JSON object")
        return data

    def sync(self, record: dict[str, Any], *, authoritative: bool) -> None:
        if not self.pooled:
            _sync_identity(self.sidecar, record, authoritative=authoritative)
        elif self.folder is not None:
            _sync_pooled(self.folder, record, authoritative=authoritative)
        elif record.get("service_id"):
            write_sidecar(self.sidecar, {"service_id": str(record["service_id"])}, authoritative=authoritative)


def _bundle_job(path: Path, data_dir: Path, sidecar: Path | None = None) -> _ZipJob:
    """The job of a ``.spec.zip`` file. An unreadable one keeps its path name and fails when sent."""
    name, pooled = zip_service_name(path, data_dir), False
    with contextlib.suppress(Exception):
        files = read_spec_zip(path.read_bytes())
        name, pooled = bundle_service_name(files) or name, is_pooled_bundle(files)
    return _ZipJob(name, path, sidecar or sidecar_for_zip(path), pooled=pooled)


def _no_source_zip_error(paths: list[Path]) -> ValueError:
    return ValueError(
        "Nothing was uploaded: --no-source cannot send a spec ZIP, which the platform always stores: "
        + ", ".join(str(p) for p in paths)
    )


def catalog_layouts(data_dir: Path) -> list[tuple[str, str, Path]]:
    """``(service name, layout, path)`` of every way a service of the catalog is written."""

    def _path_name(path: Path) -> str | None:
        base = next((p for p in path.parents if p.name == "specs"), None)
        return path.relative_to(base).as_posix() if base else None

    layouts: list[tuple[str, str, Path]] = []
    for listing_file, _, data in find_files_by_pattern(data_dir, "listing_v1"):
        folder = listing_file.parent
        layouts += [(str(n), "folder", folder) for n in {data.get("name"), _path_name(folder)} if n]
    for folder in find_pooled_service_folders(data_dir):
        layouts.append((_pooled_service_name(folder), "pooled folder", folder))
    for param_file in discover_param_files(data_dir):
        layouts.append((service_name_for_param(param_file), "param file", param_file))
    for archive in discover_spec_zips(data_dir):
        names = {zip_service_name(archive, data_dir), _bundle_job(archive, data_dir).name}
        layouts += [(name, "ZIP", archive) for name in names]
    return layouts


def catalog_layout_conflicts(data_dir: Path) -> list[str]:
    """Errors for services of the catalog written in more than one way (folder, param file, ZIP)."""
    return find_layout_conflicts(catalog_layouts(data_dir))


def _ingest_outcome(status_dict: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    """``(outcome, service_id, revision_of)`` from a completed ingest task's result."""
    result = status_dict.get("result")
    record = result if isinstance(result, dict) else {}
    revision_of = record.get("revision_of")
    canonical = revision_of or record.get("service_id")
    outcome = record.get("status")
    return (
        str(outcome) if outcome else None,
        str(canonical) if canonical else None,
        str(revision_of) if revision_of else None,
    )


def _test_outcome(name: str, status_dict: dict[str, Any], timeout: float) -> TestOutcome:
    """The platform's decision from a finished (or unfinished) ``run_service_tests`` task."""
    status = status_dict.get("status")
    if status == "completed":
        record = status_dict.get("result")
        record = record if isinstance(record, dict) else {}
        verdict = str(record.get("status") or "")
        if verdict in ("active", "review"):
            return TestOutcome(name, TEST_PASSED, verdict)
        detail = str(record.get("error") or "") or f"the platform answered {verdict!r}"
        return TestOutcome(name, "rejected" if verdict == "rejected" else "error", detail)
    if status == "failed":
        message = status_dict.get("error") or status_dict.get("message") or "the test task failed"
        return TestOutcome(name, "error", str(message))
    return TestOutcome(name, "timeout", f"no decision from the platform within {int(timeout)} seconds")


def _wait_for_tests(
    client: Client,
    waits: dict[str, str],
    *,
    timeout: float,
    poll_interval: float,
    result: UploadResult,
    state: UploadState | None,
    on_progress: Any,
) -> None:
    """Wait for the activation tests each upload queued (``test_task_id``) and record the verdicts.

    ``waits`` maps a test task id to its service's name. A verdict that is not a pass is kept in the
    state record, so the next run sends that service again instead of skipping it as unchanged.
    """
    try:
        states = client.tasks.wait(*waits.keys(), timeout=timeout, poll_interval=poll_interval)
    except APIError as exc:
        diagnostic = _format_polling_error(exc)
        states = {tid: {"status": "failed", "error": diagnostic} for tid in waits}
    for task_id, name in waits.items():
        outcome = _test_outcome(name, states.get(task_id) or {}, timeout)
        result.tests.append(outcome)
        if state is not None:
            state.record_test(name, status=outcome.status, detail=outcome.detail)
        if on_progress is not None:
            on_progress("test", "ok" if outcome.passed else "error", name, outcome.detail or outcome.status)


def _describe_check(run: Any) -> str:
    """What a failed diagnostic says, from its error messages only (never a run's stdout, stderr or environment)."""
    parts: list[str] = []
    if getattr(run, "reason", None):
        parts.append(str(run.reason))
    elif getattr(run, "outcome", None):
        parts.append(str(run.outcome))
    for row in getattr(run, "results", []) or []:
        if row.status not in ("success", "skipped") and (row.error or row.status):
            title = row.document_title or row.category or "a document"
            parts.append(f"{title}: {row.status}" + (f" ({row.error})" if row.error else ""))
    for link in getattr(run, "links", []) or []:
        if not link.ok:
            parts.append(f"link {getattr(link, 'url', '?')} unreachable")
    return "; ".join(parts) or f"the platform's check answered {getattr(run, 'status', '?')!r}"


# Lifecycle states of a service that is retired on purpose: its check is not run.
_RETIRED = frozenset({"deprecated", "suspended"})


def _lifecycle_status(client: Client, service_id: str) -> str:
    """The platform's status of a service (``active``, ``review``, ``deprecated``, ...)."""
    status = getattr(client.services.get(service_id), "status", None)
    return str(getattr(status, "value", status) or "")


def _retest_one(client: Client, name: str, service_id: str, *, remaining: float, poll_interval: float) -> TestOutcome:
    """The platform's check on one service whose upload queued no tests, or why it was not run."""
    # The upload result does not say what became of the service: deprecating one answers "updated" or
    # "unchanged" like any other change. Only the platform knows, so ask before starting anything.
    try:
        lifecycle = _lifecycle_status(client, service_id)
    except (APIError, SellerSDKError) as exc:
        return TestOutcome(name, "error", f"could not read the service: {exc}")
    if lifecycle in _RETIRED:
        return TestOutcome(name, TEST_SKIPPED, f"the service is {lifecycle}; it was not tested")
    if lifecycle == "rejected":
        return TestOutcome(name, "rejected", "the service is rejected by the platform")
    if lifecycle not in ("active", "review"):
        return TestOutcome(name, "error", f"the service is {lifecycle or 'in an unknown state'}, not accepted")
    if remaining <= 0:
        return TestOutcome(name, "timeout", "no time left to run the platform's check")
    try:
        run = client.services.run_tests(service_id, force=True, timeout=remaining, poll_interval=poll_interval)
    except APIError as exc:
        return TestOutcome(name, "error", f"{exc.status_code}: {exc}")
    if run.passed:
        return TestOutcome(name, TEST_PASSED, "checked again; the service is unchanged")
    # ``run_tests`` returns the last state it saw when its own time runs out, which parses as an unknown result:
    # a diagnostic that never finished is a timeout, not an unexpected answer from the platform.
    if (getattr(run, "raw", None) or {}).get("status") not in ("completed", "failed"):
        return TestOutcome(name, "timeout", f"no decision from the platform within {int(remaining)} seconds")
    if run.status not in ("success", "failure"):
        return TestOutcome(name, "error", _describe_check(run))
    return TestOutcome(name, "failed", _describe_check(run))


def _retest_services(
    client: Client,
    retests: dict[str, str],
    *,
    deadline: float,
    poll_interval: float,
    result: UploadResult,
    state: UploadState | None,
    on_progress: Any,
) -> None:
    """Run the platform's check again on services whose upload queued no tests, and record the verdicts.

    An upload that changes nothing (the service is already accepted with this content) queues no activation
    tests, so there would be nothing to wait for and a service that no longer starts would pass. The check
    that ``services run-tests`` runs (the container is started, its entries fetched, then stopped) is run
    here instead, one service at a time, until ``deadline`` (a ``time.monotonic`` value).
    """
    import time

    for name, service_id in retests.items():
        outcome = _retest_one(
            client, name, service_id, remaining=deadline - time.monotonic(), poll_interval=poll_interval
        )
        result.tests.append(outcome)
        # A retired service has no verdict to remember; one that failed is sent again by the next run.
        if state is not None and outcome.status != TEST_SKIPPED:
            state.record_test(name, status=outcome.status, detail=outcome.detail)
        if on_progress is not None:
            on_progress("test", "error" if outcome.failed else "ok", name, outcome.detail or outcome.status)


def catalog_fingerprints(data_dir: Path, *, no_source: bool = False) -> dict[str, tuple[str, str]]:
    """``service name -> (kind, fingerprint)`` of every service under ``data_dir``, with no request.

    The fingerprints are the ones ``upload_directory`` compares, so two copies of a catalog can be compared
    service by service. A service whose content cannot be read is left out, and so reads as changed.
    ``no_source`` is that of ``upload_directory``.
    """
    inputs = _TemplateInputs()
    fingerprints: dict[str, tuple[str, str]] = {}
    for folder in find_pooled_service_folders(data_dir):
        with contextlib.suppress(Exception):
            method = _METHOD_POOLED if no_source else _METHOD_SPECS
            _, digest = _folder_digest(folder, data_dir, method=method, pooled=True)
            fingerprints[_pooled_service_name(folder)] = (KIND_POOLED if no_source else KIND_SPECS, digest)
    for param_file in discover_system_param_files(data_dir):
        with contextlib.suppress(Exception):
            fingerprints[service_name_for_param(param_file)] = (KIND_SYSTEM, _param_digest(param_file))
    for param_file, template_dir in _uploadable_param_files(data_dir).items():
        with contextlib.suppress(Exception):
            digest = _template_digest(param_file, template_dir, inputs)
            fingerprints[service_name_for_param(param_file)] = (KIND_TEMPLATE, digest)
    for listing_file, _, _ in find_files_by_pattern(data_dir, "listing_v1"):
        with contextlib.suppress(Exception):
            folder = listing_file.parent
            as_zip = not no_source and rendered_inputs(folder) is None
            service_name, digest = _folder_digest(
                folder,
                data_dir,
                method=_METHOD_SPECS if as_zip else _METHOD_SDK,
                listing_file=listing_file.name,
            )
            fingerprints[service_name] = (KIND_SPECS if as_zip else KIND_SERVICE, digest)
    for archive in discover_spec_zips(data_dir):
        with contextlib.suppress(Exception):
            job = _bundle_job(archive, data_dir)
            fingerprints[job.name] = (KIND_SPECS, job.digest(data_dir))
    return fingerprints


def upload_directory(
    client: Client,
    data_dir: Path,
    *,
    on_progress: Any = None,
    task_wait_timeout: float = 600.0,
    task_poll_interval: float = 2.0,
    name: str | None = None,
    auto_submit: bool = False,
    state_path: Path | None = None,
    force: bool = False,
    verify_remote: bool = True,
    wait_for_test: float | None = None,
    baseline: Mapping[str, tuple[str, str]] | None = None,
    baseline_label: str = "the baseline",
    no_source: bool = False,
    bundle: Path | None = None,
    sidecar: Path | None = None,
) -> UploadResult:
    """Upload service bundles under ``data_dir``.

    Service folders (pooled ones too) and ``<name>.spec.zip`` files are sent as spec ZIPs; a folder
    that cannot be packed, or is over the platform's ZIP limits, is a failed service and nothing of it
    is sent. Param files are sent as their template and parameters.

    Services go through an **asynchronous** ingest pipeline: the
    backend ``POST /services`` returns ``202 Accepted`` with a
    task id, and the actual provider/offering/listing writes happen in
    a worker. This helper collects every task id returned from the
    per-service uploads, polls ``POST /tasks/batch-status`` until
    every task reaches a terminal state, and populates the per-service
    pass/fail result based on the real worker outcome — not the
    optimistic 202 response.

    Args:
        client: A configured :class:`unitysvc_sellers.Client`.
        data_dir: Root of the seller catalog tree.
        on_progress: Optional callable invoked as
            ``on_progress(kind, status, name, detail)``. ``kind`` is
            ``"service"``; ``status`` transitions through ``"queued"``,
            ``"ok"``, ``"error"`` as the upload progresses.
        task_wait_timeout: Seconds to wait for all service tasks to
            reach a terminal state before giving up and marking the
            leftover tasks as failed. Default 10 minutes.
        task_poll_interval: Seconds between ``batch-status`` polls.
            Default 2.
        auto_submit: When True, each freshly published service draft is
            also submitted for review (validate → pending → run tests)
            in the same ingest task. When False (default), services are
            left as reviewable drafts to submit later.
        state_path: A state file (:mod:`unitysvc_sellers.state`). When given, a service whose expanded
            content has not changed since its ingest last completed is skipped, its record untouched, and
            the file is rewritten at the end with what this run sent. A missing file is a first run.
        force: With ``state_path``, ignore the records and send everything (the file is still rewritten).
        verify_remote: With ``state_path``, list the target's services once and send again any the state
            remembers but the target no longer has. When the listing fails nothing is skipped.
        wait_for_test: With ``auto_submit``, seconds to wait, after the ingests finish, for the platform's
            decision on each service, put in ``UploadResult.tests``. ``None`` (the default) does not wait. A
            submission queues activation tests, and those are waited for. A service whose upload queued none (the
            content did not change, or a revision was merged without tests) gets the platform's check
            (``services.run_tests``, which starts the container, fetches its entries and stops it) run on it, so
            every service that was sent has a decision.
        baseline: The fingerprints of another copy of the catalog (:func:`catalog_fingerprints`, for
            ``specs upload --since`` those of an earlier commit). A service whose expanded content is the
            same there is skipped. Nothing is read from or written to a file, and it cannot be combined
            with ``state_path``.
        baseline_label: What ``baseline`` is, for the message of a skipped service.
        no_source: Send hand-written service folders (pooled ones too) as direct JSON instead of spec ZIPs,
            so the platform stores no spec files for them. It is not a lock: a later ZIP upload replaces
            the service, and the platform keeps files it already has while the content is unchanged. Param
            files are unaffected (a note says so); a ``.spec.zip`` is refused.
        bundle: Send only this spec ZIP.
        sidecar: With ``bundle``, the identity sidecar to read and write in place of the one beside the ZIP,
            so that one ZIP can be sent to several targets.

    Returns:
        :class:`UploadResult` with per-service tallies and any errors.

    Raises:
        ValueError: a service is written in two layouts, or ``no_source`` meets a spec ZIP (nothing is
            sent in either case), or ``name`` matches none.
    """
    result = UploadResult()
    if sidecar is not None and bundle is None:
        raise ValueError("sidecar needs bundle: it belongs to one ZIP.")
    # Only production writes over the ids a sidecar already holds; a sidecar named by the caller is its own.
    authoritative = sidecar is not None or is_production(getattr(client, "_base_url", None))
    if wait_for_test is not None and not auto_submit:
        raise ValueError("wait_for_test needs auto_submit: only a submitted service has tests to wait for.")
    if baseline is not None and state_path is not None:
        raise ValueError("baseline cannot be combined with state_path: use one way to pick what is sent.")
    # Whether a service's content is fingerprinted before it is sent (to compare with the state or the baseline).
    fingerprinting = state_path is not None or baseline is not None
    # test task id -> service name, for the services whose ingest queued activation tests.
    test_waits: dict[str, str] = {}
    # service name -> service id, for the services whose ingest queued none (the content did not change): they
    # get the platform's check run on them again, so a pass is never vacuous.
    retests: dict[str, str] = {}

    state: UploadState | None = None
    remote_names: set[str] | None = None
    # task_id -> (service name, kind, fingerprint): what to record when its ingest task ends.
    pending_state: dict[str, tuple[str, str, str]] = {}
    local_names: set[str] = set()
    names_known = True
    if state_path is not None:
        state, ignored = UploadState.load(state_path, client._base_url)
        if ignored:
            result.notes.append(f"Ignoring the state file {state_path}: {ignored}. Every service is sent.")
        if not force and verify_remote and state.services:
            remote_names = _remote_service_names(client)
            if remote_names is None:
                result.notes.append(
                    "Could not list the target's services to check the state file against; every service is sent."
                )

    def _unchanged(svc_name: str, kind: str, digest: str) -> bool:
        """Whether ``svc_name`` need not be sent (and, if so, count and report the skip)."""
        if baseline is not None:
            if baseline.get(svc_name) != (kind, digest):
                return False
            result.services.skipped += 1
            if on_progress is not None:
                on_progress("service", "skipped", svc_name, f"unchanged since {baseline_label}")
            return True
        if state is None or force:
            return False
        if verify_remote and state.services and remote_names is None:
            return False
        if remote_names is not None and svc_name not in remote_names:
            return False
        if not state.is_current(svc_name, kind=kind, digest=digest, submit=auto_submit):
            return False
        result.services.skipped += 1
        if on_progress is not None:
            on_progress("service", "skipped", svc_name, "unchanged since the last upload")
        return True

    # Map task_id -> (file, service name, sidecar writer, whether it may get the platform's check) so we can
    # populate per-service results after polling the batch-status endpoint and write the id back.
    pending_tasks: dict[str, tuple[Path, str, Callable[[dict[str, Any]], None], bool]] = {}
    pending_param_tasks: dict[str, tuple[Path, str]] = {}
    pending_platform_tasks: dict[str, tuple[Path, str]] = {}

    inputs = _TemplateInputs()
    templates = TemplateResolver(client, authoritative=authoritative)
    # Every service this run covers.
    run_names: set[str] = set()

    # ----- Services ---------------------------------------------------
    zip_jobs: list[_ZipJob] = []
    if bundle is not None:
        if not bundle.is_file():
            raise ValueError(f"No such ZIP file: {bundle}")
        if no_source:
            raise _no_source_zip_error([bundle])
        zip_jobs = [_bundle_job(Path(os.path.abspath(bundle)), data_dir, sidecar)]
        listing_files: list[Path] = []
        param_files: list[Path] = []
        platform_folders: list[Path] = []
    else:
        conflicts = catalog_layout_conflicts(data_dir)
        if conflicts:
            raise ValueError("Nothing was uploaded: " + "; ".join(conflicts))
        all_listings = find_files_by_pattern(data_dir, "listing_v1")
        # Local-template param files still on disk (the ones ``materialized_param_specs`` renders are not).
        all_params = discover_system_param_files(data_dir) + discover_local_param_files(data_dir)
        all_platform_folders = {
            folder: _pooled_service_name(folder) for folder in find_pooled_service_folders(data_dir)
        }
        zip_jobs = [_bundle_job(p, data_dir) for p in discover_spec_zips(data_dir)]
        if name is not None:
            name = _normalize_service_selector(name).removesuffix(SPEC_ZIP_SUFFIX)
            # --name uploads every service whose service_name (= listing.name,
            # #1138) matches the fnmatch pattern: a literal name uploads one
            # service, ``cohere/*`` uploads the set.
            matched = [p for p, _, d in all_listings if service_name_matches(d.get("name"), name)]
            matched_params = [p for p in all_params if service_name_matches(service_name_for_param(p), name)]
            matched_platform = [f for f, n in all_platform_folders.items() if service_name_matches(n, name)]
            zip_jobs = [j for j in zip_jobs if service_name_matches(j.name, name)]
            if not matched and not matched_params and not matched_platform and not zip_jobs:
                raise ValueError(
                    f"No service with service_name (listing.name) matching '{name}' found under {data_dir}."
                )
            listing_files = sorted(matched)
            param_files = sorted(matched_params)
            platform_folders = sorted(matched_platform)
        else:
            listing_files = sorted(p for p, _, _ in all_listings)
            param_files = sorted(all_params)
            platform_folders = sorted(all_platform_folders)
        if no_source and zip_jobs:
            raise _no_source_zip_error([job.path for job in zip_jobs])
        if not no_source:
            # A folder rendered from a local template is not hand-written: it stays direct JSON.
            packed_listings = [p for p in listing_files if rendered_inputs(p.parent) is None]
            listing_files = [p for p in listing_files if p not in packed_listings]
            for listing_file in packed_listings:
                folder = listing_file.parent
                svc_name = str(load_data_file(listing_file)[0].get("name") or folder.name)
                zip_jobs.append(_ZipJob(svc_name, listing_file, folder / "service.json", folder=folder))
            for folder in platform_folders:
                zip_jobs.append(
                    _ZipJob(
                        all_platform_folders[folder],
                        folder,
                        pooled_service_sidecar(folder),
                        folder=folder,
                        pooled=True,
                    )
                )
            platform_folders = []
    if no_source and param_files:
        param_names = ", ".join(sorted(service_name_for_param(p) for p in param_files))
        result.notes.append(
            f"--no-source does not apply to param files, which are sent as template and parameters and stay "
            f"editable online: {param_names}"
        )
    if no_source and state is not None:
        sending = {_pooled_service_name(f) for f in platform_folders}
        sending |= {str(load_data_file(p)[0].get("name")) for p in listing_files}
        # Only an ingest that kept something stored files: not a failed one, nor one that skipped or deleted.
        kept = sorted(
            n
            for n in sending
            if (previous := state.services.get(n)) is not None
            and previous.kind == KIND_SPECS
            and previous.ingest.get("status") == "completed"
            and previous.ingest.get("outcome") not in ("skipped", "deleted")
        )
        if kept:
            result.notes.append(
                "These were uploaded with their files before. The platform keeps those files until a "
                f"service's content changes: {', '.join(kept)}"
            )
    result.services.total = len(listing_files) + len(param_files) + len(platform_folders) + len(zip_jobs)
    run_names.update(service_name_for_param(p) for p in param_files)
    run_names.update(job.name for job in zip_jobs)
    run_names.update(_pooled_service_name(f) for f in platform_folders)
    for listing_file in listing_files:
        with contextlib.suppress(Exception):
            run_names.add(str(load_data_file(listing_file)[0].get("name")))

    def _failed(path: Path, svc_name: str, kind: str, digest: str | None, error: str, message: str) -> None:
        result.services.failed += 1
        result.services.errors.append({"file": str(path), "error": error})
        if on_progress is not None:
            on_progress("service", "error", svc_name, message)
        if state is not None and digest is not None:
            state.record_failed(svc_name, kind=kind, digest=digest, submitted=auto_submit, error=error)

    for job in zip_jobs:
        digest: str | None = None
        if fingerprinting:
            local_names.add(job.name)
            try:
                digest = job.digest(data_dir)
            except Exception:
                digest = None  # reading the files again below reports why
            if digest is not None and _unchanged(job.name, KIND_SPECS, digest):
                continue
        try:
            resp = client.services.upload_specs(
                job.content(data_dir), service_status=job.status(), auto_submit=auto_submit
            )
        except APIError as exc:
            _failed(job.path, job.name, KIND_SPECS, digest, f"{exc.status_code}: {exc}", str(exc))
            continue
        except Exception as exc:
            _failed(job.path, job.name, KIND_SPECS, digest, str(exc), str(exc))
            continue
        queued = str(resp.task_id)
        pending_tasks[queued] = (
            job.path,
            job.name,
            partial(job.sync, authoritative=authoritative),
            not job.pooled,
        )
        if state is not None and digest is not None:
            pending_state[queued] = (job.name, KIND_SPECS, digest)
        if on_progress is not None:
            on_progress("service", "queued", job.name, f"task_id={queued}")

    # Pooled services (#2569): each folder is published with its member
    # template through its own endpoint, never as an ordinary service.
    for folder in platform_folders:
        service_name = all_platform_folders[folder]
        digest = None
        if fingerprinting:
            local_names.add(service_name)
            try:
                digest = _folder_digest(folder, data_dir, method=_METHOD_POOLED, pooled=True)[1]
            except Exception:
                digest = None  # the real build below reports why
            if digest is not None and _unchanged(service_name, KIND_POOLED, digest):
                continue
        try:
            platform_payload = build_pooled_service_payload(folder, client=client, catalog_dir=data_dir)
            resp = client.services.upload_pooled_service(platform_payload)
        except APIError as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(folder), "error": f"{exc.status_code}: {exc}"})
            if on_progress is not None:
                on_progress("service", "error", service_name, str(exc))
            if state is not None and digest is not None:
                state.record_failed(
                    service_name, kind=KIND_POOLED, digest=digest, submitted=auto_submit, error=str(exc)
                )
            continue
        except Exception as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(folder), "error": str(exc)})
            if on_progress is not None:
                on_progress("service", "error", service_name, str(exc))
            if state is not None and digest is not None:
                state.record_failed(
                    service_name, kind=KIND_POOLED, digest=digest, submitted=auto_submit, error=str(exc)
                )
            continue
        task_id = getattr(resp, "task_id", None)
        if not task_id:
            result.services.failed += 1
            result.services.errors.append({"file": str(folder), "error": "no task id returned"})
            if on_progress is not None:
                on_progress("service", "error", service_name, "no task id returned")
            continue
        pending_platform_tasks[str(task_id)] = (folder, service_name)
        if state is not None and digest is not None:
            pending_state[str(task_id)] = (service_name, KIND_POOLED, digest)
        if on_progress is not None:
            on_progress("service", "queued", service_name, f"task_id={task_id}")

    for param_file in param_files:
        service_name = service_name_for_param(param_file)
        kind = KIND_SYSTEM
        digest = None
        try:
            template_dir = local_template_dir(param_file)
            if template_dir is not None:
                kind = KIND_TEMPLATE
        except Exception:
            template_dir = None  # the call below reports why
        if fingerprinting:
            local_names.add(service_name)
            try:
                if template_dir is not None:
                    digest = _template_digest(param_file, template_dir, inputs)
                else:
                    ref = str(load_param_data(param_file).get("template") or "")
                    # A newer version of an unpinned template is a change. Not for a baseline, which
                    # compares two copies of the repository.
                    unpinned = state is not None and ref and not is_pinned(ref)
                    digest = _param_digest(param_file, templates.resolve(ref).id if unpinned else None)
            except Exception:
                digest = None  # the call below reports why
            if digest is not None and _unchanged(service_name, kind, digest):
                continue
        try:
            task_id = _instantiate_param_file(
                client, param_file, templates=templates, inputs=inputs, auto_submit=auto_submit
            )
        except APIError as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(param_file), "error": f"{exc.status_code}: {exc}"})
            if on_progress is not None:
                on_progress("service", "error", service_name, str(exc))
            if state is not None and digest is not None:
                state.record_failed(service_name, kind=kind, digest=digest, submitted=auto_submit, error=str(exc))
            continue
        except Exception as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(param_file), "error": str(exc)})
            if on_progress is not None:
                on_progress("service", "error", service_name, str(exc))
            if state is not None and digest is not None:
                state.record_failed(service_name, kind=kind, digest=digest, submitted=auto_submit, error=str(exc))
            continue

        if not task_id:
            result.services.success += 1
            if on_progress is not None:
                on_progress("service", "ok", service_name)
            if state is not None and digest is not None:
                state.record_completed(
                    service_name, kind=kind, digest=digest, submitted=auto_submit, outcome=None, service_id=None
                )
            continue

        pending_param_tasks[str(task_id)] = (param_file, service_name)
        if state is not None and digest is not None:
            pending_state[str(task_id)] = (service_name, kind, digest)
        if on_progress is not None:
            on_progress("service", "queued", service_name, f"task_id={task_id}")

    for listing_file in listing_files:
        # Upload is NOT gated on the local connectivity probe. The authoritative
        # check is the platform's — ``check_service_tests_passed`` runs on the
        # gateway-side results and blocks review -> active, so a service that
        # cannot serve never reaches customers. Gating here instead deadlocked
        # that check: the gateway-side test needs the service to exist on the
        # platform, so refusing the upload meant a transient local failure (a
        # 429 while probing a catalog back-to-back) permanently prevented the
        # one test that would have proven the service fine.
        digest = None
        state_name: str | None = None
        if fingerprinting:
            try:
                state_name, digest = _service_digest(listing_file, data_dir)
                local_names.add(state_name)
            except Exception:
                # The real build below reports why; the catalog's names are not all known, so the
                # records of services that disappeared are kept this run.
                names_known = False
            if digest is not None and state_name is not None and _unchanged(state_name, KIND_SERVICE, digest):
                continue
        try:
            provider_data, offering_data, listing_data, service_data = _build_service_payload(
                listing_file, client=client, catalog_dir=data_dir
            )
        except Exception as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(listing_file), "error": str(exc)})
            if on_progress is not None:
                on_progress("service", "error", listing_file.name, str(exc))
            if state is not None and digest is not None and state_name is not None:
                state.record_failed(state_name, kind=KIND_SERVICE, digest=digest, submitted=auto_submit, error=str(exc))
            continue

        payload: dict[str, Any] = {
            "data": {
                "provider_data": provider_data,
                "offering_data": offering_data,
                "listing_data": listing_data,
            }
        }
        if service_data:
            payload["service_status"] = service_data

        try:
            resp = client.services.upload(payload, auto_submit=auto_submit)
        except APIError as exc:
            result.services.failed += 1
            result.services.errors.append({"file": str(listing_file), "error": f"{exc.status_code}: {exc}"})
            if on_progress is not None:
                on_progress("service", "error", listing_data.get("name", listing_file.name), str(exc))
            if state is not None and digest is not None and state_name is not None:
                state.record_failed(state_name, kind=KIND_SERVICE, digest=digest, submitted=auto_submit, error=str(exc))
            continue

        service_name = listing_data.get("name", listing_file.name)
        task_id = getattr(resp, "task_id", None)

        if not task_id:
            # Defensive: if the backend somehow returned 200 with a
            # fully-resolved service (old shape), count it as done
            # and write service.json immediately.
            result.services.success += 1
            if on_progress is not None:
                on_progress("service", "ok", service_name)
            service_id = getattr(resp, "service_id", None) or getattr(resp, "id", None)
            if service_id:
                write_sidecar(
                    listing_file.parent / "service.json",
                    {"service_id": str(service_id)},
                    authoritative=authoritative,
                )
            if state is not None and digest is not None and state_name is not None:
                state.record_completed(
                    state_name,
                    kind=KIND_SERVICE,
                    digest=digest,
                    submitted=auto_submit,
                    outcome=None,
                    service_id=str(service_id) if service_id else None,
                )
            continue

        pending_tasks[str(task_id)] = (
            listing_file,
            service_name,
            partial(_sync_sidecar, listing_file.parent, authoritative=authoritative),
            True,
        )
        if state is not None and digest is not None and state_name is not None:
            pending_state[str(task_id)] = (state_name, KIND_SERVICE, digest)
        if on_progress is not None:
            on_progress("service", "queued", service_name, f"task_id={task_id}")

    if templates.created:
        try:
            older = older_version_services(client, templates.created, run_names)
        except Exception as exc:  # a warning only: the upload stands
            older = {}
            result.notes.append(f"Could not check for services on older template versions: {exc}")
        for template_name, names in sorted(older.items()):
            result.notes.append(
                f"Template '{template_name}' has a new version, and {len(names)} of your service(s) not in this "
                f"run stay on an older one until uploaded again: {', '.join(names)}"
            )

    # ----- Drain pending service tasks --------------------------------
    if pending_tasks or pending_param_tasks or pending_platform_tasks:

        def _poll_progress(done: int, total: int, last_ids: list[str]) -> None:
            _ = (done, total, last_ids)

        try:
            terminal_states = client.tasks.wait(
                *pending_tasks.keys(),
                *pending_param_tasks.keys(),
                *pending_platform_tasks.keys(),
                timeout=task_wait_timeout,
                poll_interval=task_poll_interval,
                on_update=_poll_progress,
            )
        except APIError as exc:
            diagnostic = _format_polling_error(exc)
            for task_id, (path, name_val, _, _) in pending_tasks.items():
                result.services.failed += 1
                result.services.errors.append({"file": str(path), "task_id": task_id, "error": diagnostic})
                if on_progress is not None:
                    on_progress("service", "error", name_val, diagnostic)
            for task_id, (param_file, service_name) in [
                *pending_param_tasks.items(),
                *pending_platform_tasks.items(),
            ]:
                result.services.failed += 1
                result.services.errors.append({"file": str(param_file), "task_id": task_id, "error": diagnostic})
                if on_progress is not None:
                    on_progress("service", "error", service_name, diagnostic)
            if state is not None:
                # Whether the backend ingested them is unknown, so none is remembered as sent.
                for svc_name, kind, digest_ in pending_state.values():
                    state.record_failed(svc_name, kind=kind, digest=digest_, submitted=auto_submit, error=diagnostic)
            pending_tasks.clear()
            pending_param_tasks.clear()
            pending_platform_tasks.clear()
        else:
            for task_id, (path, name_val, sync, testable) in pending_tasks.items():
                status_dict = terminal_states.get(task_id) or {
                    "status": "unknown",
                    "message": "task status not returned",
                }
                status_value = status_dict.get("status")

                if status_value == "completed":
                    result.services.success += 1
                    task_result = status_dict.get("result") or {}
                    service_record: dict[str, Any] = task_result if isinstance(task_result, dict) else {}
                    service_id = service_record.get("service_id")
                    revision_of = service_record.get("revision_of")
                    if wait_for_test is not None and testable:
                        if service_record.get("test_task_id"):
                            test_waits[str(service_record["test_task_id"])] = str(name_val)
                        elif service_record.get("status") not in ("deleted", "skipped"):
                            canonical = revision_of or service_id
                            if canonical:
                                retests[str(name_val)] = str(canonical)
                    if revision_of:
                        detail = f"revision_created, service_id={revision_of} (revision={service_id})"
                    else:
                        detail = f"service_id={service_id}" if service_id else f"task_id={task_id}"
                    # The service is saved; only what follows the save failed, and the platform retries it.
                    if service_record.get("post_commit_errors"):
                        errors = "; ".join(map(str, service_record["post_commit_errors"]))
                        note = f"saved, but follow-up work failed and is being retried: {errors}"
                        result.notes.append(f"{name_val}: {note}")
                        detail = f"{detail}; {note}"
                    if on_progress is not None:
                        on_progress("service", "ok", name_val, detail)
                    sync(service_record)
                else:
                    result.services.failed += 1
                    error_msg = (
                        status_dict.get("error")
                        or status_dict.get("message")
                        or f"task ended in state {status_value!r}"
                    )
                    result.services.errors.append({"file": str(path), "task_id": task_id, "error": str(error_msg)})
                    if on_progress is not None:
                        on_progress("service", "error", name_val, str(error_msg))

            for task_id, (param_file, service_name) in pending_param_tasks.items():
                status_dict = terminal_states.get(task_id) or {
                    "status": "unknown",
                    "message": "task status not returned",
                }
                status_value = status_dict.get("status")
                if status_value == "completed":
                    result.services.success += 1
                    service_id = _extract_service_id(status_dict)
                    param_record = status_dict.get("result")
                    if wait_for_test is not None and isinstance(param_record, dict):
                        if param_record.get("test_task_id"):
                            test_waits[str(param_record["test_task_id"])] = service_name
                        elif service_id:
                            retests[service_name] = str(service_id)
                    if service_id and (authoritative or not read_service_id_for_param(param_file)):
                        write_service_id_for_param(param_file, service_id)
                    detail = f"service_id={service_id}" if service_id else f"task_id={task_id}"
                    if on_progress is not None:
                        on_progress("service", "ok", service_name, detail)
                else:
                    result.services.failed += 1
                    error_msg = (
                        status_dict.get("error")
                        or status_dict.get("message")
                        or f"task ended in state {status_value!r}"
                    )
                    result.services.errors.append(
                        {"file": str(param_file), "task_id": task_id, "error": str(error_msg)}
                    )
                    if on_progress is not None:
                        on_progress("service", "error", service_name, str(error_msg))

            for task_id, (folder, service_name) in pending_platform_tasks.items():
                status_dict = terminal_states.get(task_id) or {
                    "status": "unknown",
                    "message": "task status not returned",
                }
                status_value = status_dict.get("status")
                if status_value == "completed":
                    result.services.success += 1
                    record = status_dict.get("result") or {}
                    record = record if isinstance(record, dict) else {}
                    service_id = record.get("service_id")
                    _sync_pooled(folder, record, authoritative=authoritative)
                    detail = (
                        f"{record.get('status', 'done')}, service_id={service_id}, "
                        f"member template {record.get('member_template', 'done')}"
                    )
                    if on_progress is not None:
                        on_progress("service", "ok", service_name, detail)
                else:
                    result.services.failed += 1
                    error_msg = (
                        status_dict.get("error")
                        or status_dict.get("message")
                        or f"task ended in state {status_value!r}"
                    )
                    result.services.errors.append({"file": str(folder), "task_id": task_id, "error": str(error_msg)})
                    if on_progress is not None:
                        on_progress("service", "error", service_name, str(error_msg))

            if state is not None:
                for task_id, (svc_name, kind, digest_) in pending_state.items():
                    status_dict = terminal_states.get(task_id) or {}
                    if status_dict.get("status") == "completed":
                        outcome, canonical_id, revision_of = _ingest_outcome(status_dict)
                        state.record_completed(
                            svc_name,
                            kind=kind,
                            digest=digest_,
                            submitted=auto_submit,
                            outcome=outcome,
                            service_id=canonical_id,
                            revision_of=revision_of,
                        )
                    else:
                        error_msg = (
                            status_dict.get("error")
                            or status_dict.get("message")
                            or f"task ended in state {status_dict.get('status')!r}"
                        )
                        state.record_failed(
                            svc_name, kind=kind, digest=digest_, submitted=auto_submit, error=str(error_msg)
                        )

            pending_tasks.clear()
            pending_param_tasks.clear()
            pending_platform_tasks.clear()

    if wait_for_test is not None and (test_waits or retests):
        import time

        deadline = time.monotonic() + wait_for_test
        if test_waits:
            _wait_for_tests(
                client,
                test_waits,
                timeout=wait_for_test,
                poll_interval=task_poll_interval,
                result=result,
                state=state,
                on_progress=on_progress,
            )
        if retests:
            _retest_services(
                client,
                retests,
                deadline=deadline,
                poll_interval=task_poll_interval,
                result=result,
                state=state,
                on_progress=on_progress,
            )

    if state is not None and state_path is not None:
        # A selector uploads a subset: the records of the rest stay. A full run also forgets services that
        # left the catalog (unless some spec could not be read, so not every name is known).
        if name is None and bundle is None and names_known:
            state.prune(local_names)
        counts = result.services
        state.summary = {
            "total": counts.total,
            "sent": counts.success + counts.failed,
            "skipped": counts.skipped,
            "failed": counts.failed,
        }
        state.save(state_path)

    return result


def _pooled_service_name(folder: Path) -> str:
    """The pooled service's name: its listing's ``name``, else ``<provider>/<name>``."""
    for suffix in (".json", ".toml"):
        listing = folder / f"listing{suffix}"
        if listing.is_file():
            try:
                data, _ = load_data_file(listing)
            except Exception:
                break
            if isinstance(data, dict) and data.get("name"):
                return str(data["name"])
            break
    return f"{folder.parent.name}/{folder.name}"


def upload_promotions(
    client: Client,
    data_dir: Path,
    *,
    on_progress: Any = None,
) -> UploadCounts:
    """Upload all promotion files from ``data_dir/promotions/``.

    Every ``*.json`` / ``*.toml`` under ``promotions/`` is upserted
    via ``client.promotions.upsert`` (synchronous PUT, idempotent on
    the ``name`` field).
    """
    result = UploadCounts()
    promo_dir = data_dir / "promotions"
    promo_files: list[tuple[Path, dict[str, Any]]] = []
    if promo_dir.is_dir():
        for f in sorted(promo_dir.glob("*.json")):
            promo_files.append((f, load_data_file(f)[0]))
        for f in sorted(promo_dir.glob("*.toml")):
            promo_files.append((f, load_data_file(f)[0]))
    result.total = len(promo_files)

    for promo_path, promo_data in promo_files:
        try:
            payload = promo_data
            name = str(payload.get("name", "?"))
            client.promotions.upsert(payload)
            result.success += 1
            if on_progress is not None:
                on_progress("promotion", "ok", name)
        except APIError as exc:
            result.failed += 1
            result.errors.append({"file": str(promo_path), "error": f"{exc.status_code}: {exc}"})
            if on_progress is not None:
                on_progress("promotion", "error", promo_data.get("name", "?"), str(exc))
        except Exception as exc:
            result.failed += 1
            result.errors.append({"file": str(promo_path), "error": str(exc)})
            if on_progress is not None:
                on_progress("promotion", "error", promo_data.get("name", "?"), str(exc))

    return result


def upload_groups(
    client: Client,
    data_dir: Path,
    *,
    on_progress: Any = None,
) -> UploadCounts:
    """Upload all service-group files from ``data_dir/groups/``.

    Every ``*.json`` / ``*.toml`` under ``groups/`` is upserted via
    ``client.groups.upsert`` (synchronous PUT, idempotent on the
    ``name`` field).
    """
    result = UploadCounts()
    group_dir = data_dir / "groups"
    group_files: list[tuple[Path, dict[str, Any]]] = []
    if group_dir.is_dir():
        for f in sorted(group_dir.glob("*.json")):
            group_files.append((f, load_data_file(f)[0]))
        for f in sorted(group_dir.glob("*.toml")):
            group_files.append((f, load_data_file(f)[0]))
    result.total = len(group_files)

    for group_path, group_data in group_files:
        try:
            payload = group_data
            name = str(payload.get("name", "?"))
            client.groups.upsert(payload)
            result.success += 1
            if on_progress is not None:
                on_progress("group", "ok", name)
        except APIError as exc:
            result.failed += 1
            result.errors.append({"file": str(group_path), "error": f"{exc.status_code}: {exc}"})
            if on_progress is not None:
                on_progress("group", "error", group_data.get("name", "?"), str(exc))
        except Exception as exc:
            result.failed += 1
            result.errors.append({"file": str(group_path), "error": str(exc)})
            if on_progress is not None:
                on_progress("group", "error", group_data.get("name", "?"), str(exc))

    return result
