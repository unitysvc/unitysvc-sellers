"""Pooled services a seller publishes (unitysvc/unitysvc#2569).

A pooled service is a seller's product: it buys capacity from member
sellers and resells it at a ``/p`` address. It is published together with its
member template — what other sellers instantiate to join it — so the template
is owned through the pooled service::

    pooled-services/<provider>/<name>/
        provider.json  offering.json  listing.json   # the pooled service
        <name>.service.json                           # its service_id (optional)
        member-template/
            template.json  *.json.j2                  # the member template
            template_id.json                          # its id (optional)

Both ids are optional: without ``<name>.service.json`` the backend matches the
seller's pooled service by name, and without ``template_id.json`` the
template by ``(name, version)``. After an upload both sidecars are written
back. The member template's name is the folder name (``<name>``).

These folders are never uploaded as ordinary services: ordinary discovery
skips ``pooled-services/`` and :func:`upload_directory` sends each folder to
``POST /seller/platform-services``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from unitysvc_core.preparation import DiskReader, prepare_member_template

from .utils import (
    POOLED_SERVICES_DIRNAME,
    dump_canonical_json,
    is_hidden_path,
    load_data_file,
    repository_root,
)

#: The member template's sub-folder in a pooled service folder.
MEMBER_TEMPLATE_DIRNAME = "member-template"

_DATA_SUFFIXES = (".json", ".toml")


def find_pooled_service_folders(root: Path) -> list[Path]:
    """Every ``pooled-services/<provider>/<name>/`` folder under ``root``.

    A folder qualifies when it holds a ``listing.{json,toml}`` directly under
    a ``pooled-services`` directory two levels up.
    """
    root = Path(root)
    folders: set[Path] = set()
    for suffix in _DATA_SUFFIXES:
        for listing in root.rglob(f"listing{suffix}"):
            if is_hidden_path(listing, root):
                continue
            folder = listing.parent
            if folder.parent.parent.name == POOLED_SERVICES_DIRNAME:
                folders.add(folder)
    return sorted(folders)


def pooled_service_sidecar(folder: Path) -> Path:
    """``<folder>/<name>.service.json`` — the pooled service's id sidecar."""
    return folder / f"{folder.name}.service.json"


def read_pooled_service_id(folder: Path) -> str | None:
    """The pooled service's ``service_id`` from its sidecar, if recorded."""
    sidecar = pooled_service_sidecar(folder)
    if not sidecar.is_file():
        return None
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{sidecar}: not readable as JSON -- {exc}") from exc
    service_id = data.get("service_id") if isinstance(data, dict) else None
    return str(service_id) if service_id else None


def write_pooled_service_id(folder: Path, service_id: str) -> None:
    """Record ``service_id`` in ``<name>.service.json`` (other keys kept)."""
    sidecar = pooled_service_sidecar(folder)
    data: dict[str, Any] = {}
    if sidecar.is_file():
        try:
            loaded = json.loads(sidecar.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except ValueError:
            data = {}
    if data.get("service_id") == service_id:
        return
    data["service_id"] = service_id
    sidecar.write_text(dump_canonical_json(data), encoding="utf-8")


def load_member_template(folder: Path, *, catalog_dir: Path | None = None) -> dict[str, Any]:
    """The member template of a pooled service folder, as an upload body.

    Prepared by core (``member-template/template.json``, its three ``.j2``
    bodies and ``$preset`` sentinels; the template is named after the folder),
    with the id from ``template_id.json`` added when present.
    """
    service_dir = Path(os.path.abspath(folder))
    root = repository_root(service_dir, catalog_dir)
    template_dir = (service_dir / MEMBER_TEMPLATE_DIRNAME).relative_to(root).as_posix()
    try:
        data = prepare_member_template(DiskReader(root), template_dir, name=folder.name)
    except ValueError as exc:
        raise ValueError(f"{folder}: {exc}") from exc

    sidecar = folder / MEMBER_TEMPLATE_DIRNAME / "template_id.json"
    if sidecar.is_file():
        recorded = json.loads(sidecar.read_text(encoding="utf-8"))
        template_id = recorded.get("id") if isinstance(recorded, dict) else None
        if template_id:
            data["id"] = template_id
    return data


def write_member_template_id(folder: Path, template_id: str) -> None:
    """Record the member template's id in ``member-template/template_id.json``."""
    sidecar = folder / MEMBER_TEMPLATE_DIRNAME / "template_id.json"
    record = {"id": template_id, "name": folder.name}
    if sidecar.is_file():
        try:
            if json.loads(sidecar.read_text(encoding="utf-8")) == record:
                return
        except ValueError:
            pass
    sidecar.write_text(dump_canonical_json(record), encoding="utf-8")


def build_pooled_service_payload(
    folder: Path, *, client: Any | None = None, catalog_dir: Path | None = None
) -> dict[str, Any]:
    """The ``POST /seller/platform-services`` body for one pooled service folder.

    The pooled service's own files go through the same loader as an ordinary
    service (presets, convenience fields, file references); the member template
    is loaded by :func:`load_member_template`.
    """
    from .upload import _build_service_payload

    listing_file = next(
        (folder / f"listing{suffix}" for suffix in _DATA_SUFFIXES if (folder / f"listing{suffix}").is_file()),
        None,
    )
    if listing_file is None:
        raise ValueError(f"{folder}: missing listing.json")
    provider_data, offering_data, listing_data, _ = _build_service_payload(
        listing_file, client=client, catalog_dir=catalog_dir
    )
    payload: dict[str, Any] = {
        "service_data": {
            "provider_data": provider_data,
            "offering_data": offering_data,
            "listing_data": listing_data,
        },
        "member_template": load_member_template(folder, catalog_dir=catalog_dir),
    }
    service_id = read_pooled_service_id(folder)
    if service_id:
        payload["service_status"] = {"service_id": service_id}
    return payload


def _check_member_template(template: dict[str, Any], service: dict[str, Any], service_id: str | None) -> None:
    """The platform's checks of a member template: every parameter has a
    default, it renders with defaults only against its pooled service, and it
    attaches no file. Raises ValueError."""
    from unitysvc_core.template_render import (
        TemplateSpec,
        check_no_local_attachments,
        validate_parameter_schema_defaults,
        validate_template_renderable,
    )

    schema = template.get("parameter_schema")
    if not isinstance(schema, dict):
        raise ValueError("missing parameter_schema (declare every parameter, each with a default)")
    spec = TemplateSpec(
        parameter_schema=validate_parameter_schema_defaults(schema),
        constants=template.get("constants") or {},
        provider_template=template["provider_template"],
        offering_template=template["offering_template"],
        listing_template=template["listing_template"],
    )
    name = service.get("name") or ""
    context = {
        "id": service_id,
        "name": name,
        "display_name": service.get("display_name") or name,
        "list_price": service.get("list_price"),
    }
    check_no_local_attachments(validate_template_renderable(spec, platform_service=context))


def validate_pooled_service_folder(folder: Path, root: Path) -> list[str]:
    """Offline checks of one ``pooled-services/<provider>/<name>/`` folder.

    The checks the platform makes at publish time that need no server: the
    three files parse as their core models, the folder path matches the
    provider and the service name, the listing declares its ``/p`` address
    (core's ``validate_platform_listing_base_urls``, the platform's own
    rule), and the member template loads (named after the folder, its bodies
    present, its parameters all defaulted, and it renders with defaults only).
    Not checked here: ownership and address conflicts — the platform refuses
    those at upload.
    """
    from pydantic import ValidationError
    from unitysvc_core.models import (
        ProviderData,
        ServiceListingData,
        ServiceOfferingData,
        validate_platform_listing_base_urls,
    )

    try:
        rel = folder.relative_to(root).as_posix()
    except ValueError:
        rel = folder.as_posix()
    errors: list[str] = []
    data: dict[str, dict[str, Any]] = {}
    for kind, model in (
        ("provider", ProviderData),
        ("offering", ServiceOfferingData),
        ("listing", ServiceListingData),
    ):
        path = next((folder / f"{kind}{s}" for s in _DATA_SUFFIXES if (folder / f"{kind}{s}").is_file()), None)
        if path is None:
            errors.append(f"{rel}: missing required {kind} file ({kind}.json or {kind}.toml)")
            continue
        try:
            loaded, _ = load_data_file(path)
            model(**loaded)
            data[kind] = loaded
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                errors.append(f"{rel}/{path.name}: {loc}: {err['msg']}")
        except Exception as exc:  # noqa: BLE001 — surface, don't crash the run
            errors.append(f"{rel}/{path.name}: {exc}")

    provider_name = folder.parent.name
    expected_name = f"{provider_name}/{folder.name}"
    if "provider" in data and data["provider"].get("name") != provider_name:
        errors.append(f"{rel}/provider.json: name must be {provider_name!r} (the folder's provider)")
    for kind in ("offering", "listing"):
        if kind in data and data[kind].get("name") != expected_name:
            errors.append(f"{rel}/{kind}.json: name must be {expected_name!r} (the folder path)")

    if "listing" in data:
        errors.extend(
            f"{rel}/listing.json: {err}"
            for err in validate_platform_listing_base_urls(data["listing"].get("user_access_interfaces"))
        )

    try:
        template = load_member_template(folder, catalog_dir=root)
        for key in ("version", "display_name", "service_type"):
            if not template.get(key):
                errors.append(f"{rel}/{MEMBER_TEMPLATE_DIRNAME}/template.json: missing {key!r}")
        if "listing" in data:
            _check_member_template(template, data["listing"], read_pooled_service_id(folder))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{rel}: {exc}")
    return errors
